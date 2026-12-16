"""Flujos de navegador de SauceDemo: un flujo por tipo de escenario.

Esta es la capa de *tests*: cada flujo narra sus pasos Gherkin en un ``StepRecorder``
(la traza legible del caso), lanza ``CheckFailed`` cuando una aserción de negocio falla
y devuelve el texto de detalle cuando pasa. Los selectores y las acciones sobre la
pantalla viven en ``pages/`` y ``components/``; aquí no hay selectores.
Los errores de Playwright (timeouts, navegación) se propagan al llamador.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager

from playwright.sync_api import TimeoutError as PlaywrightTimeout

from qe_testingtrace.domain.models import ExpectedMode, Scenario, Status, StepResult
from qe_testingtrace.pages import Ui

CUSTOMER = {"first_name": "QA", "last_name": "Tester", "postal_code": "28001"}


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


Flow = Callable[[Ui, Scenario, StepRecorder], str]


def login_as(ui: Ui, scenario: Scenario, rec: StepRecorder) -> None:
    """Tarea reutilizable: deja al usuario del escenario con la sesión iniciada."""
    if rec.session_restored:
        started = time.perf_counter()
        try:
            ui.inventory.open()
            ui.inventory.products.wait_for_items(timeout_ms=5_000)
        except PlaywrightTimeout:
            pass  # sesión inválida o caducada: se hace el login normal
        else:
            rec.passed(
                f"Given the user is logged in as '{scenario.username}' (saved session)", started
            )
            return
    _open_login(ui, rec)
    with rec.step(f"And the user is logged in as '{scenario.username}'"):
        ui.login.login(scenario.username, scenario.password)


def _open_login(ui: Ui, rec: StepRecorder) -> None:
    with rec.step(f"Given the user is on '{ui.origin}'"):
        ui.login.open()


def _expect_error(scenario: Scenario, text: str) -> str:
    expected = scenario.expected_substring
    if expected and expected.lower() not in text.lower():
        raise CheckFailed(f"Error distinto al esperado: '{text}' (esperado: '{expected}').")
    return f"Validación negativa correcta: '{text}'."


def login(ui: Ui, scenario: Scenario, rec: StepRecorder) -> str:
    _open_login(ui, rec)
    with rec.step("When the user submits the login form"):
        ui.login.submit(scenario.username, scenario.password)

    if scenario.expected_mode is ExpectedMode.SUCCESS_INVENTORY:
        with rec.step("Then the user is redirected to '/inventory.html'"):
            ui.inventory.wait_for_page()
        with rec.step("And the product inventory is displayed"):
            try:
                ui.inventory.products.wait_for_items()
            except Exception as exc:
                raise CheckFailed(f"Acceso en {ui.inventory.url} sin productos visibles.") from exc
        return (
            f"Acceso válido en {ui.inventory.url} "
            f"({ui.inventory.products.count()} productos visibles)."
        )

    with rec.step("Then an error message is displayed"):
        text = ui.login.error_text()
    with rec.step("And the user remains on the login page"):
        if "/inventory.html" in ui.login.url:
            raise CheckFailed(f"Redirección inesperada a {ui.login.url} en escenario negativo.")
    with rec.step(f"And the message contains '{scenario.expected_substring}'"):
        return _expect_error(scenario, text)


def protected_route(ui: Ui, scenario: Scenario, rec: StepRecorder) -> str:
    with rec.step("Given the user has no active session"):
        ui.clear_cookies()
    with rec.step("When the user opens '/inventory.html' directly"):
        ui.inventory.open()
    with rec.step("Then the user is sent back to the login page"):
        ui.login.wait_for_form()
    with rec.step("And an access denied error message is displayed"):
        return _expect_error(scenario, ui.login.error_text())


def inventory_listing(ui: Ui, scenario: Scenario, rec: StepRecorder) -> str:
    login_as(ui, scenario, rec)
    with rec.step("When the user views the product catalog"):
        names = ui.inventory.products.names()
        prices = ui.inventory.products.prices()
    with rec.step("Then every product shows a name and a price"):
        if not names or len(names) != len(prices) or not all(names) or not all(prices):
            raise CheckFailed(f"Catálogo incompleto: {len(names)} nombres, {len(prices)} precios.")
    return f"{len(names)} productos con nombre y precio."


def sort_price_asc(ui: Ui, scenario: Scenario, rec: StepRecorder) -> str:
    login_as(ui, scenario, rec)
    with rec.step("When the user sorts the catalog by 'Price (low to high)'"):
        ui.inventory.sort_by("lohi")
    with rec.step("Then the product prices are displayed in ascending order"):
        prices = ui.inventory.products.price_values()
        if len(prices) < 2 or prices != sorted(prices):
            raise CheckFailed(f"Orden de precios incorrecto: {prices}")
    return f"Precios en orden ascendente: {prices}."


def add_to_cart(ui: Ui, scenario: Scenario, rec: StepRecorder) -> str:
    login_as(ui, scenario, rec)
    with rec.step("When the user adds the first product to the cart"):
        ui.inventory.add_first_product()
    with rec.step("Then the cart badge shows 1 item"):
        count = ui.header.cart_badge_text()
        if count != "1":
            raise CheckFailed(f"El contador del carrito muestra '{count}'.")
    with rec.step("And the product button changes to remove"):
        if ui.inventory.products.remove_button_count() != 1:
            raise CheckFailed("El botón del producto no cambió a 'Remove'.")
    return "El carrito muestra 1 producto y el botón cambió a Remove."


def _start_checkout(ui: Ui, rec: StepRecorder) -> None:
    with rec.step("When the user adds a product, opens the cart and starts the checkout"):
        ui.inventory.add_first_product()
        ui.header.open_cart()
        ui.cart.start_checkout()


def checkout_complete(ui: Ui, scenario: Scenario, rec: StepRecorder) -> str:
    login_as(ui, scenario, rec)
    _start_checkout(ui, rec)
    with rec.step("And the user submits valid customer information and finishes the order"):
        ui.checkout.fill_customer(**CUSTOMER)
        ui.checkout.continue_()
        ui.checkout.finish()
    with rec.step("Then the order confirmation message is displayed"):
        text = ui.checkout.confirmation_text()
        if "thank you" not in text.lower():
            raise CheckFailed(f"Confirmación inesperada: '{text}'.")
    return f"Pedido confirmado: '{text}'."


def checkout_missing_info(ui: Ui, scenario: Scenario, rec: StepRecorder) -> str:
    login_as(ui, scenario, rec)
    _start_checkout(ui, rec)
    with rec.step("And the user continues without entering customer information"):
        ui.checkout.continue_()
    with rec.step("Then a required first name error message is displayed"):
        text = ui.checkout.error_text()
    with rec.step("And the user remains on the checkout information step"):
        if "checkout-step-one" not in ui.checkout.url:
            raise CheckFailed(f"Navegó a {ui.checkout.url} sin datos del cliente.")
    return _expect_error(scenario, text)


def logout(ui: Ui, scenario: Scenario, rec: StepRecorder) -> str:
    login_as(ui, scenario, rec)
    with rec.step("When the user opens the menu and selects logout"):
        ui.header.logout()
    with rec.step("Then the login form is displayed again"):
        ui.login.wait_for_form()
        if "/inventory.html" in ui.login.url:
            raise CheckFailed(f"La sesión sigue activa en {ui.login.url}.")
    return f"Sesión cerrada; formulario de login visible en {ui.login.url}."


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
