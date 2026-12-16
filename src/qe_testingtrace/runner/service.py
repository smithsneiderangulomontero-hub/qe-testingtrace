"""Orquestación de una ejecución local: inspección, priorización, ejecución y registro."""

from __future__ import annotations

import logging
import queue
import shutil
import threading
import time
import uuid
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Protocol

from qe_testingtrace import __version__
from qe_testingtrace.domain.matrix import (
    impact_from_priority,
    likelihood_from_history,
    status_history,
)
from qe_testingtrace.domain.models import (
    RiskLevel,
    RunRecord,
    Scenario,
    ScenarioResult,
    Status,
    format_elapsed,
)
from qe_testingtrace.domain.risk import prioritize
from qe_testingtrace.domain.scenarios import build_scenarios, has_login_form
from qe_testingtrace.reporting.executive import render_executive_report
from qe_testingtrace.runner.browser import BrowserRunner, Outcome
from qe_testingtrace.settings import Settings
from qe_testingtrace.storage.atomic import atomic_write_text
from qe_testingtrace.storage.events import EventLog
from qe_testingtrace.storage.knowledge import KnowledgeBase
from qe_testingtrace.storage.runs import RunStore

log = logging.getLogger(__name__)


class RunError(RuntimeError):
    """La ejecución no pudo realizarse (p. ej. el sitio no expone un formulario de login)."""


class ScenarioRunner(Protocol):
    def inspect_dom(self) -> dict[str, Any]: ...

    def discover_features(self, username: str, password: str) -> list[str]: ...

    def session_state(self) -> Any | None: ...

    def use_session(self, session: Any | None) -> None: ...

    def run_scenario(
        self, scenario: Scenario, evidence_dir: Path, trace_dir: Path | None
    ) -> Outcome: ...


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


def prune_traces(traces_root: Path, keep: int) -> list[str]:
    """Conserva las trazas de las ``keep`` ejecuciones más recientes.

    Devuelve los ``run_id`` cuyas trazas se borraron.
    """
    if keep < 0 or not traces_root.is_dir():
        return []
    runs = sorted(
        (p for p in traces_root.iterdir() if p.is_dir()),
        key=lambda p: (p.stat().st_mtime_ns, p.name),
    )
    stale = runs[: max(0, len(runs) - keep)]
    for path in stale:
        shutil.rmtree(path, ignore_errors=True)
    if not any(traces_root.iterdir()):
        traces_root.rmdir()  # sin trazas no dejamos directorios vacíos
    return [path.name for path in stale]


def prune_evidence(evidence_root: Path, artifacts: Path, keep_run_ids: set[str]) -> list[str]:
    """Conserva las capturas solo de los runs en ``keep_run_ids``.

    Las capturas viven en ``evidence/<run_id>/``. También elimina las capturas sueltas del
    formato antiguo (``artifacts/evidence_*.png`` y ``artifacts/fail_*.png``).
    Devuelve los ``run_id`` cuya carpeta se borró.
    """
    removed: list[str] = []
    if evidence_root.is_dir():
        for path in sorted(p for p in evidence_root.iterdir() if p.is_dir()):
            if path.name not in keep_run_ids:
                shutil.rmtree(path, ignore_errors=True)
                removed.append(path.name)
        if not any(evidence_root.iterdir()):
            evidence_root.rmdir()
    if artifacts.is_dir():
        for pattern in ("evidence_*.png", "fail_*.png"):
            for legacy in artifacts.glob(pattern):
                legacy.unlink(missing_ok=True)
    return removed


@dataclass(frozen=True, slots=True)
class _Job:
    index: int
    scenario: Scenario
    level: RiskLevel
    score: int


class _CaseExecutor:
    """Ejecuta un caso y registra todo su rastro (eventos, log); seguro entre hilos."""

    def __init__(
        self,
        settings: Settings,
        run_id: str,
        events: EventLog,
        trace_dir: Path | None,
        history: dict[str, list[str]] | None = None,
    ):
        self.history = history or {}
        self.settings = settings
        self.run_id = run_id
        self.events = events
        self.trace_dir = trace_dir

    def run(self, runner: ScenarioRunner, job: _Job) -> ScenarioResult:
        paths = self.settings.paths
        scenario, events = job.scenario, self.events
        t0 = time.perf_counter()
        executed_at = datetime.now().astimezone().isoformat()
        events.emit(
            "case.start",
            case_key=scenario.case_key,
            feature=scenario.feature,
            kind=scenario.kind.value,
            risk=job.level.value,
            risk_score=job.score,
        )
        try:
            outcome = runner.run_scenario(scenario, paths.evidence / self.run_id, self.trace_dir)
        except Exception as exc:  # un escenario defectuoso no debe abortar la corrida
            log.exception("Excepción inesperada en %s", scenario.case_key)
            events.emit("case.exception", "error", case_key=scenario.case_key, error=repr(exc))
            outcome = Outcome(False, f"Excepción durante ejecución: {exc}")

        detail = outcome.detail
        screenshot = None
        if outcome.screenshot is not None:
            screenshot = f"{self.run_id}/{outcome.screenshot.name}"
            if not outcome.passed:
                detail = f"{detail} | Evidencia: {_relative(outcome.screenshot, paths.root)}"

        seconds = time.perf_counter() - t0
        result = ScenarioResult(
            case_id=job.index,
            case_key=scenario.case_key,
            title=scenario.title,
            feature=scenario.feature,
            kind=scenario.kind,
            status=Status.PASSED if outcome.passed else Status.FAILED,
            elapsed=format_elapsed(seconds),
            elapsed_seconds=seconds,
            detail=detail,
            executed_at=executed_at,
            labels=scenario.labels,
            risk_level=job.level,
            risk_score=job.score,
            bdd_scenario=scenario.bdd_scenario,
            screenshot=screenshot,
            trace=(f"{self.run_id}/{outcome.trace.name}" if outcome.trace is not None else None),
            steps=outcome.steps,
            signals=outcome.signals,
            impact=impact_from_priority(scenario.priority_id),
            likelihood=likelihood_from_history(
                [
                    (Status.PASSED if outcome.passed else Status.FAILED).value,
                    *self.history.get(scenario.case_key, []),
                ]
            ),
        )
        for step in outcome.steps:
            events.emit(
                "step",
                "info" if step.status is Status.PASSED else "error",
                case_key=scenario.case_key,
                step=step.name,
                status=step.status.value,
                ms=step.elapsed_ms,
            )
        for signal in outcome.signals:
            events.emit(
                "browser." + signal["type"],
                "warn",
                case_key=scenario.case_key,
                **{k: v for k, v in signal.items() if k != "type"},
            )
        events.emit(
            "case.end",
            "info" if outcome.passed else "error",
            case_key=scenario.case_key,
            status=result.status.value,
            ms=round(seconds * 1000),
            detail=outcome.detail,
            screenshot=screenshot,
            signals=len(outcome.signals),
        )
        log.info(
            "  -> C%d %s [%s] [%s] [Riesgo:%s:%d] (%s): %s",
            job.index,
            scenario.case_key,
            result.status.value,
            scenario.kind.value,
            job.level.value,
            job.score,
            result.elapsed,
            detail,
        )
        return result


def _run_plan(
    plan: list[_Job],
    executor: _CaseExecutor,
    main_runner: ScenarioRunner,
    runner_factory: RunnerFactory,
    session: Any | None,
) -> list[ScenarioResult]:
    """Reparte el plan entre N workers que consumen una cola en orden de riesgo.

    Playwright (API síncrona) no es seguro entre hilos: cada worker abre su propio
    navegador. El hilo principal también actúa como worker con el navegador ya abierto.
    """
    settings = executor.settings
    jobs: queue.Queue[_Job] = queue.Queue()
    for job in plan:
        jobs.put(job)
    done: dict[int, ScenarioResult] = {}
    lock = threading.Lock()

    def drain(runner: ScenarioRunner) -> None:
        while True:
            try:
                job = jobs.get_nowait()
            except queue.Empty:
                return
            result = executor.run(runner, job)
            with lock:
                done[job.index] = result

    def worker() -> None:
        try:
            with runner_factory(settings) as runner:
                runner.use_session(session)
                drain(runner)
        except Exception as exc:  # si un worker no arranca, los demás absorben su trabajo
            log.exception("Un worker no pudo iniciar o terminó con error")
            executor.events.emit("worker.error", "error", error=repr(exc))

    workers = max(1, min(settings.runner.workers, len(plan)))
    executor.events.emit("run.workers", workers=workers, cases=len(plan))
    threads = [threading.Thread(target=worker, daemon=True) for _ in range(workers - 1)]
    for thread in threads:
        thread.start()
    main_runner.use_session(session)
    drain(main_runner)
    for thread in threads:
        thread.join()

    missing = [job.scenario.case_key for job in plan if job.index not in done]
    if missing:
        raise RunError(f"Casos sin ejecutar por fallo de workers: {', '.join(missing)}")
    return [done[job.index] for job in plan]


def execute_run(
    settings: Settings, runner_factory: RunnerFactory = default_runner_factory
) -> RunRecord:
    paths = settings.paths
    started = datetime.now().astimezone()
    started_perf = time.perf_counter()
    run_id = f"local_{started.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:4]}"
    trace_dir = paths.traces / run_id if settings.runner.trace_runs > 0 else None
    events = EventLog(paths.events_log, run_id, settings.runner.log_max_kb * 1024)
    events.emit(
        "run.start",
        target=settings.target.url,
        headless=settings.runner.headless,
        workers=settings.runner.workers,
        version=__version__,
    )

    knowledge = KnowledgeBase(paths.business_rules)
    rule_count, streaks = knowledge.load()
    if rule_count:
        log.info(
            "Cargadas %d reglas desde %s.", rule_count, _relative(paths.business_rules, paths.root)
        )

    with runner_factory(settings) as runner:
        page_info = runner.inspect_dom()
        log.info(
            "Inspeccionada '%s' (%s): %d inputs, %d botones.",
            page_info.get("title"),
            page_info.get("url"),
            len(page_info.get("inputs", [])),
            len(page_info.get("buttons", [])),
        )
        events.emit(
            "run.inspect",
            title=page_info.get("title"),
            url=page_info.get("url"),
            inputs=len(page_info.get("inputs", [])),
            buttons=len(page_info.get("buttons", [])),
        )
        if not has_login_form(page_info):
            events.emit("run.abort", "error", reason="login_form_not_found")
            raise RunError(
                f"No se detectó un formulario de login (usuario y contraseña) en {settings.target.url}."
            )

        discovered = tuple(
            runner.discover_features(settings.target.valid_user, settings.target.password)
        )
        log.info("Capacidades descubiertas: %s.", ", ".join(discovered))
        events.emit("run.discovery", features=list(discovered))
        session = runner.session_state() if settings.runner.reuse_session else None

        catalog = build_scenarios(
            page_info,
            valid_user=settings.target.valid_user,
            locked_user=settings.target.locked_user,
            password=settings.target.password,
        )
        applicable = [s for s in catalog if s.feature in discovered]
        skipped = tuple(s.case_key for s in catalog if s.feature not in discovered)
        if skipped:
            log.warning("Casos omitidos por capacidad no descubierta: %s.", ", ".join(skipped))
            events.emit("run.skipped", "warn", cases=list(skipped))
        if not applicable:
            events.emit("run.abort", "error", reason="no_applicable_cases")
            raise RunError("La inspección no encontró capacidades cubiertas por ningún caso.")

        plan = [
            _Job(index, scenario, level, score)
            for index, (scenario, level, score) in enumerate(
                prioritize(applicable, streaks), start=1
            )
        ]
        run_name = f"Local Run - {page_info.get('title') or 'QA'}"
        log.info(
            "Iniciando ejecución local (Playwright + Risk-Based): %s (%s), %d casos, %d workers.",
            run_id,
            run_name,
            len(plan),
            max(1, min(settings.runner.workers, len(plan))),
        )
        history = status_history(RunStore(paths.runs_file, settings.runner.max_runs).load())
        executor = _CaseExecutor(settings, run_id, events, trace_dir, history)
        results = _run_plan(plan, executor, runner, runner_factory, session)

    learned = knowledge.record(run_id, settings.target.url, results)
    record = RunRecord(
        run_id=run_id,
        name=run_name,
        target_url=settings.target.url,
        timestamp=started.isoformat(),
        total_elapsed=format_elapsed(time.perf_counter() - started_perf),
        learned_rules_added=learned,
        results=tuple(results),
        discovered_features=discovered,
        skipped=skipped,
    )
    payload = record.to_dict()
    store = RunStore(paths.runs_file, settings.runner.max_runs)
    store.append(payload)
    atomic_write_text(
        paths.latest_report, render_executive_report(payload, evidence_dir=paths.evidence)
    )
    events.emit(
        "run.end",
        "info" if record.failed == 0 else "error",
        total=len(results),
        passed=record.passed,
        failed=record.failed,
        ms=round((time.perf_counter() - started_perf) * 1000),
        learned_rules=learned,
    )
    stored_ids = [str(r.get("run_id", "")) for r in store.load()]
    keep = settings.runner.evidence_runs
    keep_ids = set(stored_ids[-keep:]) if keep > 0 else set()
    pruned = prune_evidence(paths.evidence, paths.artifacts, keep_ids)
    store.drop_screenshots(keep_ids)
    if pruned:
        log.debug("Capturas antiguas eliminadas: %d ejecuciones.", len(pruned))
    removed = prune_traces(paths.traces, settings.runner.trace_runs)
    if removed:
        store.drop_traces(set(removed))
        log.debug("Trazas antiguas eliminadas: %d ejecuciones.", len(removed))
    return record
