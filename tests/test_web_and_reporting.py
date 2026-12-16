import json
import re
import threading
import urllib.error
import urllib.request
from urllib.parse import quote

import pytest

from qe_testingtrace.domain.scenarios import build_scenarios
from qe_testingtrace.reporting.executive import render_executive_report
from qe_testingtrace.reporting.testsmeil import render_route
from qe_testingtrace.web.server import create_server

XSS = "<script>alert(1)</script>"
RUN = {
    "run_id": XSS,
    "name": XSS,
    "target_url": XSS,
    "timestamp": "2026-01-01T00:00:00",
    "summary": {"total": 1, "passed": 0, "failed": 1},
    "discovered_features": [XSS],
    "skipped": [XSS],
    "results": [
        {
            "case_id": 1,
            "case_key": XSS,
            "title": XSS,
            "feature": XSS,
            "kind": XSS,
            "status": "FAILED",
            "risk_level": XSS,
            "detail": XSS,
            "bdd_scenario": XSS,
            "labels": [XSS],
            "screenshot": '"><img src=x onerror=alert(1)>.png',
            "trace": XSS,
            "impact": 3,
            "likelihood": 3,
            "zone": XSS,
            "steps": [{"name": XSS, "status": "FAILED", "elapsed_ms": 3}],
        }
    ],
}
DEFINITIONS = build_scenarios(
    {"url": "https://www.saucedemo.com", "capabilities": {}},
    valid_user="standard_user",
    locked_user="locked_out_user",
    password="secret_sauce",
)


def all_pages(runs):
    paths = [
        "/",
        "/cases",
        "/runs",
        f"/cases/{quote(XSS, safe='')}",
        f"/runs/{quote(XSS, safe='')}",
    ]
    return [(p, render_route(p, runs, DEFINITIONS)) for p in paths]


def test_untrusted_data_is_escaped_in_every_page():
    for path, page in all_pages([RUN]):
        assert page is not None and page.status == 200, path
        assert XSS not in page.body, path
        assert "<img src=x" not in page.body, path
    assert XSS not in render_executive_report(RUN)
    assert "<img src=x" not in render_executive_report(RUN)


def test_pages_have_no_inline_scripts():
    for path, page in all_pages([RUN]):
        assert page is not None
        assert not re.search(r"<script(?![^>]*\bsrc=)", page.body), path
        assert not re.search(r"\son\w+=", page.body), path


def test_unknown_routes():
    assert render_route("/runs/nope", [RUN], DEFINITIONS).status == 404
    assert render_route("/cases/nope", [RUN], DEFINITIONS).status == 404
    assert render_route("/static/x", [RUN], DEFINITIONS) is None
    assert render_route("/etc/passwd", [RUN], DEFINITIONS) is None


def test_empty_history_still_renders_defined_cases_as_untested():
    overview = render_route("/", [], DEFINITIONS).body
    assert "TestSmeil" in overview and "Test Cases" in overview
    cases = render_route("/cases", [], DEFINITIONS).body
    assert cases.count("<tr data-row") == len(DEFINITIONS)
    assert "UNTESTED" in cases
    assert "Aún no hay casos" in render_route("/", [], []).body


@pytest.fixture
def server(paths):
    paths.artifacts.mkdir(parents=True)
    run = {
        **RUN,
        "run_id": "r1",
        "name": "Run uno",
        "results": [{**RUN["results"][0], "case_key": "SD-POS-01"}],
    }
    paths.runs_file.write_text(json.dumps([run]))
    (paths.evidence / "r1").mkdir(parents=True)
    (paths.evidence / "r1" / "a.png").write_bytes(b"\x89PNG")
    (paths.evidence / "r1" / "b.jpg").write_bytes(b"\xff\xd8\xff")
    (paths.evidence / "r1" / "secret.txt").write_text("nope")
    (paths.artifacts / "top.png").write_bytes(b"\x89PNG")
    srv = create_server(paths, port=0, definitions=DEFINITIONS)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()
    srv.server_close()


def get(url, headers=None):
    req = urllib.request.Request(url, headers=headers or {})  # noqa: S310
    try:
        return urllib.request.urlopen(req, timeout=5)  # noqa: S310
    except urllib.error.HTTPError as exc:
        return exc


def test_all_routes_and_security_headers(server):
    for path in [
        "/",
        "/cases",
        "/runs",
        "/logs",
        "/runs/r1",
        "/cases/SD-POS-01",
        "/cases/SD-NEG-01",
    ]:
        res = get(server + path)
        assert res.status == 200, path
        csp = res.headers["Content-Security-Policy"]
        assert "default-src 'none'" in csp and "script-src 'self'" in csp
        assert "unsafe-inline" not in csp.split("script-src")[1].split(";")[0]
        assert res.headers["X-Content-Type-Options"] == "nosniff"
        assert XSS not in res.read().decode()
    assert get(server + "/runs/missing").status == 404


def test_static_assets_and_version(server):
    css = get(server + "/static/testsmeil.css")
    assert css.status == 200 and css.headers["Content-Type"].startswith("text/css")
    js = get(server + "/static/testsmeil.js")
    assert js.status == 200 and "javascript" in js.headers["Content-Type"]
    assert "version" in json.load(get(server + "/api/version"))
    assert get(server + "/static/other.js").status == 404


def test_only_pngs_served_and_no_traversal(server):
    assert get(server + "/evidence/r1/a.png").status == 200
    jpg = get(server + "/evidence/r1/b.jpg")
    assert jpg.status == 200 and jpg.headers["Content-Type"] == "image/jpeg"
    assert get(server + "/evidence/r1/secret.txt").status == 404
    assert get(server + "/evidence/a.png").status == 404  # falta la carpeta del run
    assert get(server + "/evidence/r1/x/a.png").status == 404  # sin subrutas
    assert get(server + "/evidence/..%2Ftop.png").status == 404
    assert get(server + "/evidence/r1/..%2F..%2Ftop.png").status == 404
    assert get(server + "/evidence/%2E%2E/top.png").status == 404
    assert get(server + "/artifacts/runs.json").status == 404
    assert get(server + "/nope").status == 404


def test_foreign_host_header_is_rejected(server):
    assert get(server + "/", {"Host": "evil.example"}).status == 403


def test_logs_page_reads_the_jsonl_file(server, paths):
    from qe_testingtrace.storage.events import EventLog

    log = EventLog(paths.events_log, "r1")
    log.emit("run.start", target="https://x")
    log.emit("case.end", "error", case_key="SD-POS-01", status="FAILED", detail=XSS)
    body = get(server + "/logs").read().decode()
    assert "run.start" in body and "SD-POS-01" in body and "FAILED" in body
    assert XSS not in body
    only = get(server + "/logs?run=r1&level=warn").read().decode()
    assert "case.end" in only and "run.start" not in only
    assert get(server + "/artifacts/events.jsonl").status == 404  # el JSONL no se sirve crudo


def test_risk_matrix_is_shown_in_overview_and_run_detail():
    overview = render_route("/", [RUN], DEFINITIONS).body
    assert "rmx-grid" in overview and "Quality gate" in overview
    run = render_route(f"/runs/{quote(XSS, safe='')}", [RUN], DEFINITIONS).body
    assert "rmx-grid" in run and "NO-GO" in run  # el caso fallido está en zona crítica
    assert "Zona" in render_route("/cases", [RUN], DEFINITIONS).body
    assert "rmx-grid" in render_executive_report(RUN)
