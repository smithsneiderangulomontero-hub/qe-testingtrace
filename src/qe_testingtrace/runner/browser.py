"""Capa de navegador (Playwright): inspección del DOM y ejecución de escenarios."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from types import TracebackType
from typing import Any
from urllib.parse import urlparse

from playwright.sync_api import Browser, Page, Playwright, sync_playwright
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import TimeoutError as PlaywrightTimeout

from qe_testingtrace.domain.models import ExpectedMode, Scenario

log = logging.getLogger(__name__)

SEL_USER = "#user-name"
SEL_PASSWORD = "#password"
SEL_SUBMIT = "#login-button"
SEL_ERROR = "[data-test='error']"
SEL_PRODUCT = ".inventory_item"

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


@dataclass(frozen=True, slots=True)
class Outcome:
    passed: bool
    detail: str
    screenshot: Path | None = None


def origin_of(url: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme and parsed.netloc:
        return f"{parsed.scheme}://{parsed.netloc}"
    raise ValueError(f"URL inválida: {url!r}")


def _field_blob(field: dict[str, str]) -> str:
    return f"{field['id']} {field['name']} {field['placeholder']}".lower()


def _safe_name(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]+", "_", value)


class BrowserRunner:
    """Context manager que gestiona Chromium; cada escenario usa un contexto aislado."""

    def __init__(self, target_url: str, *, headless: bool = True, timeout_ms: int = 15_000) -> None:
        self.origin = origin_of(target_url)
        self.headless = headless
        self.timeout_ms = timeout_ms
        self._playwright: Playwright | None = None
        self._browser: Browser | None = None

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

    def _new_page(self) -> Page:
        if self._browser is None:
            raise RuntimeError("BrowserRunner debe usarse como context manager.")
        context = self._browser.new_context()
        context.set_default_timeout(self.timeout_ms)
        context.set_default_navigation_timeout(self.timeout_ms * 2)
        return context.new_page()

    def inspect_dom(self) -> dict[str, Any]:
        """Inspecciona inputs/botones reales y deriva las capacidades del formulario."""
        page = self._new_page()
        try:
            page.goto(self.origin, wait_until="domcontentloaded")
            data: dict[str, Any] = page.evaluate(_INSPECT_JS)
        finally:
            page.context.close()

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

    def run_scenario(self, scenario: Scenario, evidence_dir: Path) -> Outcome:
        """Ejecuta un escenario; ante fallo o excepción guarda captura de pantalla."""
        page = self._new_page()
        try:
            try:
                passed, detail = self._execute(page, scenario)
            except PlaywrightTimeout as exc:
                passed, detail = False, f"Tiempo de espera agotado: {_first_line(exc)}"
            except PlaywrightError as exc:
                passed, detail = False, f"Error de navegador: {_first_line(exc)}"
            shot = None if passed else self._screenshot(page, evidence_dir, scenario)
            return Outcome(passed, detail, shot)
        finally:
            page.context.close()

    def _execute(self, page: Page, scenario: Scenario) -> tuple[bool, str]:
        page.goto(self.origin, wait_until="domcontentloaded")
        page.locator(SEL_USER).fill(scenario.username)
        page.locator(SEL_PASSWORD).fill(scenario.password)
        page.locator(SEL_SUBMIT).click()

        if scenario.expected_mode is ExpectedMode.SUCCESS_INVENTORY:
            page.wait_for_url("**/inventory.html")
            products = page.locator(SEL_PRODUCT)
            try:
                products.first.wait_for(state="visible")
            except PlaywrightTimeout:
                return False, f"Acceso en {page.url} sin productos visibles."
            return (
                True,
                f"Acceso válido en {page.url} ({products.count()} productos visibles).",
            )

        error_box = page.locator(SEL_ERROR)
        error_box.wait_for(state="visible")
        error_text = (error_box.inner_text() or "").strip()

        if "/inventory.html" in page.url:
            return False, f"Redirección inesperada a {page.url} en escenario negativo."

        expected = scenario.expected_substring
        if expected and expected.lower() not in error_text.lower():
            return (
                False,
                f"Error distinto al esperado: '{error_text}' (esperado: '{expected}').",
            )
        return True, f"Validación negativa correcta: '{error_text}'."

    @staticmethod
    def _screenshot(page: Page, directory: Path, scenario: Scenario) -> Path | None:
        directory.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().astimezone().strftime("%Y%m%d_%H%M%S_%f")
        path = directory / f"fail_{_safe_name(scenario.case_key)}_{stamp}.png"
        try:
            page.screenshot(path=str(path), full_page=True)
        except PlaywrightError:
            log.warning("No se pudo capturar evidencia para %s", scenario.case_key)
            return None
        return path


def _first_line(exc: Exception) -> str:
    return (str(exc).strip().splitlines() or [type(exc).__name__])[0]
