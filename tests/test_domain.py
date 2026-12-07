from qe_testingtrace.domain.models import RiskLevel, Scenario
from qe_testingtrace.domain.risk import compute_risk, learned_boost, level_for, prioritize
from qe_testingtrace.domain.scenarios import build_scenarios, has_login_form

PAGE = {
    "url": "https://www.saucedemo.com/",
    "capabilities": {"has_user_field": True, "has_pass_field": True},
}


def scenarios() -> list[Scenario]:
    return build_scenarios(PAGE, valid_user="u", locked_user="l", password="s3cr3t-pw")


def test_level_thresholds():
    assert level_for(75) is RiskLevel.HIGH
    assert level_for(74) is RiskLevel.MEDIUM
    assert level_for(50) is RiskLevel.MEDIUM
    assert level_for(49) is RiskLevel.LOW


def test_learned_boost_is_capped():
    assert learned_boost(0) == 0
    assert learned_boost(2) == 10
    assert learned_boost(99) == 20


def test_score_is_clamped_to_100():
    first = scenarios()[0]
    _, score = compute_risk(first, learned=50)
    assert score == 100


def test_prioritize_orders_by_risk_and_boosts_failing_case():
    base = [s.case_key for s, _, _ in prioritize(scenarios())]
    assert base[0] == "SD-NEG-05"
    boosted = prioritize(scenarios(), {"sd-neg-04": 4})
    scores = {s.case_key: score for s, _, score in boosted}
    neg04 = next(s for s in scenarios() if s.case_key == "SD-NEG-04")
    assert scores["SD-NEG-04"] == compute_risk(neg04)[1] + 20


def test_scenarios_are_gherkin_and_hide_password():
    for s in scenarios():
        assert s.bdd_scenario.startswith("Scenario:")
        assert "Given" in s.bdd_scenario and "Then" in s.bdd_scenario
        assert "s3cr3t-pw" not in repr(s)
    assert "invalid_password_check" not in repr(scenarios()[2])


def test_has_login_form():
    assert has_login_form(PAGE)
    assert not has_login_form({"capabilities": {"has_user_field": True}})


def test_catalog_is_consistent_with_runner_and_features():
    from qe_testingtrace.domain.models import Kind
    from qe_testingtrace.domain.scenarios import FEATURES
    from qe_testingtrace.runner.flows import FLOWS

    catalog = scenarios()
    assert len({s.case_key for s in catalog}) == len(catalog)
    assert {s.flow for s in catalog} <= set(FLOWS)
    assert {s.feature for s in catalog} == set(FEATURES)  # ninguna capacidad sin caso
    kinds = {s.kind for s in catalog}
    assert kinds == {Kind.HAPPY, Kind.UNHAPPY}
    assert all(s.kind is Kind.UNHAPPY for s in catalog if "NEG" in s.case_key)
    assert all(s.kind is Kind.HAPPY for s in catalog if "POS" in s.case_key)
