"""Catálogo de escenarios BDD (happy y unhappy path) para SauceDemo.

Cada escenario declara la capacidad (``feature``) que cubre; solo se ejecutan los
de capacidades que la inspección con Playwright detectó realmente en el sitio.
"""

from __future__ import annotations

from typing import Any

from qe_testingtrace.domain.models import ExpectedMode, Scenario

# Capacidades que el catálogo sabe cubrir, en orden de descubrimiento.
FEATURES = ("login", "inventory", "sort", "cart", "checkout", "logout")

_HAPPY = "happypath"
_UNHAPPY = "unhappypath"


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


def build_scenarios(
    page_info: dict[str, Any],
    *,
    valid_user: str,
    locked_user: str,
    password: str,
) -> list[Scenario]:
    """Genera el catálogo completo de escenarios Gherkin (inglés)."""
    url = str(page_info.get("url") or "https://www.saucedemo.com")
    pre = _precondition(page_info.get("capabilities", {}))

    def login_gherkin(name: str, *steps: str) -> str:
        body = "\n".join(f"  {step}" for step in steps)
        return f"Scenario: {name}\n  Given the user is on '{url}'\n  And {pre}\n{body}"

    def session_gherkin(name: str, *steps: str) -> str:
        body = "\n".join(f"  {step}" for step in steps)
        return (
            f"Scenario: {name}\n  Given the user is on '{url}'\n"
            f"  And the user is logged in as '{valid_user}'\n{body}"
        )

    def case(
        key: str,
        title: str,
        feature: str,
        flow: str,
        priority: int,
        risk: int,
        labels: tuple[str, ...],
        gherkin: str,
        *,
        user: str = valid_user,
        pwd: str = password,
        mode: ExpectedMode = ExpectedMode.SUCCESS_INVENTORY,
        expected: str = "",
    ) -> Scenario:
        return Scenario(
            case_key=key,
            title=f"{key} {title}",
            feature=feature,
            flow=flow,
            priority_id=priority,
            base_risk=risk,
            labels=labels,
            username=user,
            password=pwd,
            bdd_scenario=gherkin,
            expected_mode=mode,
            expected_substring=expected,
        )

    neg = (_UNHAPPY, "login", "regression")
    return [
        case(
            "SD-POS-01",
            "Valid login redirects to inventory",
            "login",
            "login",
            1,
            82,
            (_HAPPY, "login", "regression"),
            login_gherkin(
                "Valid login redirects to inventory",
                f"When the user enters valid username '{valid_user}' and password and submits the form",
                "Then the user is redirected to '/inventory.html'",
                "And the product inventory is displayed",
            ),
        ),
        case(
            "SD-NEG-01",
            "Locked user sees error message",
            "login",
            "login",
            1,
            80,
            neg,
            login_gherkin(
                "Locked user sees error message",
                f"When the user attempts to log in with locked username '{locked_user}' and valid password",
                "Then access is denied and the user remains on the login page",
                "And a locked out error message is displayed",
            ),
            user=locked_user,
            mode=ExpectedMode.ERROR_CONTAINS,
            expected="locked out",
        ),
        case(
            "SD-NEG-02",
            "Invalid password rejects login",
            "login",
            "login",
            2,
            66,
            neg,
            login_gherkin(
                "Invalid password rejects login",
                f"When the user enters username '{valid_user}' with an invalid password and submits the form",
                "Then login is rejected",
                "And a credential mismatch error message is displayed",
            ),
            pwd="invalid_password_check",
            mode=ExpectedMode.ERROR_CONTAINS,
            expected="Username and password do not match",
        ),
        case(
            "SD-NEG-03",
            "Empty credentials show required username error",
            "login",
            "login",
            2,
            58,
            neg,
            login_gherkin(
                "Empty credentials show required username error",
                "When the user submits the login form with empty username and password",
                "Then form submission does not navigate to inventory",
                "And a required username error message is displayed",
            ),
            user="",
            pwd="",
            mode=ExpectedMode.ERROR_CONTAINS,
            expected="Username is required",
        ),
        case(
            "SD-NEG-04",
            "Non-existent user shows authentication error",
            "login",
            "login",
            3,
            52,
            neg,
            login_gherkin(
                "Non-existent user shows authentication error",
                "When the user enters a non-existent username and a password and submits the form",
                "Then login fails",
                "And an authentication error message is displayed",
            ),
            user="ghost_user_qa_01",
            mode=ExpectedMode.ERROR_CONTAINS,
            expected="Username and password do not match",
        ),
        case(
            "SD-NEG-05",
            "Protected inventory page requires an active session",
            "login",
            "protected_route",
            1,
            84,
            (_UNHAPPY, "security", "login", "regression"),
            f"Scenario: Protected inventory page requires an active session\n"
            f"  Given the user has no active session\n"
            f"  When the user opens '{url.rstrip('/')}/inventory.html' directly\n"
            "  Then the user is sent back to the login page\n"
            "  And an access denied error message is displayed",
            user="",
            pwd="",
            mode=ExpectedMode.ERROR_CONTAINS,
            expected="when you are logged in",
        ),
        case(
            "SD-POS-06",
            "Inventory lists products with name and price",
            "inventory",
            "inventory_listing",
            2,
            62,
            (_HAPPY, "inventory", "regression"),
            session_gherkin(
                "Inventory lists products with name and price",
                "When the user views the product catalog",
                "Then every product shows a name and a price",
            ),
        ),
        case(
            "SD-POS-02",
            "Sort products by price low to high",
            "sort",
            "sort_price_asc",
            3,
            48,
            (_HAPPY, "inventory", "regression"),
            session_gherkin(
                "Sort products by price low to high",
                "When the user sorts the catalog by 'Price (low to high)'",
                "Then the product prices are displayed in ascending order",
            ),
        ),
        case(
            "SD-POS-03",
            "Add product to cart updates the cart badge",
            "cart",
            "add_to_cart",
            1,
            78,
            (_HAPPY, "cart", "regression"),
            session_gherkin(
                "Add product to cart updates the cart badge",
                "When the user adds the first product to the cart",
                "Then the cart badge shows 1 item",
                "And the product button changes to remove",
            ),
        ),
        case(
            "SD-POS-04",
            "Complete purchase shows order confirmation",
            "checkout",
            "checkout_complete",
            1,
            88,
            (_HAPPY, "checkout", "regression"),
            session_gherkin(
                "Complete purchase shows order confirmation",
                "When the user adds a product, opens the cart and starts the checkout",
                "And the user submits valid customer information and finishes the order",
                "Then the order confirmation message is displayed",
            ),
        ),
        case(
            "SD-NEG-06",
            "Checkout without customer data shows validation error",
            "checkout",
            "checkout_missing_info",
            2,
            70,
            (_UNHAPPY, "checkout", "regression"),
            session_gherkin(
                "Checkout without customer data shows validation error",
                "When the user adds a product, opens the cart and starts the checkout",
                "And the user continues without entering customer information",
                "Then a required first name error message is displayed",
                "And the user remains on the checkout information step",
            ),
            mode=ExpectedMode.ERROR_CONTAINS,
            expected="First Name is required",
        ),
        case(
            "SD-POS-05",
            "Logout returns to the login page",
            "logout",
            "logout",
            2,
            60,
            (_HAPPY, "login", "regression"),
            session_gherkin(
                "Logout returns to the login page",
                "When the user opens the menu and selects logout",
                "Then the login form is displayed again",
            ),
        ),
    ]
