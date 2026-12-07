"""Flujos de navegador de SauceDemo: un flujo por tipo de escenario.

Cada flujo registra sus pasos Gherkin en un ``StepRecorder`` (la traza legible del
caso), lanza ``CheckFailed`` cuando una aserción de negocio falla y devuelve el
texto de detalle cuando pasa. Los errores de Playwright (timeouts, navegación)
se propagan al llamador.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager

from playwright.sync_api import Page
from playwright.sync_api import TimeoutError as PlaywrightTimeout

from qe_testingtrace.domain.models import ExpectedMode, Scenario, Status, StepResult

SEL_USER = "#user-name"
SEL_PASSWORD = "#password"
SEL_SUBMIT = "#login-button"
SEL_ERROR = "[data-test='error']"
SEL_PRODUCT = ".inventory_item"
SEL_PRODUCT_NAME = ".inventory_item_name"
SEL_PRODUCT_PRICE = ".inventory_item_price"
SEL_SORT = "[data-test='product-sort-container']"
SEL_ADD = "button[data-test^='add-to-cart']"
SEL_REMOVE = "button[data-test^='remove']"
SEL_BADGE = ".shopping_cart_badge"
SEL_CART = "[data-test='shopping-cart-link']"
SEL_CHECKOUT = "[data-test='checkout']"
SEL_MENU = "#react-burger-menu-btn"
SEL_LOGOUT = "#logout_sidebar_link"

CUSTOMER = {"firstName": "QA", "lastName": "Tester", "postalCode": "28001"}


class CheckFailed(Exception):
    """Una aserción de negocio no se cumplió (distinto de un fallo técnico)."""


class StepRecorder:
    """Acumula los pasos ejecutados, con su estado y duración."""

    def __init__(self, session_restored: bool = False) -> None:
        self.steps: list[StepResult] = []
        # True si el contexto del navegador ya trae la sesión guardada (sin login manual).
        self.session_restored = session_restored

    @contextmanager
    def step(self, name: str) -> Iterator[None]:
        started = time.perf_counter()
        try:
            yield
        except Exception:
            self._add(name, Status.FAILED, started)
            raise
        self._add(name, Status.PASSED, started)

    def passed(self, name: str, started: float) -> None:
        """Registra un paso correcto cuyo cronómetro empezó en ``started``."""
        self._add(name, Status.PASSED, started)

    def _add(self, name: str, status: Status, started: float) -> None:
        self.steps.append(StepResult(name, status, round((time.perf_counter() - started) * 1000)))


Flow = Callable[[Page, Scenario, str, StepRecorder], str]


def _open_login(page: Page, origin: str, rec: StepRecorder) -> None:
    with rec.step(f"Given the user is on '{origin}'"):
        page.goto(origin, wait_until="domcontentloaded")


def _submit_login(page: Page, user: str, password: str) -> None:
    page.locator(SEL_USER).fill(user)
    page.locator(SEL_PASSWORD).fill(password)
    page.locator(SEL_SUBMIT).click()


def _login(page: Page, scenario: Scenario, origin: str, rec: StepRecorder) -> None:
    if rec.session_restored:
        started = time.perf_counter()
        try:
            page.goto(f"{origin}/inventory.html", wait_until="domcontentloaded")
            page.locator(SEL_PRODUCT).first.wait_for(state="visible", timeout=5_000)
        except PlaywrightTimeout:
            pass  # sesión inválida o caducada: se hace el login normal
        else:
            rec.passed(
                f"Given the user is logged in as '{scenario.username}' (saved session)", started
            )
            return
    _open_login(page, origin, rec)
    with rec.step(f"And the user is logged in as '{scenario.username}'"):
        _submit_login(page, scenario.username, scenario.password)
        page.wait_for_url("**/inventory.html")
        page.locator(SEL_PRODUCT).first.wait_for(state="visible")


def _add_first_product(page: Page) -> None:
    page.locator(SEL_ADD).first.click()


def _error_text(page: Page) -> str:
    box = page.locator(SEL_ERROR)
    box.wait_for(state="visible")
    return (box.inner_text() or "").strip()


def _expect_error(scenario: Scenario, text: str) -> str:
    expected = scenario.expected_substring
    if expected and expected.lower() not in text.lower():
        raise CheckFailed(f"Error distinto al esperado: '{text}' (esperado: '{expected}').")
    return f"Validación negativa correcta: '{text}'."


def login(page: Page, scenario: Scenario, origin: str, rec: StepRecorder) -> str:
    _open_login(page, origin, rec)
    with rec.step("When the user submits the login form"):
        _submit_login(page, scenario.username, scenario.password)

    if scenario.expected_mode is ExpectedMode.SUCCESS_INVENTORY:
        with rec.step("Then the user is redirected to '/inventory.html'"):
            page.wait_for_url("**/inventory.html")
        with rec.step("And the product inventory is displayed"):
            products = page.locator(SEL_PRODUCT)
            try:
                products.first.wait_for(state="visible")
            except Exception as exc:
                raise CheckFailed(f"Acceso en {page.url} sin productos visibles.") from exc
        return f"Acceso válido en {page.url} ({products.count()} productos visibles)."

    with rec.step("Then an error message is displayed"):
        text = _error_text(page)
    with rec.step("And the user remains on the login page"):
        if "/inventory.html" in page.url:
            raise CheckFailed(f"Redirección inesperada a {page.url} en escenario negativo.")
    with rec.step(f"And the message contains '{scenario.expected_substring}'"):
        return _expect_error(scenario, text)


def protected_route(page: Page, scenario: Scenario, origin: str, rec: StepRecorder) -> str:
    with rec.step("Given the user has no active session"):
        page.context.clear_cookies()
    with rec.step("When the user opens '/inventory.html' directly"):
        page.goto(f"{origin}/inventory.html", wait_until="domcontentloaded")
    with rec.step("Then the user is sent back to the login page"):
        page.locator(SEL_SUBMIT).wait_for(state="visible")
    with rec.step("And an access denied error message is displayed"):
        return _expect_error(scenario, _error_text(page))


def inventory_listing(page: Page, scenario: Scenario, origin: str, rec: StepRecorder) -> str:
    _login(page, scenario, origin, rec)
    with rec.step("When the user views the product catalog"):
        names = [n.strip() for n in page.locator(SEL_PRODUCT_NAME).all_inner_texts()]
        prices = [p.strip() for p in page.locator(SEL_PRODUCT_PRICE).all_inner_texts()]
    with rec.step("Then every product shows a name and a price"):
        if not names or len(names) != len(prices) or not all(names) or not all(prices):
            raise CheckFailed(f"Catálogo incompleto: {len(names)} nombres, {len(prices)} precios.")
    return f"{len(names)} productos con nombre y precio."


def sort_price_asc(page: Page, scenario: Scenario, origin: str, rec: StepRecorder) -> str:
    _login(page, scenario, origin, rec)
    with rec.step("When the user sorts the catalog by 'Price (low to high)'"):
        page.locator(SEL_SORT).select_option("lohi")
    with rec.step("Then the product prices are displayed in ascending order"):
        prices = [
            float(p.strip().lstrip("$")) for p in page.locator(SEL_PRODUCT_PRICE).all_inner_texts()
        ]
        if len(prices) < 2 or prices != sorted(prices):
            raise CheckFailed(f"Orden de precios incorrecto: {prices}")
    return f"Precios en orden ascendente: {prices}."


def add_to_cart(page: Page, scenario: Scenario, origin: str, rec: StepRecorder) -> str:
    _login(page, scenario, origin, rec)
    with rec.step("When the user adds the first product to the cart"):
        _add_first_product(page)
    with rec.step("Then the cart badge shows 1 item"):
        badge = page.locator(SEL_BADGE)
        badge.wait_for(state="visible")
        if badge.inner_text().strip() != "1":
            raise CheckFailed(f"El contador del carrito muestra '{badge.inner_text().strip()}'.")
    with rec.step("And the product button changes to remove"):
        if page.locator(SEL_REMOVE).count() != 1:
            raise CheckFailed("El botón del producto no cambió a 'Remove'.")
    return "El carrito muestra 1 producto y el botón cambió a Remove."


def _start_checkout(page: Page, rec: StepRecorder) -> None:
    with rec.step("When the user adds a product, opens the cart and starts the checkout"):
        _add_first_product(page)
        page.locator(SEL_CART).click()
        page.locator(SEL_CHECKOUT).click()
        page.wait_for_url("**/checkout-step-one.html")


def checkout_complete(page: Page, scenario: Scenario, origin: str, rec: StepRecorder) -> str:
    _login(page, scenario, origin, rec)
    _start_checkout(page, rec)
    with rec.step("And the user submits valid customer information and finishes the order"):
        for name, value in CUSTOMER.items():
            page.locator(f"[data-test='{name}']").fill(value)
        page.locator("[data-test='continue']").click()
        page.locator("[data-test='finish']").click()
    with rec.step("Then the order confirmation message is displayed"):
        header = page.locator("[data-test='complete-header']")
        header.wait_for(state="visible")
        text = header.inner_text().strip()
        if "thank you" not in text.lower():
            raise CheckFailed(f"Confirmación inesperada: '{text}'.")
    return f"Pedido confirmado: '{text}'."


def checkout_missing_info(page: Page, scenario: Scenario, origin: str, rec: StepRecorder) -> str:
    _login(page, scenario, origin, rec)
    _start_checkout(page, rec)
    with rec.step("And the user continues without entering customer information"):
        page.locator("[data-test='continue']").click()
    with rec.step("Then a required first name error message is displayed"):
        text = _error_text(page)
    with rec.step("And the user remains on the checkout information step"):
        if "checkout-step-one" not in page.url:
            raise CheckFailed(f"Navegó a {page.url} sin datos del cliente.")
    return _expect_error(scenario, text)


def logout(page: Page, scenario: Scenario, origin: str, rec: StepRecorder) -> str:
    _login(page, scenario, origin, rec)
    with rec.step("When the user opens the menu and selects logout"):
        page.locator(SEL_MENU).click()
        page.locator(SEL_LOGOUT).click()
    with rec.step("Then the login form is displayed again"):
        page.locator(SEL_SUBMIT).wait_for(state="visible")
        if "/inventory.html" in page.url:
            raise CheckFailed(f"La sesión sigue activa en {page.url}.")
    return f"Sesión cerrada; formulario de login visible en {page.url}."


# Flujos que parten de una sesión iniciada con el usuario válido.
AUTHENTICATED_FLOWS = frozenset(
    {
        "inventory_listing",
        "sort_price_asc",
        "add_to_cart",
        "checkout_complete",
        "checkout_missing_info",
        "logout",
    }
)

FLOWS: dict[str, Flow] = {
    "login": login,
    "protected_route": protected_route,
    "inventory_listing": inventory_listing,
    "sort_price_asc": sort_price_asc,
    "add_to_cart": add_to_cart,
    "checkout_complete": checkout_complete,
    "checkout_missing_info": checkout_missing_info,
    "logout": logout,
}
