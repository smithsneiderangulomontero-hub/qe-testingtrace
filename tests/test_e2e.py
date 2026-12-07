import pytest

from qe_testingtrace.runner.service import execute_run

pytestmark = pytest.mark.e2e


@pytest.mark.parametrize("workers,reuse", [(1, False), (3, False), (3, True)])
def test_real_run_against_saucedemo(settings, workers, reuse):
    from dataclasses import replace

    settings = replace(
        settings, runner=replace(settings.runner, workers=workers, reuse_session=reuse)
    )
    record = execute_run(settings)
    assert record.failed == 0
    assert len(record.results) == 12
    assert set(record.discovered_features) == {
        "login",
        "inventory",
        "sort",
        "cart",
        "checkout",
        "logout",
    }
    assert all(r.steps for r in record.results)
    assert not settings.paths.traces.exists()  # sin trazas pesadas por defecto
    events = settings.paths.events_log.read_text().splitlines()
    assert 0 < len(events) < 200
    assert settings.paths.events_log.stat().st_size < 100_000
