"""Catálogo de productos (``/inventory.html``)."""

from __future__ import annotations

from playwright.sync_api import Page

from qe_testingtrace.components.base_component import is_attached
from qe_testingtrace.components.header import Header
from qe_testingtrace.components.product_list import ProductList
from qe_testingtrace.pages.base_page import BasePage


class InventoryPage(BasePage):
    PATH = "/inventory.html"
    URL_GLOB = "**/inventory.html"
    SORT = "[data-test='product-sort-container']"

    def __init__(self, page: Page, origin: str) -> None:
        super().__init__(page, origin)
        self.products = ProductList(page)
        self.header = Header(page)

    def has_sort(self) -> bool:
        return is_attached(self.page.locator(self.SORT))

    def sort_by(self, option_value: str) -> None:
        """Ordena el catálogo; p. ej. ``lohi`` = precio de menor a mayor."""
        self.page.locator(self.SORT).select_option(option_value)

    def add_first_product(self) -> None:
        self.products.add_first()
