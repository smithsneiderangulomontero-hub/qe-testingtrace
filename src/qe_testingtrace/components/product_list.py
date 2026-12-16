"""Lista de productos del catálogo."""

from __future__ import annotations

from playwright.sync_api import Locator

from qe_testingtrace.components.base_component import BaseComponent, is_attached


class ProductList(BaseComponent):
    ITEM = ".inventory_item"
    NAME = ".inventory_item_name"
    PRICE = ".inventory_item_price"
    ADD_BUTTON = "button[data-test^='add-to-cart']"
    REMOVE_BUTTON = "button[data-test^='remove']"

    @property
    def items(self) -> Locator:
        return self.page.locator(self.ITEM)

    def has_items(self) -> bool:
        return is_attached(self.items)

    def has_add_buttons(self) -> bool:
        return is_attached(self.page.locator(self.ADD_BUTTON))

    def wait_for_items(self, timeout_ms: float | None = None) -> None:
        self.items.first.wait_for(state="visible", timeout=timeout_ms)

    def count(self) -> int:
        return self.items.count()

    def names(self) -> list[str]:
        return [n.strip() for n in self.page.locator(self.NAME).all_inner_texts()]

    def prices(self) -> list[str]:
        return [p.strip() for p in self.page.locator(self.PRICE).all_inner_texts()]

    def price_values(self) -> list[float]:
        return [float(p.lstrip("$")) for p in self.prices()]

    def add_first(self) -> None:
        self.page.locator(self.ADD_BUTTON).first.click()

    def remove_button_count(self) -> int:
        return self.page.locator(self.REMOVE_BUTTON).count()
