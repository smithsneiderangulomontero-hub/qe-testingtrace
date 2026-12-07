"""Catálogo de escenarios BDD de login para SauceDemo."""

from __future__ import annotations

from typing import Any

from qe_testingtrace.domain.models import ExpectedMode, Scenario

_LOGIN_LABELS_NEG = ("unhappypath", "login", "regression")


def _precondition(capabilities: dict[str, Any]) -> str:
    has_user = bool(capabilities.get("has_user_field", True))
    has_pass = bool(capabilities.get("has_pass_field", True))
    if has_user and has_pass:
        return "the username and password fields are visible"
    if has_user:
        return "the username field is visible"
    return "the login form is displayed"


def has_login_form(page_info: dict[str, Any]) -> bool:
    caps = page_info.get("capabilities", {})
    return bool(caps.get("has_user_field")) and bool(caps.get("has_pass_field"))


def build_login_scenarios(
    page_info: dict[str, Any],
    *,
    valid_user: str,
    locked_user: str,
    password: str,
) -> list[Scenario]:
    """Genera escenarios Gherkin (inglés) positivos y negativos para el login."""
    url = str(page_info.get("url") or "https://www.saucedemo.com")
    pre = _precondition(page_info.get("capabilities", {}))

    def gherkin(name: str, *steps: str) -> str:
        body = "\n".join(f"  {step}" for step in steps)
        return f"Scenario: {name}\n  Given the user is on '{url}'\n  And {pre}\n{body}"

    return [
        Scenario(
            case_key="SD-POS-01",
            title="SD-POS-01 Valid login redirects to inventory",
            priority_id=1,
            base_risk=82,
            labels=("happypath", "login", "regression"),
            username=valid_user,
            password=password,
            expected_mode=ExpectedMode.SUCCESS_INVENTORY,
            bdd_scenario=gherkin(
                "Valid login redirects to inventory",
                f"When the user enters valid username '{valid_user}' and password and submits the form",
                "Then the user is redirected to '/inventory.html'",
                "And the product inventory is displayed",
            ),
        ),
        Scenario(
            case_key="SD-NEG-01",
            title="SD-NEG-01 Locked user sees error message",
            priority_id=1,
            base_risk=80,
            labels=_LOGIN_LABELS_NEG,
            username=locked_user,
            password=password,
            expected_mode=ExpectedMode.ERROR_CONTAINS,
            expected_substring="locked out",
            bdd_scenario=gherkin(
                "Locked user sees error message",
                f"When the user attempts to log in with locked username '{locked_user}' and valid password",
                "Then access is denied and the user remains on the login page",
                "And a locked out error message is displayed",
            ),
        ),
        Scenario(
            case_key="SD-NEG-02",
            title="SD-NEG-02 Invalid password rejects login",
            priority_id=2,
            base_risk=66,
            labels=_LOGIN_LABELS_NEG,
            username=valid_user,
            password="invalid_password_check",
            expected_mode=ExpectedMode.ERROR_CONTAINS,
            expected_substring="Username and password do not match",
            bdd_scenario=gherkin(
                "Invalid password rejects login",
                f"When the user enters username '{valid_user}' with an invalid password and submits the form",
                "Then login is rejected",
                "And a credential mismatch error message is displayed",
            ),
        ),
        Scenario(
            case_key="SD-NEG-03",
            title="SD-NEG-03 Empty credentials show required username error",
            priority_id=2,
            base_risk=58,
            labels=_LOGIN_LABELS_NEG,
            username="",
            password="",
            expected_mode=ExpectedMode.ERROR_CONTAINS,
            expected_substring="Username is required",
            bdd_scenario=gherkin(
                "Empty credentials show required username error",
                "When the user submits the login form with empty username and password",
                "Then form submission does not navigate to inventory",
                "And a required username error message is displayed",
            ),
        ),
        Scenario(
            case_key="SD-NEG-04",
            title="SD-NEG-04 Non-existent user shows authentication error",
            priority_id=3,
            base_risk=52,
            labels=_LOGIN_LABELS_NEG,
            username="ghost_user_qa_01",
            password=password,
            expected_mode=ExpectedMode.ERROR_CONTAINS,
            expected_substring="Username and password do not match",
            bdd_scenario=gherkin(
                "Non-existent user shows authentication error",
                "When the user enters a non-existent username and a password and submits the form",
                "Then login fails",
                "And an authentication error message is displayed",
            ),
        ),
    ]
