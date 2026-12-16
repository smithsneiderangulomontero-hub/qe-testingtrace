from __future__ import annotations

from pathlib import Path

import pytest

from qe_testingtrace.domain.models import Kind, RiskLevel, ScenarioResult, Status
from qe_testingtrace.settings import Paths, RunnerSettings, Settings, TargetSettings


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
