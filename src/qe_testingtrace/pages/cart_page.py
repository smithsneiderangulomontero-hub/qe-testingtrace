"""Carrito (``/cart.html``)."""

from __future__ import annotations

from qe_testingtrace.components.base_component import is_attached
from qe_testingtrace.pages.base_page import BasePage
from qe_testingtrace.pages.checkout_page import CheckoutPage


class CartPage(BasePage):
    PATH = "/cart.html"
    URL_GLOB = "**/cart.html"
    CHECKOUT = "[data-test='checkout']"

    def has_checkout(self) -> bool:
        return is_attached(self.page.locator(self.CHECKOUT))

    def start_checkout(self) -> CheckoutPage:
        self.page.locator(self.CHECKOUT).click()
        checkout = CheckoutPage(self.page, self.origin)
        checkout.wait_for_page()
        return checkout
