from qe_testingtrace.domain.coverage import compute_coverage
from qe_testingtrace.runner.service import prune_traces


def item(key, status, level, score, feature, kind):
    return {
        "case_key": key,
        "status": status,
        "risk_level": level,
        "risk_score": score,
        "feature": feature,
        "kind": kind,
        "title": key,
    }


RESULTS = [
    item("A", "PASSED", "ALTO", 90, "login", "happypath"),
    item("B", "FAILED", "ALTO", 80, "checkout", "happypath"),
    item("C", "PASSED", "BAJO", 30, "sort", "unhappypath"),
]


def test_risk_weighted_coverage_penalizes_high_risk_failures():
    cov = compute_coverage(RESULTS, ["login", "checkout", "sort", "logout"])
    assert (cov.total, cov.passed, cov.failed) == (3, 2, 1)
    assert cov.risk_weighted_pct == round((90 + 30) / 200 * 100, 1)  # 60.0, no 66.7
    assert cov.by_risk["ALTO"].total == 2 and cov.by_risk["ALTO"].passed == 1
    assert cov.by_kind["unhappypath"].pct == 100.0
    assert cov.open_risks[0]["case_key"] == "B"


def test_feature_coverage_gaps_and_verified():
    cov = compute_coverage(RESULTS, ["login", "checkout", "sort", "logout"])
    assert cov.covered_features == ("login", "checkout", "sort")
    assert cov.verified_features == ("login", "sort")  # checkout tiene un fallo
    assert cov.gaps == ("logout",)
    assert cov.feature_coverage_pct == 75.0


def test_old_records_without_feature_or_kind_do_not_break():
    cov = compute_coverage([{"status": "PASSED", "risk_score": 50}], None)
    assert cov.total == 1 and cov.by_feature["login"].total == 1
    assert compute_coverage([], None).risk_weighted_pct == 0.0


def test_prune_traces_keeps_most_recent_runs(tmp_path):
    for name in ("local_1", "local_2", "local_3"):
        (tmp_path / name).mkdir()
        (tmp_path / name / "x.zip").write_bytes(b"z")
    assert prune_traces(tmp_path, keep=1) == ["local_1", "local_2"]
    assert [p.name for p in tmp_path.iterdir()] == ["local_3"]
    assert prune_traces(tmp_path / "missing", keep=1) == []


def test_prune_removes_empty_traces_directory(tmp_path):
    root = tmp_path / "traces"
    (root / "local_1").mkdir(parents=True)
    (root / "local_1" / "x.zip").write_bytes(b"z")
    assert prune_traces(root, keep=0) == ["local_1"]
    assert not root.exists()
