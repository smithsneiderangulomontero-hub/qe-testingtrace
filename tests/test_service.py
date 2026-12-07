from __future__ import annotations

import json
from contextlib import nullcontext
from dataclasses import replace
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


ALL_FEATURES = ("login", "inventory", "sort", "cart", "checkout", "logout")


class FakeRunner:
    def __init__(self, page=LOGIN_PAGE, fail=(), crash=(), features=ALL_FEATURES):
        self.page, self.fail, self.crash = page, set(fail), set(crash)
        self.features = features

    def inspect_dom(self):
        return self.page

    def discover_features(self, username: str, password: str):
        return list(self.features)

    def run_scenario(self, scenario: Scenario, evidence_dir: Path, trace_dir: Path) -> Outcome:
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

    assert (record.passed, record.failed) == (10, 2)
    stored = json.loads(settings.paths.runs_file.read_text())
    assert stored[-1]["summary"] == {"total": 12, "passed": 10, "failed": 2}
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
    assert first_order[0].case_key == "SD-NEG-05"  # acceso a ruta protegida: mayor riesgo


def test_run_aborts_without_login_form(settings):
    page = {**LOGIN_PAGE, "capabilities": {"has_user_field": False, "has_pass_field": False}}
    with pytest.raises(RunError):
        execute_run(settings, factory(FakeRunner(page)))
    assert not settings.paths.runs_file.exists()


def test_run_ids_are_unique(settings):
    a = execute_run(settings, factory(FakeRunner()))
    b = execute_run(settings, factory(FakeRunner()))
    assert a.run_id != b.run_id


def test_features_not_discovered_are_skipped_and_recorded(settings):
    record = execute_run(settings, factory(FakeRunner(features=("login", "inventory"))))
    keys = {r.case_key for r in record.results}
    assert "SD-POS-04" not in keys and "SD-POS-01" in keys
    assert "SD-POS-04" in record.skipped
    stored = json.loads(settings.paths.runs_file.read_text())[-1]
    assert stored["discovered_features"] == ["login", "inventory"]
    assert "SD-POS-04" in stored["skipped"]


def test_run_aborts_if_no_feature_matches(settings):
    with pytest.raises(RunError):
        execute_run(settings, factory(FakeRunner(features=("nothing",))))


def test_results_include_kind_feature_and_executive_report_has_coverage(settings):
    record = execute_run(settings, factory(FakeRunner(fail={"SD-POS-04"})))
    kinds = {r.case_key: r.kind.value for r in record.results}
    assert kinds["SD-POS-04"] == "happypath" and kinds["SD-NEG-06"] == "unhappypath"
    report = settings.paths.latest_report.read_text()
    assert "Cobertura basada en riesgo" in report
    assert "Riesgos abiertos" in report and "SD-POS-04" in report


def test_only_latest_run_keeps_its_traces(settings):
    class TracingRunner(FakeRunner):
        def run_scenario(self, scenario, evidence_dir, trace_dir):
            trace_dir.mkdir(parents=True, exist_ok=True)
            zip_path = trace_dir / f"{scenario.case_key}.zip"
            zip_path.write_bytes(b"zip")
            return Outcome(True, "ok", None, zip_path)

    settings = replace(settings, runner=replace(settings.runner, trace_runs=1))
    first = execute_run(settings, factory(TracingRunner()))
    second = execute_run(settings, factory(TracingRunner()))

    assert [p.name for p in settings.paths.traces.iterdir()] == [second.run_id]
    stored = {r["run_id"]: r for r in json.loads(settings.paths.runs_file.read_text())}
    assert all(item["trace"] is None for item in stored[first.run_id]["results"])
    assert all(item["trace"] for item in stored[second.run_id]["results"])


def test_traces_are_off_by_default_and_events_log_is_written(settings):
    seen = {}

    class Spy(FakeRunner):
        def run_scenario(self, scenario, evidence_dir, trace_dir):
            seen["trace_dir"] = trace_dir
            return Outcome(
                True,
                "ok",
                None,
                None,
                (),
                ({"type": "http_error", "url": "https://x/y", "status": "404"},),
            )

    record = execute_run(settings, factory(Spy()))
    assert seen["trace_dir"] is None
    assert not settings.paths.traces.exists()

    lines = [json.loads(x) for x in settings.paths.events_log.read_text().splitlines()]
    names = [e["event"] for e in lines]
    assert names[0] == "run.start" and names[-1] == "run.end"
    assert names.count("case.start") == names.count("case.end") == 12
    assert "browser.http_error" in names and "run.discovery" in names
    assert all(e["run_id"] == record.run_id for e in lines)
    assert "secret_sauce" not in settings.paths.events_log.read_text()
    assert lines[-1]["passed"] == 12
    assert json.loads(settings.paths.runs_file.read_text())[-1]["results"][0]["signals"]


def test_failed_case_logs_error_level_and_abort_is_logged(settings):
    execute_run(settings, factory(FakeRunner(fail={"SD-NEG-01"}, crash={"SD-NEG-04"})))
    events = [json.loads(x) for x in settings.paths.events_log.read_text().splitlines()]
    ends = {e["case_key"]: e for e in events if e["event"] == "case.end"}
    assert ends["SD-NEG-01"]["level"] == "error" and ends["SD-POS-01"]["level"] == "info"
    assert any(e["event"] == "case.exception" for e in events)
    assert next(e for e in events if e["event"] == "run.end")["level"] == "error"

    page = {**LOGIN_PAGE, "capabilities": {"has_user_field": False, "has_pass_field": False}}
    with pytest.raises(RunError):
        execute_run(settings, factory(FakeRunner(page)))
    last = json.loads(settings.paths.events_log.read_text().splitlines()[-1])
    assert last["event"] == "run.abort" and last["reason"] == "login_form_not_found"
