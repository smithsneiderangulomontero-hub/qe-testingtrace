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
    def __init__(
        self, page=LOGIN_PAGE, fail=(), crash=(), features=ALL_FEATURES, evidence_on_pass=False
    ):
        self.evidence_on_pass = evidence_on_pass
        self.page, self.fail, self.crash = page, set(fail), set(crash)
        self.features = features

    def inspect_dom(self):
        return self.page

    def discover_features(self, username: str, password: str):
        return list(self.features)

    def session_state(self):
        return ("standard_user", {"cookies": []})

    def use_session(self, session):
        self.session = session

    def run_scenario(self, scenario: Scenario, evidence_dir: Path, trace_dir: Path) -> Outcome:
        if scenario.case_key in self.crash:
            raise RuntimeError("kaput")
        if scenario.case_key in self.fail:
            shot = evidence_dir / f"{scenario.case_key}_FAILED.png"
            shot.parent.mkdir(parents=True, exist_ok=True)
            shot.write_bytes(b"\x89PNG-fake")
            return Outcome(False, "mismatch", shot)
        if self.evidence_on_pass:
            shot = evidence_dir / f"{scenario.case_key}_PASSED.png"
            shot.parent.mkdir(parents=True, exist_ok=True)
            shot.write_bytes(b"\x89PNG-fake")
            return Outcome(True, "ok", shot)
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


def test_passed_cases_keep_their_evidence_in_report(settings):
    record = execute_run(settings, factory(FakeRunner(evidence_on_pass=True)))
    assert all(r.screenshot == f"{record.run_id}/{r.case_key}_PASSED.png" for r in record.results)
    report = settings.paths.latest_report.read_text()
    assert report.count('class="ev"') == 12
    assert "data:image/png;base64," in report  # incrustadas: el HTML no depende de los .png
    assert '.png"' not in report
    assert all("Evidencia:" not in r.detail for r in record.results)  # solo se anota en fallos


def test_report_does_not_embed_files_outside_evidence_dir(tmp_path):
    from qe_testingtrace.reporting.executive import render_executive_report

    secret = tmp_path / "secret.png"
    secret.write_bytes(b"\x89PNG")
    evidence = tmp_path / "artifacts"
    evidence.mkdir()
    run = {"results": [{"case_id": 1, "screenshot": "../secret.png"}]}

    report = render_executive_report(run, evidence_dir=evidence)

    assert "base64" not in report and "Captura no disponible" in report


def test_report_embeds_jpeg_and_legacy_png_with_their_mime(tmp_path):
    from qe_testingtrace.reporting.executive import render_executive_report

    (tmp_path / "r1").mkdir()
    (tmp_path / "r1" / "a.jpg").write_bytes(b"\xff\xd8\xff")
    (tmp_path / "r1" / "b.png").write_bytes(b"\x89PNG")
    run = {
        "results": [
            {"case_id": 1, "screenshot": "r1/a.jpg"},
            {"case_id": 2, "screenshot": "r1/b.png"},
        ]
    }

    report = render_executive_report(run, evidence_dir=tmp_path)

    assert "data:image/jpeg;base64," in report and "data:image/png;base64," in report


def test_evidence_is_grouped_per_run_and_only_recent_runs_are_kept(settings):
    settings = replace(settings, runner=replace(settings.runner, evidence_runs=2))
    runs = [execute_run(settings, factory(FakeRunner(evidence_on_pass=True))) for _ in range(3)]

    folders = sorted(p.name for p in settings.paths.evidence.iterdir())
    assert folders == sorted(r.run_id for r in runs[1:])
    assert len(list((settings.paths.evidence / runs[2].run_id).glob("*.png"))) == 12
    assert list(settings.paths.artifacts.glob("*.png")) == []  # nada suelto en artifacts/
    stored = {r["run_id"]: r for r in json.loads(settings.paths.runs_file.read_text())}
    assert all(x["screenshot"] is None for x in stored[runs[0].run_id]["results"])
    assert all(x["screenshot"] for x in stored[runs[2].run_id]["results"])
    assert stored[runs[0].run_id]["results"][0]["status"]  # el resultado se conserva


def test_evidence_runs_zero_keeps_screenshots_only_inside_the_report(settings):
    settings = replace(settings, runner=replace(settings.runner, evidence_runs=0))
    execute_run(settings, factory(FakeRunner(evidence_on_pass=True)))

    assert not settings.paths.evidence.exists()
    assert settings.paths.latest_report.read_text().count("data:image/png;base64,") == 12


def test_prune_evidence_removes_old_folders_and_legacy_flat_files(tmp_path):
    from qe_testingtrace.runner.service import prune_evidence

    evidence, artifacts = tmp_path / "evidence", tmp_path
    for run in ("r1", "r2"):
        (evidence / run).mkdir(parents=True)
        (evidence / run / "a.png").write_bytes(b"x")
    legacy = [artifacts / "evidence_a.png", artifacts / "fail_b.png"]
    for path in legacy:
        path.write_bytes(b"x")
    other = artifacts / "notes.txt"
    other.write_text("x")

    assert prune_evidence(evidence, artifacts, {"r2"}) == ["r1"]
    assert (evidence / "r2" / "a.png").exists() and not (evidence / "r1").exists()
    assert other.exists() and not any(p.exists() for p in legacy)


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


def _settings_with(settings, **kwargs):
    return replace(settings, runner=replace(settings.runner, **kwargs))


def test_parallel_run_executes_every_case_once_in_plan_order(settings):
    import threading

    started, lock = [], threading.Lock()
    threads_used = set()

    class Slow(FakeRunner):
        def run_scenario(self, scenario, evidence_dir, trace_dir):
            import time

            with lock:
                started.append(scenario.case_key)
                threads_used.add(threading.get_ident())
            time.sleep(0.05)
            return Outcome(True, "ok")

    runners = []

    def parallel_factory(_settings):
        runner = Slow()
        runners.append(runner)
        return nullcontext(runner)

    record = execute_run(_settings_with(settings, workers=4), parallel_factory)

    assert sorted(started) == sorted(set(started)) and len(started) == 12  # sin duplicados
    assert len(threads_used) > 1  # realmente concurrente
    assert [r.case_id for r in record.results] == list(range(1, 13))  # orden por riesgo
    assert record.results[0].case_key == "SD-NEG-05"
    assert len(runners) == 4  # 1 principal + 3 workers
    events = [json.loads(x) for x in settings.paths.events_log.read_text().splitlines()]
    assert next(e for e in events if e["event"] == "run.workers")["workers"] == 4
    assert [e["event"] for e in events].count("case.end") == 12


def test_worker_that_fails_to_start_does_not_lose_cases(settings):
    calls = {"n": 0}

    def flaky_factory(_settings):
        calls["n"] += 1
        if calls["n"] > 1:
            raise RuntimeError("no hay navegador")
        return nullcontext(FakeRunner())

    record = execute_run(_settings_with(settings, workers=3), flaky_factory)
    assert len(record.results) == 12 and record.failed == 0
    events = [json.loads(x) for x in settings.paths.events_log.read_text().splitlines()]
    assert sum(1 for e in events if e["event"] == "worker.error") == 2


def test_workers_never_exceed_number_of_cases(settings):
    runners = []

    def factory_(_s):
        runners.append(1)
        return nullcontext(FakeRunner(features=("login",)))

    execute_run(_settings_with(settings, workers=50), factory_)  # 6 casos de login
    assert len(runners) == 6


def test_session_is_shared_only_when_enabled(settings):
    seen = []

    class Spy(FakeRunner):
        def use_session(self, session):
            seen.append(session)

    execute_run(
        _settings_with(settings, reuse_session=False, workers=1), lambda _s: nullcontext(Spy())
    )
    assert seen == [None]
    seen.clear()
    execute_run(
        _settings_with(settings, reuse_session=True, workers=1), lambda _s: nullcontext(Spy())
    )
    assert seen[0][0] == "standard_user"


def test_results_store_impact_likelihood_and_zone_from_history(settings):
    first = execute_run(settings, factory(FakeRunner(fail={"SD-POS-04"})))
    r = next(x for x in first.results if x.case_key == "SD-POS-04")
    assert (r.impact, r.likelihood, r.zone) == (3, 3, "critica")  # prioridad 1 + fallo reciente
    ok = next(x for x in first.results if x.case_key == "SD-POS-01")
    assert (ok.impact, ok.likelihood, ok.zone) == (3, 2, "critica")  # sin historial: Media

    for _ in range(3):  # tres corridas OK seguidas: la probabilidad baja
        last = execute_run(settings, factory(FakeRunner()))
    stable = next(x for x in last.results if x.case_key == "SD-POS-01")
    assert stable.likelihood == 1 and stable.zone == "vigilar"
    stored = json.loads(settings.paths.runs_file.read_text())[-1]["results"][0]
    assert {"impact", "likelihood", "zone"} <= set(stored)
