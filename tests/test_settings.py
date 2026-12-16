import pytest

from qe_testingtrace.settings import ConfigError, load_settings


def test_defaults(tmp_path):
    s = load_settings(tmp_path, environ={})
    assert s.target.url == "https://www.saucedemo.com"
    assert s.runner.headless is True
    assert s.runner.trace_runs == 0  # trazas pesadas desactivadas por defecto
    assert s.runner.log_max_kb == 1024
    assert s.runner.evidence_runs == 5
    assert s.paths.evidence == tmp_path / "artifacts" / "evidence"
    assert s.runner.workers == 3 and s.runner.reuse_session is False
    assert s.paths.events_log == tmp_path / "artifacts" / "events.jsonl"
    assert s.paths.artifacts == tmp_path / "artifacts"


def test_password_not_in_repr(tmp_path):
    s = load_settings(tmp_path, environ={"SAUCE_PASSWORD": "hunter2"})
    assert "hunter2" not in repr(s)


@pytest.mark.parametrize(
    "env",
    [
        {"BASE_URL": "ftp://x"},
        {"BASE_URL": "http://example.com"},
        {"QA_TIMEOUT_MS": "abc"},
        {"QA_HEADLESS": "maybe"},
        {"QA_WORKERS": "0"},
        {"QA_WORKERS": "x"},
        {"QA_REUSE_SESSION": "quizas"},
    ],
)
def test_invalid_values_rejected(tmp_path, env):
    with pytest.raises(ConfigError):
        load_settings(tmp_path, environ=env)


def test_http_allowed_on_localhost(tmp_path):
    s = load_settings(tmp_path, environ={"BASE_URL": "http://localhost:3000/"})
    assert s.target.url == "http://localhost:3000"


def test_dotenv_is_read_and_env_wins(tmp_path, monkeypatch):
    (tmp_path / ".env").write_text("SAUCE_VALID_USER=from_file\nQA_MAX_RUNS=7\n")
    monkeypatch.setenv("QA_MAX_RUNS", "9")
    monkeypatch.delenv("SAUCE_VALID_USER", raising=False)
    s = load_settings(tmp_path)
    assert s.target.valid_user == "from_file"
    assert s.runner.max_runs == 9


def test_workers_and_session_flags_are_read(tmp_path):
    s = load_settings(tmp_path, environ={"QA_WORKERS": "5", "QA_REUSE_SESSION": "true"})
    assert s.runner.workers == 5 and s.runner.reuse_session is True
