"""Modelos de dominio puros (sin I/O) compartidos por runner, storage y reporting."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from qe_testingtrace.domain.matrix import zone_for


class Status(StrEnum):
    PASSED = "PASSED"
    FAILED = "FAILED"


class RiskLevel(StrEnum):
    HIGH = "ALTO"
    MEDIUM = "MEDIO"
    LOW = "BAJO"


class ExpectedMode(StrEnum):
    SUCCESS_INVENTORY = "success_inventory"
    ERROR_CONTAINS = "error_contains"


class Kind(StrEnum):
    HAPPY = "happypath"
    UNHAPPY = "unhappypath"


def format_elapsed(seconds: float) -> str:
    """Formatea segundos como ``12s`` / ``1m 5s``."""
    total_sec = max(1, round(seconds))
    if total_sec < 60:
        return f"{total_sec}s"
    minutes, rem_sec = divmod(total_sec, 60)
    return f"{minutes}m {rem_sec}s"


def default_gherkin(title: str) -> str:
    return (
        f"Scenario: {title}\n"
        "  Given the user is on the target page\n"
        f"  When the user executes '{title}'\n"
        "  Then the system behaves as expected"
    )


@dataclass(frozen=True, slots=True)
class Scenario:
    """Escenario BDD ejecutable. La contraseña nunca aparece en ``repr``.

    ``feature`` es la capacidad del sitio que cubre (login, cart, checkout...) y
    ``flow`` el nombre del flujo de navegador que lo ejecuta.
    """

    case_key: str
    title: str
    feature: str
    flow: str
    priority_id: int
    base_risk: int
    labels: tuple[str, ...]
    username: str
    password: str = field(repr=False)
    bdd_scenario: str
    expected_mode: ExpectedMode = ExpectedMode.SUCCESS_INVENTORY
    expected_substring: str = ""

    @property
    def kind(self) -> Kind:
        return Kind.HAPPY if Kind.HAPPY.value in self.labels else Kind.UNHAPPY


@dataclass(frozen=True, slots=True)
class StepResult:
    """Un paso Gherkin ejecutado: forma la traza legible de un caso."""

    name: str
    status: Status
    elapsed_ms: int

    def to_dict(self) -> dict[str, Any]:
        return {"name": self.name, "status": self.status.value, "elapsed_ms": self.elapsed_ms}


@dataclass(frozen=True, slots=True)
class ScenarioResult:
    case_id: int
    case_key: str
    title: str
    feature: str
    kind: Kind
    status: Status
    elapsed: str
    elapsed_seconds: float
    detail: str
    executed_at: str
    labels: tuple[str, ...]
    risk_level: RiskLevel
    risk_score: int
    bdd_scenario: str
    screenshot: str | None = None
    trace: str | None = None
    steps: tuple[StepResult, ...] = ()
    signals: tuple[dict[str, str], ...] = ()
    impact: int = 2
    likelihood: int = 2

    @property
    def passed(self) -> bool:
        return self.status is Status.PASSED

    @property
    def zone(self) -> str:
        return zone_for(self.impact, self.likelihood).value

    def to_dict(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "case_key": self.case_key,
            "title": self.title,
            "feature": self.feature,
            "kind": self.kind.value,
            "status": self.status.value,
            "elapsed": self.elapsed,
            "elapsed_seconds": round(self.elapsed_seconds, 3),
            "detail": self.detail,
            "executed_at": self.executed_at,
            "labels": list(self.labels),
            "risk_level": self.risk_level.value,
            "risk_score": self.risk_score,
            "bdd_scenario": self.bdd_scenario,
            "screenshot": self.screenshot,
            "trace": self.trace,
            "steps": [s.to_dict() for s in self.steps],
            "signals": [dict(s) for s in self.signals],
            "impact": self.impact,
            "likelihood": self.likelihood,
            "zone": self.zone,
        }


@dataclass(frozen=True, slots=True)
class RunRecord:
    run_id: str
    name: str
    target_url: str
    timestamp: str
    total_elapsed: str
    learned_rules_added: int
    results: tuple[ScenarioResult, ...]
    discovered_features: tuple[str, ...] = ()
    skipped: tuple[str, ...] = ()

    @property
    def passed(self) -> int:
        return sum(1 for r in self.results if r.passed)

    @property
    def failed(self) -> int:
        return len(self.results) - self.passed

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "name": self.name,
            "target_url": self.target_url,
            "timestamp": self.timestamp,
            "total_elapsed": self.total_elapsed,
            "learned_rules_added": self.learned_rules_added,
            "discovered_features": list(self.discovered_features),
            "skipped": list(self.skipped),
            "summary": {
                "total": len(self.results),
                "passed": self.passed,
                "failed": self.failed,
            },
            "results": [r.to_dict() for r in self.results],
        }
