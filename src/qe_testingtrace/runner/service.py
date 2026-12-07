"""Orquestación de una ejecución local: inspección, priorización, ejecución y registro."""

from __future__ import annotations

import logging
import time
import uuid
from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import datetime
from pathlib import Path
from typing import Any, Protocol

from qe_testingtrace.domain.models import (
    RunRecord,
    Scenario,
    ScenarioResult,
    Status,
    format_elapsed,
)
from qe_testingtrace.domain.risk import prioritize
from qe_testingtrace.domain.scenarios import build_login_scenarios, has_login_form
from qe_testingtrace.reporting.executive import render_executive_report
from qe_testingtrace.runner.browser import BrowserRunner, Outcome
from qe_testingtrace.settings import Settings
from qe_testingtrace.storage.atomic import atomic_write_text
from qe_testingtrace.storage.knowledge import KnowledgeBase
from qe_testingtrace.storage.runs import RunStore

log = logging.getLogger(__name__)


class RunError(RuntimeError):
    """La ejecución no pudo realizarse (p. ej. el sitio no expone un formulario de login)."""


class ScenarioRunner(Protocol):
    def inspect_dom(self) -> dict[str, Any]: ...

    def run_scenario(self, scenario: Scenario, evidence_dir: Path) -> Outcome: ...


RunnerFactory = Callable[[Settings], AbstractContextManager[ScenarioRunner]]


def default_runner_factory(
    settings: Settings,
) -> AbstractContextManager[ScenarioRunner]:
    return BrowserRunner(
        settings.target.url,
        headless=settings.runner.headless,
        timeout_ms=settings.runner.timeout_ms,
    )


def _relative(path: Path, root: Path) -> str:
    try:
        return str(path.relative_to(root))
    except ValueError:
        return str(path)


def execute_run(
    settings: Settings, runner_factory: RunnerFactory = default_runner_factory
) -> RunRecord:
    paths = settings.paths
    started = datetime.now().astimezone()
    started_perf = time.perf_counter()
    run_id = f"local_{started.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:4]}"

    knowledge = KnowledgeBase(paths.business_rules)
    rule_count, streaks = knowledge.load()
    if rule_count:
        log.info(
            "Cargadas %d reglas desde %s.",
            rule_count,
            _relative(paths.business_rules, paths.root),
        )

    results: list[ScenarioResult] = []
    with runner_factory(settings) as runner:
        page_info = runner.inspect_dom()
        log.info(
            "Inspeccionada '%s' (%s): %d inputs, %d botones.",
            page_info.get("title"),
            page_info.get("url"),
            len(page_info.get("inputs", [])),
            len(page_info.get("buttons", [])),
        )
        if not has_login_form(page_info):
            raise RunError(
                f"No se detectó un formulario de login (usuario y contraseña) en {settings.target.url}."
            )

        plan = prioritize(
            build_login_scenarios(
                page_info,
                valid_user=settings.target.valid_user,
                locked_user=settings.target.locked_user,
                password=settings.target.password,
            ),
            streaks,
        )
        run_name = f"Local Run - {page_info.get('title') or 'QA'}"
        log.info(
            "Iniciando ejecución local (Playwright + Risk-Based): %s (%s)",
            run_id,
            run_name,
        )

        for index, (scenario, level, score) in enumerate(plan, start=1):
            t0 = time.perf_counter()
            executed_at = datetime.now().astimezone().isoformat()
            try:
                outcome = runner.run_scenario(scenario, paths.artifacts)
            except Exception as exc:  # un escenario defectuoso no debe abortar la corrida
                log.exception("Excepción inesperada en %s", scenario.case_key)
                outcome = Outcome(False, f"Excepción durante ejecución: {exc}")

            detail = outcome.detail
            screenshot = None
            if outcome.screenshot is not None:
                screenshot = outcome.screenshot.name
                detail = f"{detail} | Evidencia: {_relative(outcome.screenshot, paths.root)}"

            seconds = time.perf_counter() - t0
            result = ScenarioResult(
                case_id=index,
                case_key=scenario.case_key,
                title=scenario.title,
                status=Status.PASSED if outcome.passed else Status.FAILED,
                elapsed=format_elapsed(seconds),
                elapsed_seconds=seconds,
                detail=detail,
                executed_at=executed_at,
                labels=scenario.labels,
                risk_level=level,
                risk_score=score,
                bdd_scenario=scenario.bdd_scenario,
                screenshot=screenshot,
            )
            results.append(result)
            log.info(
                "  -> C%d %s [%s] [Riesgo:%s:%d] (%s): %s",
                index,
                scenario.case_key,
                result.status.value,
                level.value,
                score,
                result.elapsed,
                detail,
            )

    learned = knowledge.record(run_id, settings.target.url, results)
    record = RunRecord(
        run_id=run_id,
        name=run_name,
        target_url=settings.target.url,
        timestamp=started.isoformat(),
        total_elapsed=format_elapsed(time.perf_counter() - started_perf),
        learned_rules_added=learned,
        results=tuple(results),
    )
    payload = record.to_dict()
    RunStore(paths.runs_file, settings.runner.max_runs).append(payload)
    atomic_write_text(paths.latest_report, render_executive_report(payload))
    return record
