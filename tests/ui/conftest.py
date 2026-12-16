"""Capa pytest-playwright sobre los mismos Page Objects que usa el runner.

Fixtures: ``ui`` (páginas de la pestaña actual) y ``logged_in`` (catálogo con sesión iniciada).
Cada test deja una captura con el banner de URL en ``artifacts/pytest_evidence/``.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from playwright.sync_api import Page

from qe_testingtrace.pages import InventoryPage, Ui
from qe_testingtrace.runner.browser import capture_evidence, origin_of
from qe_testingtrace.settings import Settings, load_settings


@pytest.fixture(scope="session")
def ui_settings() -> Settings:
    return load_settings()


@pytest.fixture
def ui(page: Page, ui_settings: Settings) -> Ui:
    page.set_default_timeout(ui_settings.runner.timeout_ms)
    return Ui(page, origin_of(ui_settings.target.url))


@pytest.fixture
def logged_in(ui: Ui, ui_settings: Settings) -> InventoryPage:
    ui.login.open()
    return ui.login.login(ui_settings.target.valid_user, ui_settings.target.password)


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item: pytest.Item, call: pytest.CallInfo[None]) -> Iterator[None]:
    outcome: Any = yield
    report = outcome.get_result()
    setattr(item, f"rep_{report.when}", report)


@pytest.fixture(autouse=True)
def evidence(request: pytest.FixtureRequest, page: Page, ui_settings: Settings) -> Iterator[None]:
    """Captura de evidencia (con la URL probada) al terminar cada test."""
    yield
    report = getattr(request.node, "rep_call", None)
    if report is not None:
        directory = ui_settings.paths.artifacts / "pytest_evidence"
        capture_evidence(page, directory, request.node.name, report.passed)
