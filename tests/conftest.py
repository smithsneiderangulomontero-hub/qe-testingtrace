from __future__ import annotations

from pathlib import Path

import pytest

from qe_testingtrace.domain.models import Kind, RiskLevel, ScenarioResult, Status
from qe_testingtrace.settings import Paths, RunnerSettings, Settings, TargetSettings

RISK_ORDER = {"alto": 0, "medio": 1, "bajo": 2}


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--risk",
        choices=list(RISK_ORDER),
        help="Ejecuta solo los tests con riesgo igual o mayor (@pytest.mark.risk).",
    )


def _risk(item: pytest.Item) -> int | None:
    marker = item.get_closest_marker("risk")
    return RISK_ORDER.get(str(marker.args[0]).lower()) if marker and marker.args else None


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Ordena de mayor a menor riesgo; con ``--risk`` descarta los de menor riesgo."""
    limit = config.getoption("--risk")
    if limit:
        keep, drop = [], []
        for item in items:
            level = _risk(item)
            (keep if level is None or level <= RISK_ORDER[limit] else drop).append(item)
        if drop:
            config.hook.pytest_deselected(items=drop)
            items[:] = keep
    items.sort(key=lambda i: RISK_ORDER["bajo"] + 1 if _risk(i) is None else _risk(i) or 0)


@pytest.fixture
def paths(tmp_path: Path) -> Paths:
    return Paths(tmp_path)


@pytest.fixture
def settings(paths: Paths) -> Settings:
    return Settings(paths=paths, target=TargetSettings(), runner=RunnerSettings(max_runs=3))


def make_result(
    key: str = "SD-POS-01", status: Status = Status.PASSED, detail: str = "ok", title: str = "T"
) -> ScenarioResult:
    return ScenarioResult(
        case_id=1,
        case_key=key,
        title=title,
        feature="login",
        kind=Kind.HAPPY,
        status=status,
        elapsed="1s",
        elapsed_seconds=1.0,
        detail=detail,
        executed_at="2026-01-01T00:00:00+00:00",
        labels=("login",),
        risk_level=RiskLevel.HIGH,
        risk_score=90,
        bdd_scenario="Scenario: x\n  Given y",
        screenshot=None,
    )
