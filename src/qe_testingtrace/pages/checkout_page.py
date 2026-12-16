"""Checkout: datos del cliente (paso uno) y confirmación del pedido."""

from __future__ import annotations

from qe_testingtrace.pages.base_page import BasePage


class CheckoutPage(BasePage):
    PATH = "/checkout-step-one.html"
    URL_GLOB = "**/checkout-step-one.html"
    FIRST_NAME = "[data-test='firstName']"
    LAST_NAME = "[data-test='lastName']"
    POSTAL_CODE = "[data-test='postalCode']"
    CONTINUE = "[data-test='continue']"
    FINISH = "[data-test='finish']"
    CONFIRMATION = "[data-test='complete-header']"

    def fill_customer(self, first_name: str, last_name: str, postal_code: str) -> None:
        self.page.locator(self.FIRST_NAME).fill(first_name)
        self.page.locator(self.LAST_NAME).fill(last_name)
        self.page.locator(self.POSTAL_CODE).fill(postal_code)

    def continue_(self) -> None:
        self.page.locator(self.CONTINUE).click()

    def finish(self) -> None:
        self.page.locator(self.FINISH).click()

    def confirmation_text(self) -> str:
        header = self.page.locator(self.CONFIRMATION)
        header.wait_for(state="visible")
        return header.inner_text().strip()
