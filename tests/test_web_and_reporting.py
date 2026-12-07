import json
import threading
import urllib.error
import urllib.request

import pytest

from qe_testingtrace.reporting.dashboard import render_dashboard
from qe_testingtrace.reporting.executive import render_executive_report
from qe_testingtrace.web.server import create_server

XSS = "<script>alert(1)</script>"
RUN = {
    "run_id": XSS,
    "name": XSS,
    "target_url": XSS,
    "timestamp": "2026-01-01T00:00:00",
    "summary": {"total": 1, "passed": 0, "failed": 1},
    "results": [
        {
            "case_id": 1,
            "title": XSS,
            "status": "FAILED",
            "detail": XSS,
            "bdd_scenario": XSS,
            "labels": [XSS],
            "screenshot": '"><img src=x onerror=alert(1)>.png',
        }
    ],
}


@pytest.mark.parametrize("render", [lambda r: render_dashboard([r]), render_executive_report])
def test_untrusted_data_is_escaped(render):
    out = render(RUN)
    assert XSS not in out
    assert "<img src=x" not in out


@pytest.fixture
def server(paths):
    paths.artifacts.mkdir(parents=True)
    paths.runs_file.write_text(json.dumps([RUN]))
    (paths.artifacts / "fail_a.png").write_bytes(b"\x89PNG")
    (paths.artifacts / "secret.txt").write_text("nope")
    srv = create_server(paths, port=0)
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


def test_dashboard_has_security_headers(server):
    res = get(server + "/")
    assert res.status == 200
    assert "default-src 'none'" in res.headers["Content-Security-Policy"]
    assert res.headers["X-Content-Type-Options"] == "nosniff"
    assert XSS not in res.read().decode()


def test_version_endpoint(server):
    assert "version" in json.load(get(server + "/api/version"))


def test_only_pngs_served_and_no_traversal(server):
    assert get(server + "/artifacts/fail_a.png").status == 200
    assert get(server + "/artifacts/secret.txt").status == 404
    assert get(server + "/artifacts/runs.json").status == 404
    assert get(server + "/artifacts/..%2F..%2Fetc%2Fpasswd.png").status == 404
    assert get(server + "/nope").status == 404


def test_foreign_host_header_is_rejected(server):
    assert get(server + "/", {"Host": "evil.example"}).status == 403
