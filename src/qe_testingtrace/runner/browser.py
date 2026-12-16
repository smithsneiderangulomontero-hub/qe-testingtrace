"""Capa de navegador (Playwright): inspección del DOM, descubrimiento y ejecución."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from types import TracebackType
from typing import Any
from urllib.parse import urlparse, urlsplit

from playwright.sync_api import Browser, BrowserContext, Page, Playwright, sync_playwright
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import TimeoutError as PlaywrightTimeout

from qe_testingtrace.domain.models import Scenario, StepResult
from qe_testingtrace.pages import Ui
from qe_testingtrace.runner import flows

log = logging.getLogger(__name__)


_INSPECT_JS = """() => {
    const attr = (el, name) => el.getAttribute(name) || '';
    const inputs = [...document.querySelectorAll('input, select, textarea')]
        .map(el => ({
            tag: el.tagName.toLowerCase(),
            id: el.id || '',
            name: attr(el, 'name'),
            type: (attr(el, 'type') || 'text').toLowerCase(),
            placeholder: attr(el, 'placeholder'),
        }))
        .filter(f => f.type !== 'hidden');
    const buttons = [...document.querySelectorAll("button, input[type='submit']")]
        .map(el => ({
            id: el.id || '',
            name: attr(el, 'name'),
            text: (el.innerText || el.value || '').trim(),
        }));
    return { title: document.title || '', url: window.location.href, inputs, buttons };
}"""

# JPEG calidad 70: ~30 % menos que PNG y el texto del banner sigue legible.
EVIDENCE_EXT = ".jpg"
EVIDENCE_JPEG_QUALITY = 70

# Las capturas de Playwright no incluyen la barra de direcciones: se superpone un banner con la
# URL probada para que la evidencia indique el entorno. Usa textContent (nunca innerHTML).
_EVIDENCE_BANNER_JS = """([label]) => {
    const id = '__qe_evidence_banner__';
    document.getElementById(id)?.remove();
    const bar = document.createElement('div');
    bar.id = id;
    bar.textContent = label;
    bar.style.cssText = [
        'position:relative', 'width:100%', 'box-sizing:border-box', 'z-index:2147483647',
        'padding:6px 12px', 'background:#111827', 'color:#f9fafb',
        'font:600 13px/1.4 ui-monospace,monospace', 'border-bottom:2px solid #f59e0b',
        'word-break:break-all',
    ].join(';');
    (document.body || document.documentElement).prepend(bar);
}"""


@dataclass(frozen=True, slots=True)
class Outcome:
    passed: bool
    detail: str
    screenshot: Path | None = None
    trace: Path | None = None
    steps: tuple[StepResult, ...] = field(default=())
    signals: tuple[dict[str, str], ...] = field(default=())


def stamp_url_banner(page: Page, case_key: str, passed: bool) -> None:
    """Superpone la URL de prueba en la página; si falla, la captura se toma igualmente."""
    parts = urlsplit(page.url)
    shown = f"{parts.scheme}://{parts.netloc}{parts.path}" if parts.netloc else page.url
    when = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %Z")
    status = "PASSED" if passed else "FAILED"
    label = f"URL de prueba: {shown}  |  Caso: {case_key}  |  {status}  |  {when}"
    try:
        page.evaluate(_EVIDENCE_BANNER_JS, [label])
    except PlaywrightError:
        log.debug("No se pudo superponer la URL en la captura de %s", case_key)


def capture_evidence(page: Page, directory: Path, case_key: str, passed: bool) -> Path | None:
    """Captura la página con el banner de URL y la guarda como ``<CASO>_<ESTADO>.jpg``.

    Lo usan el runner y la capa pytest, así ambos producen la misma evidencia.
    """
    directory.mkdir(parents=True, exist_ok=True)
    status = "PASSED" if passed else "FAILED"
    path = directory / f"{_safe_name(case_key)}_{status}{EVIDENCE_EXT}"
    try:
        stamp_url_banner(page, case_key, passed)
        page.screenshot(path=str(path), type="jpeg", quality=EVIDENCE_JPEG_QUALITY, full_page=True)
    except PlaywrightError:
        log.warning("No se pudo capturar evidencia para %s", case_key)
        return None
    return path


def origin_of(url: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme and parsed.netloc:
        return f"{parsed.scheme}://{parsed.netloc}"
    raise ValueError(f"URL inválida: {url!r}")


def _field_blob(field_: dict[str, str]) -> str:
    return f"{field_['id']} {field_['name']} {field_['placeholder']}".lower()


def _safe_name(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]+", "_", value)


def _strip_query(url: str) -> str:
    """URL sin query ni fragmento (pueden contener tokens)."""
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}{parts.path}" if parts.scheme else url[:120]


MAX_SIGNALS = 20


def _attach_signal_listeners(page: Page, signals: list[dict[str, str]]) -> None:
    """Recoge señales ligeras de observabilidad: errores de consola, de página y de red."""

    def add(kind: str, **fields: str) -> None:
        if len(signals) < MAX_SIGNALS:
            signals.append({"type": kind, **fields})

    def on_console(msg: Any) -> None:
        if msg.type == "error":
            add("console_error", text=msg.text[:300], url=_strip_query(msg.location.get("url", "")))

    page.on("console", on_console)
    page.on("pageerror", lambda err: add("page_error", text=str(err)[:300]))
    page.on(
        "requestfailed",
        lambda req: add(
            "request_failed", url=_strip_query(req.url), reason=(req.failure or "")[:120]
        ),
    )
    page.on(
        "response",
        lambda resp: (
            add("http_error", url=_strip_query(resp.url), status=str(resp.status))
            if resp.status >= 400
            else None
        ),
    )


def _first_line(exc: Exception) -> str:
    return (str(exc).strip().splitlines() or [type(exc).__name__])[0]


class BrowserRunner:
    """Context manager que gestiona Chromium; cada escenario usa un contexto aislado."""

    def __init__(self, target_url: str, *, headless: bool = True, timeout_ms: int = 15_000) -> None:
        self.origin = origin_of(target_url)
        self.headless = headless
        self.timeout_ms = timeout_ms
        self._playwright: Playwright | None = None
        self._browser: Browser | None = None
        self._session: tuple[str, dict[str, Any]] | None = None

    def __enter__(self) -> BrowserRunner:
        self._playwright = sync_playwright().start()
        try:
            self._browser = self._playwright.chromium.launch(headless=self.headless)
        except BaseException:
            self._playwright.stop()
            raise
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        try:
            if self._browser is not None:
                self._browser.close()
        finally:
            if self._playwright is not None:
                self._playwright.stop()

    def session_state(self) -> tuple[str, dict[str, Any]] | None:
        """Sesión (usuario, estado del navegador) capturada al descubrir; solo en memoria."""
        return self._session

    def use_session(self, session: tuple[str, dict[str, Any]] | None) -> None:
        self._session = session

    def _new_context(self, storage_state: dict[str, Any] | None = None) -> BrowserContext:
        if self._browser is None:
            raise RuntimeError("BrowserRunner debe usarse como context manager.")
        context = self._browser.new_context(storage_state=storage_state)  # type: ignore[arg-type]
        context.set_default_timeout(self.timeout_ms)
        context.set_default_navigation_timeout(self.timeout_ms * 2)
        return context

    def inspect_dom(self) -> dict[str, Any]:
        """Inspecciona inputs/botones reales y deriva las capacidades del formulario."""
        context = self._new_context()
        try:
            page = context.new_page()
            page.goto(self.origin, wait_until="domcontentloaded")
            data: dict[str, Any] = page.evaluate(_INSPECT_JS)
        finally:
            context.close()

        inputs = data["inputs"]
        data["capabilities"] = {
            "has_user_field": any("user" in _field_blob(f) for f in inputs),
            "has_pass_field": any(
                f["type"] == "password" or "pass" in _field_blob(f) for f in inputs
            ),
            "has_submit_action": bool(data["buttons"]),
        }
        data["title"] = data["title"] or "Swag Labs"
        return data

    def discover_features(self, username: str, password: str) -> list[str]:
        """Descubre qué capacidades expone el sitio recorriéndolo con una sesión válida.

        Solo se prueban presencia de controles (sin efectos): catálogo, orden, carrito,
        checkout y menú de logout. Si el login falla, se devuelve solo ``login``.
        """
        found = ["login"]
        context = self._new_context()
        try:
            page = context.new_page()
            ui = Ui(page, self.origin)
            ui.login.open()
            ui.login.submit(username, password)
            try:
                ui.inventory.wait_for_page()
            except PlaywrightTimeout:
                log.warning(
                    "Descubrimiento: el login con el usuario válido no accedió al inventario."
                )
                return found

            # Se captura justo tras el login, antes de tocar el carrito (el carrito vive en
            # localStorage y contaminaría los casos que parten de un carrito vacío).
            self._session = (username, dict(context.storage_state()))
            if ui.inventory.products.has_items():
                found.append("inventory")
            if ui.inventory.has_sort():
                found.append("sort")
            if ui.header.has_cart_link() and ui.inventory.products.has_add_buttons():
                found.append("cart")
                ui.inventory.add_first_product()
                ui.header.open_cart()
                ui.cart.wait_for_page()
                if ui.cart.has_checkout():
                    found.append("checkout")
                page.go_back(wait_until="domcontentloaded")
            if ui.header.has_menu():
                found.append("logout")
        except PlaywrightError as exc:
            log.warning("Descubrimiento interrumpido: %s", _first_line(exc))
        finally:
            context.close()
        return found

    def run_scenario(
        self, scenario: Scenario, evidence_dir: Path, trace_dir: Path | None = None
    ) -> Outcome:
        """Ejecuta un escenario y guarda una captura de evidencia (aprobado o fallido).

        Siempre recoge señales ligeras del navegador. La traza pesada de Playwright
        solo se graba si se indica ``trace_dir`` (opcional, para depuración).
        """
        flow = flows.FLOWS.get(scenario.flow)
        if flow is None:
            return Outcome(False, f"Flujo desconocido: '{scenario.flow}'.")

        restore = (
            self._session is not None
            and scenario.flow in flows.AUTHENTICATED_FLOWS
            and scenario.username == self._session[0]
        )
        context = self._new_context(self._session[1] if restore and self._session else None)
        if trace_dir is not None:
            context.tracing.start(screenshots=True, snapshots=True, sources=False)
        page = context.new_page()
        signals: list[dict[str, str]] = []
        _attach_signal_listeners(page, signals)
        recorder = flows.StepRecorder(session_restored=restore)
        ui = Ui(page, self.origin)
        try:
            try:
                detail = flow(ui, scenario, recorder)
                passed = True
            except flows.CheckFailed as exc:
                passed, detail = False, str(exc)
            except PlaywrightTimeout as exc:
                passed, detail = False, f"Tiempo de espera agotado: {_first_line(exc)}"
            except PlaywrightError as exc:
                passed, detail = False, f"Error de navegador: {_first_line(exc)}"

            shot = self._screenshot(page, evidence_dir, scenario, passed)
            trace = (
                self._save_trace(context, trace_dir, scenario) if trace_dir is not None else None
            )
            return Outcome(passed, detail, shot, trace, tuple(recorder.steps), tuple(signals))
        finally:
            context.close()

    @staticmethod
    def _save_trace(context: BrowserContext, directory: Path, scenario: Scenario) -> Path | None:
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"{_safe_name(scenario.case_key)}.zip"
        try:
            context.tracing.stop(path=str(path))
        except PlaywrightError:
            log.warning("No se pudo guardar la traza de %s", scenario.case_key)
            return None
        return path

    @staticmethod
    def _screenshot(
        page: Page, directory: Path, scenario: Scenario, passed: bool = False
    ) -> Path | None:
        return capture_evidence(page, directory, scenario.case_key, passed)
