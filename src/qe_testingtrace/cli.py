"""Interfaz de línea de comandos: ``qe-testingtrace run`` y ``qe-testingtrace serve``."""

from __future__ import annotations

import argparse
import logging
import sys
from collections.abc import Sequence

from qe_testingtrace import __version__
from qe_testingtrace.settings import ConfigError, load_settings

EXIT_OK = 0
EXIT_TEST_FAILURES = 1
EXIT_ERROR = 2


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="qe-testingtrace",
        description="Ejecución QA local con trazabilidad y visor web.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("-v", "--verbose", action="store_true", help="Logs detallados.")
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser(
        "run",
        help="Inspecciona el sitio, ejecuta los escenarios y registra resultados.",
    )
    mode = run.add_mutually_exclusive_group()
    mode.add_argument("--headed", action="store_true", help="Muestra el navegador.")
    mode.add_argument("--headless", action="store_true", help="Fuerza modo sin interfaz.")

    serve = sub.add_parser("serve", help="Levanta TestSmeil, la consola web local.")
    serve.add_argument("--host", default="127.0.0.1", help="Por defecto solo loopback.")
    serve.add_argument("--port", type=int, default=8765)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(message)s",
        stream=sys.stdout,
    )

    try:
        settings = load_settings()
    except ConfigError as exc:
        logging.error("Configuración inválida: %s", exc)
        return EXIT_ERROR

    if args.command == "serve":
        from qe_testingtrace.domain.scenarios import build_scenarios
        from qe_testingtrace.web.server import serve

        definitions = build_scenarios(
            {"url": settings.target.url, "capabilities": {}},
            valid_user=settings.target.valid_user,
            locked_user=settings.target.locked_user,
            password=settings.target.password,
        )
        serve(
            settings.paths,
            host=args.host,
            port=args.port,
            max_runs=settings.runner.max_runs,
            definitions=definitions,
        )
        return EXIT_OK

    from dataclasses import replace

    from qe_testingtrace.runner.service import RunError, execute_run

    if args.headed or args.headless:
        settings = replace(settings, runner=replace(settings.runner, headless=not args.headed))
    try:
        record = execute_run(settings)
    except RunError as exc:
        logging.error("Ejecución abortada: %s", exc)
        return EXIT_ERROR

    logging.info(
        "Ejecución finalizada (%s): %d PASSED, %d FAILED (%s). Reglas nuevas: +%d. Reporte: %s",
        record.run_id,
        record.passed,
        record.failed,
        record.total_elapsed,
        record.learned_rules_added,
        settings.paths.latest_report,
    )
    return EXIT_TEST_FAILURES if record.failed else EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
