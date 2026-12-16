"""Servidor local de TestSmeil: consola web de solo lectura sobre el historial QA."""

from __future__ import annotations

import json
import logging
from collections.abc import Sequence
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, unquote, urlsplit

from qe_testingtrace import APP_NAME
from qe_testingtrace.domain.models import Scenario
from qe_testingtrace.reporting.assets import CSS, JS
from qe_testingtrace.reporting.executive import IMAGE_MIME
from qe_testingtrace.reporting.testsmeil import render_route
from qe_testingtrace.settings import Paths
from qe_testingtrace.storage.events import EventLog
from qe_testingtrace.storage.runs import RunStore

log = logging.getLogger(__name__)

SECURITY_HEADERS = {
    # Sin scripts en línea: JS y CSS se sirven como archivos propios (/static/...).
    "Content-Security-Policy": (
        "default-src 'none'; img-src 'self'; style-src 'self' 'unsafe-inline'; "
        "script-src 'self'; connect-src 'self'; base-uri 'none'; "
        "form-action 'none'; frame-ancestors 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Resource-Policy": "same-origin",
}
_LOOPBACK = {"127.0.0.1", "localhost", "[::1]", "::1"}
_STATIC = {
    "/static/testsmeil.css": (CSS, "text/css; charset=utf-8"),
    "/static/testsmeil.js": (JS, "text/javascript; charset=utf-8"),
}


def artifacts_version(paths: Paths) -> str:
    """Huella barata de artefactos; el navegador la sondea para auto-actualizarse."""
    parts: list[str] = []
    if paths.artifacts.exists():
        for entry in sorted(paths.artifacts.iterdir()):
            if entry.is_file() and not entry.name.startswith("."):
                st = entry.stat()
                parts.append(f"{entry.name}:{st.st_mtime_ns}:{st.st_size}")
    return "|".join(parts) or "empty"


def make_handler(
    paths: Paths,
    max_runs: int,
    allowed_hosts: frozenset[str],
    definitions: Sequence[Scenario] = (),
) -> type[BaseHTTPRequestHandler]:
    store = RunStore(paths.runs_file, max_runs)
    event_log = EventLog(paths.events_log)

    class Handler(BaseHTTPRequestHandler):
        server_version = APP_NAME
        sys_version = ""

        def _send(self, status: int, body: bytes, ctype: str, *, cache: str = "no-store") -> None:
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", cache)
            for name, value in SECURITY_HEADERS.items():
                self.send_header(name, value)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def _text(self, status: int, message: str) -> None:
            self._send(status, message.encode(), "text/plain; charset=utf-8")

        def _host_allowed(self) -> bool:
            host = (self.headers.get("Host") or "").lower()
            return host in allowed_hosts

        def do_HEAD(self) -> None:
            self.do_GET()

        def do_GET(self) -> None:
            if not self._host_allowed():
                self._text(HTTPStatus.FORBIDDEN, "Forbidden")
                return

            raw_path = urlsplit(self.path).path

            if raw_path == "/api/version":
                body = json.dumps({"version": artifacts_version(paths)}).encode()
                self._send(HTTPStatus.OK, body, "application/json; charset=utf-8")
            elif raw_path in _STATIC:
                content, ctype = _STATIC[raw_path]
                self._send(HTTPStatus.OK, content.encode("utf-8"), ctype, cache="no-cache")
            elif raw_path.startswith("/evidence/"):
                self._serve_screenshot(unquote(raw_path.removeprefix("/evidence/")))
            else:
                query = dict(parse_qsl(urlsplit(self.path).query)[:8])
                page = render_route(
                    raw_path,
                    store.load(),
                    definitions,
                    events=lambda run_id: event_log.read(run_id),
                    query=query,
                )
                if page is None:
                    self._text(HTTPStatus.NOT_FOUND, "Not found")
                else:
                    self._send(page.status, page.body.encode("utf-8"), "text/html; charset=utf-8")

        def _serve_screenshot(self, name: str) -> None:
            # Solo PNG/JPG con forma <run_id>/<archivo> dentro de artifacts/evidence/.
            parts = name.split("/")
            if (
                len(parts) != 2
                or not all(parts)
                or "\\" in name
                or any(p in {".", ".."} for p in parts)
                or Path(name).suffix.lower() not in IMAGE_MIME
            ):
                self._text(HTTPStatus.NOT_FOUND, "Not found")
                return
            base = paths.evidence.resolve()
            file_path = (base / name).resolve()
            if file_path.parent.parent != base or not file_path.is_file():
                self._text(HTTPStatus.NOT_FOUND, "Not found")
                return
            self._send(
                HTTPStatus.OK,
                file_path.read_bytes(),
                IMAGE_MIME[file_path.suffix.lower()],
                cache="private, max-age=3600",
            )

        def log_message(self, format: str, *args: object) -> None:
            log.debug("%s - %s", self.address_string(), format % args)

    return Handler


def create_server(
    paths: Paths,
    *,
    host: str = "127.0.0.1",
    port: int = 8765,
    max_runs: int = 500,
    definitions: Sequence[Scenario] = (),
) -> ThreadingHTTPServer:
    paths.artifacts.mkdir(parents=True, exist_ok=True)
    server = ThreadingHTTPServer((host, port), BaseHTTPRequestHandler)
    bound_port = server.server_address[1]
    hosts = {f"{name}:{bound_port}" for name in _LOOPBACK}
    if host not in _LOOPBACK:
        hosts.add(f"{host.lower()}:{bound_port}")
    server.RequestHandlerClass = make_handler(paths, max_runs, frozenset(hosts), definitions)
    server.daemon_threads = True
    return server


def serve(
    paths: Paths,
    *,
    host: str,
    port: int,
    max_runs: int,
    definitions: Sequence[Scenario] = (),
) -> None:
    if host not in _LOOPBACK:
        log.warning(
            "Escuchando en %s: %s expone resultados sin autenticación. "
            "Úsalo solo en redes de confianza.",
            host,
            APP_NAME,
        )
    server = create_server(paths, host=host, port=port, max_runs=max_runs, definitions=definitions)
    log.info(
        "%s activo en http://%s:%d (Ctrl+C para detener)",
        APP_NAME,
        host,
        server.server_address[1],
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        log.info("Servidor detenido.")
    finally:
        server.server_close()
