"""Login: happy y unhappy path con Page Objects (requiere red)."""

from __future__ import annotations

import pytest

from qe_testingtrace.pages import Ui
from qe_testingtrace.settings import Settings

pytestmark = pytest.mark.ui


@pytest.mark.risk("alto")
def test_valid_login_shows_inventory(ui: Ui, ui_settings: Settings) -> None:
    ui.login.open()
    inventory = ui.login.login(ui_settings.target.valid_user, ui_settings.target.password)

    assert "/inventory.html" in inventory.url
    assert inventory.products.count() > 0


@pytest.mark.risk("alto")
def test_locked_user_sees_error(ui: Ui, ui_settings: Settings) -> None:
    ui.login.open()
    ui.login.submit(ui_settings.target.locked_user, ui_settings.target.password)

    assert "locked out" in ui.login.error_text().lower()
    assert "/inventory.html" not in ui.login.url


@pytest.mark.risk("medio")
def test_invalid_password_is_rejected(ui: Ui, ui_settings: Settings) -> None:
    ui.login.open()
    ui.login.submit(ui_settings.target.valid_user, "invalid_password_check")

    assert "do not match" in ui.login.error_text()


@pytest.mark.risk("alto")
def test_protected_route_requires_session(ui: Ui) -> None:
    ui.inventory.open()

    ui.login.wait_for_form()
    assert "logged in" in ui.login.error_text()
