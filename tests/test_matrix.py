import pytest

from qe_testingtrace.domain.matrix import (
    Zone,
    impact_from_priority,
    impact_from_risk_level,
    likelihood_from_history,
    status_history,
    zone_for,
)
from qe_testingtrace.reporting.riskmatrix import (
    MatrixItem,
    gate,
    items_from_results,
    render_risk_matrix,
)

P, F = "PASSED", "FAILED"


def test_impact_mapping():
    assert [impact_from_priority(p) for p in (1, 2, 3, 9)] == [3, 2, 1, 1]
    assert [impact_from_risk_level(x) for x in ("ALTO", "medio", "BAJO", "?")] == [3, 2, 1, 1]


@pytest.mark.parametrize(
    "history,expected",
    [
        ([], 2),  # sin datos no se asume seguro
        ([P], 2),
        ([P, P], 2),
        ([P, P, P], 1),  # evidencia estable
        ([F], 3),  # último fallo
        ([F, P, P, P], 3),
        ([P, F, P, P], 2),  # 1 fallo de 4 (25 %, bajo el umbral del 30 %): media
        ([P, P, P, P, P, P, P, P, P, F], 2),  # 1/10 antiguo: media, no baja
        ([P, F, F, P], 3),  # 50 %
        ([P] * 10 + [F] * 5, 1),  # los fallos fuera de la ventana de 10 no cuentan
    ],
)
def test_likelihood(history, expected):
    assert likelihood_from_history(history) == expected


@pytest.mark.parametrize(
    "impact,likelihood,zone",
    [
        (3, 3, Zone.CRITICAL),
        (3, 2, Zone.CRITICAL),
        (2, 3, Zone.CRITICAL),
        (2, 2, Zone.WATCH),
        (3, 1, Zone.WATCH),
        (1, 3, Zone.WATCH),
        (2, 1, Zone.LOW),
        (1, 2, Zone.LOW),
        (1, 1, Zone.LOW),
    ],
)
def test_zone(impact, likelihood, zone):
    assert zone_for(impact, likelihood) is zone


def test_status_history_is_newest_first_and_limited():
    runs = [{"results": [{"case_key": "A", "status": s}]} for s in (P, F, P, P)]
    assert status_history(runs)["A"] == [P, P, F, P]
    assert status_history(runs, limit=2)["A"] == [P, P]
    old = {"results": [{"title": "SD-X-1 algo", "status": "FAILED"}]}
    assert status_history([old])["SD-X-1"] == [F]


def item(key, impact, likelihood, status):
    return MatrixItem(key, f"{key} t", impact, likelihood, status)


def test_gate_only_looks_at_critical_zone():
    assert gate([item("A", 3, 1, P), item("B", 1, 3, F)])[0] == "go"  # fallo fuera de lo crítico
    assert gate([item("A", 3, 3, F), item("B", 3, 3, "UNTESTED")])[0] == "nogo"
    assert gate([item("A", 3, 2, "UNTESTED")])[0] == "pending"
    code, msg = gate([item("A", 3, 3, F)])
    assert code == "nogo" and "A" in msg


def test_render_places_cases_in_cells_escapes_and_links():
    xss = "<b>x</b>"
    html_out = render_risk_matrix([item(xss, 3, 3, F), item("OK-1", 1, 1, P)], link=True)
    assert xss not in html_out and "&lt;b&gt;" in html_out
    assert html_out.count("rmx-cell") == 9
    assert 'href="/cases/OK-1"' in html_out and "NO-GO" in html_out
    assert (
        "href="
        not in render_risk_matrix([item("A", 1, 1, P)], link=False)
        .split("rmx-legend")[0]
        .split("rmx-grid")[1]
    )
    assert render_risk_matrix([]) == ""


def test_items_from_results_requires_matrix_fields():
    ok = {"case_key": "A", "status": "PASSED", "impact": 3, "likelihood": 1, "title": "t"}
    assert items_from_results([ok])[0].zone is Zone.WATCH
    assert items_from_results([{"case_key": "A", "status": "PASSED"}]) is None  # registro antiguo
    assert items_from_results([]) is None
