"""Paquete de páginas y componentes de una misma pestaña (lo que reciben los flujos)."""

from __future__ import annotations

from playwright.sync_api import Page

from qe_testingtrace.components.header import Header
from qe_testingtrace.pages.cart_page import CartPage
from qe_testingtrace.pages.checkout_page import CheckoutPage
from qe_testingtrace.pages.inventory_page import InventoryPage
from qe_testingtrace.pages.login_page import LoginPage


class Ui:
    def __init__(self, page: Page, origin: str) -> None:
        self.page = page
        self.origin = origin
        self.login = LoginPage(page, origin)
        self.inventory = InventoryPage(page, origin)
        self.cart = CartPage(page, origin)
        self.checkout = CheckoutPage(page, origin)
        self.header = Header(page)

    def clear_cookies(self) -> None:
        self.page.context.clear_cookies()
