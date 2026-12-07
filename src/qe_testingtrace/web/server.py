"""Consola web local de solo lectura (QA Trace Console)."""

from __future__ import annotations

import json
import logging
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlsplit

from qe_testingtrace.reporting.dashboard import render_dashboard
from qe_testingtrace.settings import Paths
from qe_testingtrace.storage.runs import RunStore

log = logging.getLogger(__name__)

SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'none'; img-src 'self'; style-src 'unsafe-inline'; "
        "script-src 'unsafe-inline'; connect-src 'self'; base-uri 'none'; "
        "form-action 'none'; frame-ancestors 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Resource-Policy": "same-origin",
}
_LOOPBACK = {"127.0.0.1", "localhost", "[::1]", "::1"}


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
    paths: Paths, max_runs: int, allowed_hosts: frozenset[str]
) -> type[BaseHTTPRequestHandler]:
    store = RunStore(paths.runs_file, max_runs)

    class Handler(BaseHTTPRequestHandler):
        server_version = "QATraceConsole"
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

        def _not_found(self) -> None:
            self._send(HTTPStatus.NOT_FOUND, b"Not found", "text/plain; charset=utf-8")

        def _host_allowed(self) -> bool:
            host = (self.headers.get("Host") or "").lower()
            return host in allowed_hosts

        def do_HEAD(self) -> None:
            self.do_GET()

        def do_GET(self) -> None:
            if not self._host_allowed():
                self._send(HTTPStatus.FORBIDDEN, b"Forbidden", "text/plain; charset=utf-8")
                return

            path = unquote(urlsplit(self.path).path)

            if path == "/api/version":
                body = json.dumps({"version": artifacts_version(paths)}).encode()
                self._send(HTTPStatus.OK, body, "application/json; charset=utf-8")
            elif path in ("/", "/index.html"):
                html_body = render_dashboard(store.load()).encode("utf-8")
                self._send(HTTPStatus.OK, html_body, "text/html; charset=utf-8")
            elif path.startswith("/artifacts/"):
                self._serve_screenshot(path.removeprefix("/artifacts/"))
            else:
                self._not_found()

        def _serve_screenshot(self, name: str) -> None:
            # Solo capturas PNG directamente dentro de artifacts/ (sin subrutas ni otros tipos).
            if "/" in name or "\\" in name or not name.lower().endswith(".png"):
                self._not_found()
                return
            base = paths.artifacts.resolve()
            file_path = (base / name).resolve()
            if file_path.parent != base or not file_path.is_file():
                self._not_found()
                return
            self._send(
                HTTPStatus.OK,
                file_path.read_bytes(),
                "image/png",
                cache="private, max-age=3600",
            )

        def log_message(self, format: str, *args: object) -> None:
            log.debug("%s - %s", self.address_string(), format % args)

    return Handler


def create_server(
    paths: Paths, *, host: str = "127.0.0.1", port: int = 8765, max_runs: int = 500
) -> ThreadingHTTPServer:
    paths.artifacts.mkdir(parents=True, exist_ok=True)
    server = ThreadingHTTPServer((host, port), BaseHTTPRequestHandler)
    bound_port = server.server_address[1]
    hosts = {f"{name}:{bound_port}" for name in _LOOPBACK}
    if host not in _LOOPBACK:
        hosts.add(f"{host.lower()}:{bound_port}")
    server.RequestHandlerClass = make_handler(paths, max_runs, frozenset(hosts))
    server.daemon_threads = True
    return server


def serve(paths: Paths, *, host: str, port: int, max_runs: int) -> None:
    if host not in _LOOPBACK:
        log.warning(
            "Escuchando en %s: la consola expone resultados sin autenticación. "
            "Úsala solo en redes de confianza.",
            host,
        )
    server = create_server(paths, host=host, port=port, max_runs=max_runs)
    log.info(
        "QA Trace Console activo en http://%s:%d (Ctrl+C para detener)",
        host,
        server.server_address[1],
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        log.info("Servidor detenido.")
    finally:
        server.server_close()
