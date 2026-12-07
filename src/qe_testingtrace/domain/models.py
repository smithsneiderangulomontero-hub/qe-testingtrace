"""Modelos de dominio puros (sin I/O) compartidos por runner, storage y reporting."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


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
    """Escenario BDD ejecutable. La contraseña nunca aparece en ``repr``."""

    case_key: str
    title: str
    priority_id: int
    base_risk: int
    labels: tuple[str, ...]
    username: str
    password: str = field(repr=False)
    expected_mode: ExpectedMode
    bdd_scenario: str
    expected_substring: str = ""


@dataclass(frozen=True, slots=True)
class ScenarioResult:
    case_id: int
    case_key: str
    title: str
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

    @property
    def passed(self) -> bool:
        return self.status is Status.PASSED

    def to_dict(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "case_key": self.case_key,
            "title": self.title,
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
            "summary": {
                "total": len(self.results),
                "passed": self.passed,
                "failed": self.failed,
            },
            "results": [r.to_dict() for r in self.results],
        }
