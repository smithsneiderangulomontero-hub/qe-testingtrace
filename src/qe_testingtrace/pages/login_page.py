"""Página de login."""

from __future__ import annotations

from qe_testingtrace.pages.base_page import BasePage
from qe_testingtrace.pages.inventory_page import InventoryPage


class LoginPage(BasePage):
    USERNAME = "#user-name"
    PASSWORD = "#password"
    SUBMIT = "#login-button"

    def submit(self, username: str, password: str) -> None:
        """Rellena y envía el formulario (sirve para login válido e inválido)."""
        self.page.locator(self.USERNAME).fill(username)
        self.page.locator(self.PASSWORD).fill(password)
        self.page.locator(self.SUBMIT).click()

    def login(self, username: str, password: str) -> InventoryPage:
        """Login válido: envía el formulario y espera al catálogo."""
        self.submit(username, password)
        inventory = InventoryPage(self.page, self.origin)
        inventory.wait_for_page()
        inventory.products.wait_for_items()
        return inventory

    def wait_for_form(self) -> None:
        self.page.locator(self.SUBMIT).wait_for(state="visible")
