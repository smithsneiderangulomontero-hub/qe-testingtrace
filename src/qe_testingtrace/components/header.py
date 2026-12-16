"""Cabecera de la aplicación: carrito y menú lateral (con logout)."""

from __future__ import annotations

from qe_testingtrace.components.base_component import BaseComponent, is_attached


class Header(BaseComponent):
    CART_LINK = "[data-test='shopping-cart-link']"
    CART_BADGE = ".shopping_cart_badge"
    MENU_BUTTON = "#react-burger-menu-btn"
    LOGOUT_LINK = "#logout_sidebar_link"

    def has_cart_link(self) -> bool:
        return is_attached(self.page.locator(self.CART_LINK))

    def has_menu(self) -> bool:
        return is_attached(self.page.locator(self.MENU_BUTTON))

    def open_cart(self) -> None:
        self.page.locator(self.CART_LINK).click()

    def cart_badge_text(self) -> str:
        """Espera a que el contador sea visible y devuelve su texto."""
        badge = self.page.locator(self.CART_BADGE)
        badge.wait_for(state="visible")
        return badge.inner_text().strip()

    def logout(self) -> None:
        self.page.locator(self.MENU_BUTTON).click()
        self.page.locator(self.LOGOUT_LINK).click()
