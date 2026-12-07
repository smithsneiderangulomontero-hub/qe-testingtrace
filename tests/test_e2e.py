import pytest

from qe_testingtrace.runner.service import execute_run

pytestmark = pytest.mark.e2e


def test_real_run_against_saucedemo(settings):
    record = execute_run(settings)
    assert record.failed == 0
    assert len(record.results) == 5
