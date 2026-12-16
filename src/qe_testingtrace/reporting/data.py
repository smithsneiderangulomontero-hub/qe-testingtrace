"""Capa de datos del visor: agrega el historial (``runs.json``) y el catálogo definido.

Trabaja sobre los diccionarios persistidos y es tolerante con registros antiguos
(sin ``case_key``, ``feature``, ``kind`` ni pasos).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from qe_testingtrace.domain.matrix import (
    Zone,
    impact_from_priority,
    impact_from_risk_level,
    likelihood_from_history,
    result_key,
    zone_for,
)
from qe_testingtrace.domain.models import Scenario
from qe_testingtrace.domain.risk import compute_risk

UNTESTED = "UNTESTED"


def case_key(item: Mapping[str, Any]) -> str:
    return result_key(item)


def short_title(key: str, title: str) -> str:
    return title[len(key) :].strip() if title.startswith(key) else title


def status_of(item: Mapping[str, Any]) -> str:
    return "PASSED" if str(item.get("status", "")).upper() == "PASSED" else "FAILED"


@dataclass(slots=True)
class CaseView:
    key: str
    title: str
    feature: str = "—"
    kind: str = "happypath"
    risk_level: str = "MEDIO"
    risk_score: int = 50
    labels: list[str] = field(default_factory=list)
    gherkin: str = ""
    status: str = UNTESTED
    last: dict[str, Any] | None = None
    last_run_id: str = ""
    history: list[dict[str, Any]] = field(default_factory=list)
    impact: int = 2
    likelihood: int = 2

    @property
    def zone(self) -> Zone:
        return zone_for(self.impact, self.likelihood)


def _blank_from_scenario(sc: Scenario) -> CaseView:
    level, score = compute_risk(sc)
    return CaseView(
        key=sc.case_key,
        title=sc.title,
        feature=sc.feature,
        kind=sc.kind.value,
        risk_level=level.value,
        risk_score=score,
        labels=list(sc.labels),
        gherkin=sc.bdd_scenario,
        impact=impact_from_priority(sc.priority_id),
    )


def build_cases(
    runs: Sequence[Mapping[str, Any]], definitions: Sequence[Scenario] = ()
) -> list[CaseView]:
    """Catálogo de casos: los definidos en código (sin probar si nunca corrieron) más
    los que aparezcan en el historial. El último resultado manda sobre la definición."""
    cases: dict[str, CaseView] = {sc.case_key: _blank_from_scenario(sc) for sc in definitions}
    defined = set(cases)

    for run in runs:  # runs.json está en orden cronológico
        results = run.get("results", [])
        if not isinstance(results, list):
            continue
        for item in results:
            if not isinstance(item, dict):
                continue
            key = case_key(item)
            view = cases.setdefault(key, CaseView(key=key, title=str(item.get("title", key))))
            view.title = str(item.get("title") or view.title)
            view.feature = str(item.get("feature") or view.feature)
            view.kind = str(item.get("kind") or view.kind)
            view.risk_level = str(item.get("risk_level") or view.risk_level).upper()
            view.risk_score = int(item.get("risk_score", view.risk_score) or view.risk_score)
            if isinstance(item.get("labels"), list) and item["labels"]:
                view.labels = [str(x) for x in item["labels"]]
            if str(item.get("bdd_scenario") or "").strip():
                view.gherkin = str(item["bdd_scenario"]).strip()
            if item.get("impact"):
                view.impact = int(item["impact"])
            elif view.key not in defined:
                view.impact = impact_from_risk_level(view.risk_level)
            view.status = status_of(item)
            view.last = item
            view.last_run_id = str(run.get("run_id", ""))
            view.history.append(
                {
                    "run_id": str(run.get("run_id", "")),
                    "run_name": str(run.get("name", "")),
                    "timestamp": str(item.get("executed_at") or run.get("timestamp", "")),
                    "status": view.status,
                    "elapsed": str(item.get("elapsed", "")),
                    "detail": str(item.get("detail", "")),
                }
            )

    for view in cases.values():
        view.history.reverse()  # más reciente primero
        view.likelihood = likelihood_from_history([h["status"] for h in view.history])
        if not view.gherkin:
            view.gherkin = f"Scenario: {view.title}"
    return sorted(cases.values(), key=lambda c: (-c.risk_score, c.key))


@dataclass(frozen=True, slots=True)
class RunStats:
    total: int
    passed: int
    failed: int

    @property
    def pass_pct(self) -> float:
        return self.passed / self.total * 100 if self.total else 0.0


def run_stats(run: Mapping[str, Any]) -> RunStats:
    results = run.get("results", [])
    items = [r for r in results if isinstance(r, dict)] if isinstance(results, list) else []
    passed = sum(1 for r in items if status_of(r) == "PASSED")
    return RunStats(total=len(items), passed=passed, failed=len(items) - passed)


def format_timestamp(raw: str) -> str:
    return raw.replace("T", " ").split(".", 1)[0].split("+", 1)[0] if raw else ""


def find_run(runs: Sequence[Mapping[str, Any]], run_id: str) -> Mapping[str, Any] | None:
    return next((r for r in runs if str(r.get("run_id", "")) == run_id), None)
