from qe_testingtrace.domain.scenarios import build_scenarios
from qe_testingtrace.reporting.charts import Slice, donut, progress_bar, trend_bars
from qe_testingtrace.reporting.data import build_cases, case_key, format_timestamp, run_stats

DEFS = build_scenarios(
    {"url": "https://x", "capabilities": {}}, valid_user="u", locked_user="l", password="p"
)


def run(run_id, *results):
    return {
        "run_id": run_id,
        "timestamp": f"2026-01-0{run_id[-1]}T10:00:00+01:00",
        "results": list(results),
    }


def res(key, status, score=90):
    return {
        "case_key": key,
        "title": f"{key} t",
        "status": status,
        "risk_score": score,
        "risk_level": "ALTO",
        "feature": "login",
        "kind": "happypath",
        "elapsed": "1s",
    }


def test_defined_cases_without_runs_are_untested():
    cases = build_cases([], DEFS)
    assert len(cases) == len(DEFS) == 12
    assert {c.status for c in cases} == {"UNTESTED"}
    assert cases[0].risk_score >= cases[-1].risk_score  # ordenados por riesgo


def test_latest_result_wins_and_history_is_newest_first():
    runs = [run("r1", res("SD-POS-01", "FAILED")), run("r2", res("SD-POS-01", "PASSED"))]
    case = next(c for c in build_cases(runs, DEFS) if c.key == "SD-POS-01")
    assert case.status == "PASSED" and case.last_run_id == "r2"
    assert [h["run_id"] for h in case.history] == ["r2", "r1"]


def test_cases_only_in_history_are_included_and_old_records_get_a_key():
    old = {"case_id": 3, "title": "SD-OLD-9 something", "status": "PASSED"}
    assert case_key(old) == "SD-OLD-9"
    keys = {c.key for c in build_cases([run("r1", old)], DEFS)}
    assert "SD-OLD-9" in keys and len(keys) == 13


def test_run_stats_and_timestamp():
    st = run_stats(run("r1", res("A", "PASSED"), res("B", "FAILED"), res("C", "PASSED")))
    assert (st.total, st.passed, st.failed) == (3, 2, 1) and round(st.pass_pct) == 67
    assert format_timestamp("2026-01-01T10:00:00.123+01:00") == "2026-01-01 10:00:00"
    assert format_timestamp("2026-01-01T10:00:00+01:00") == "2026-01-01 10:00:00"


def test_donut_handles_zero_single_and_multiple_slices():
    assert "stroke-dasharray" not in donut([Slice("a", 0, "#fff")], "t")
    one = donut([Slice("a", 5, "#fff"), Slice("b", 0, "#000")], "t")
    assert one.count("stroke-dasharray") == 1 and "100.000 0.000" in one
    two = donut([Slice("a", 1, "#fff"), Slice("b", 3, "#000")], "t")
    assert "25.000 75.000" in two and "75.000 25.000" in two


def test_progress_and_trend_charts():
    assert "width:75.00%" in progress_bar(3, 1) and "75% passed" in progress_bar(3, 1)
    assert "seg-untested" in progress_bar(1, 0, 3)
    assert progress_bar(0, 0).count("span") == 0
    assert trend_bars([], "x") == ""
    assert "<rect" in trend_bars([("r1", 100.0), ("r2", 40.0)], "x")
