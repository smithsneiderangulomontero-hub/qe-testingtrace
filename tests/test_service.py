from __future__ import annotations

import json
from contextlib import nullcontext
from pathlib import Path

import pytest

from qe_testingtrace.domain.models import Scenario
from qe_testingtrace.runner.browser import Outcome
from qe_testingtrace.runner.service import RunError, execute_run

LOGIN_PAGE = {
    "title": "Swag Labs",
    "url": "https://www.saucedemo.com/",
    "inputs": [{}],
    "buttons": [{}],
    "capabilities": {"has_user_field": True, "has_pass_field": True},
}


class FakeRunner:
    def __init__(self, page=LOGIN_PAGE, fail=(), crash=()):
        self.page, self.fail, self.crash = page, set(fail), set(crash)

    def inspect_dom(self):
        return self.page

    def run_scenario(self, scenario: Scenario, evidence_dir: Path) -> Outcome:
        if scenario.case_key in self.crash:
            raise RuntimeError("kaput")
        if scenario.case_key in self.fail:
            shot = evidence_dir / "fail_x.png"
            return Outcome(False, "mismatch", shot)
        return Outcome(True, "ok")


def factory(runner):
    return lambda _settings: nullcontext(runner)


def test_full_run_persists_everything(settings):
    record = execute_run(settings, factory(FakeRunner(fail={"SD-NEG-01"}, crash={"SD-NEG-04"})))

    assert (record.passed, record.failed) == (3, 2)
    stored = json.loads(settings.paths.runs_file.read_text())
    assert stored[-1]["summary"] == {"total": 5, "passed": 3, "failed": 2}
    assert (
        "kaput" in next(r for r in stored[-1]["results"] if r["case_key"] == "SD-NEG-04")["detail"]
    )
    assert settings.paths.latest_report.read_text().startswith("<!doctype html>")
    rules = settings.paths.business_rules.read_text()
    assert "[caso:sd-neg-01]" in rules and "fallo observado" in rules


def test_failed_case_is_prioritized_next_run(settings):
    execute_run(settings, factory(FakeRunner(fail={"SD-NEG-04"})))
    second = execute_run(settings, factory(FakeRunner()))
    scores = {r.case_key: r.risk_score for r in second.results}
    first_order = execute_run(settings, factory(FakeRunner())).results
    assert scores["SD-NEG-04"] == 52 - 5 + 5 + 5  # base 52, prio 3, login, +5 aprendido
    assert first_order[0].case_key == "SD-POS-01"


def test_run_aborts_without_login_form(settings):
    page = {**LOGIN_PAGE, "capabilities": {"has_user_field": False, "has_pass_field": False}}
    with pytest.raises(RunError):
        execute_run(settings, factory(FakeRunner(page)))
    assert not settings.paths.runs_file.exists()


def test_run_ids_are_unique(settings):
    a = execute_run(settings, factory(FakeRunner()))
    b = execute_run(settings, factory(FakeRunner()))
    assert a.run_id != b.run_id
