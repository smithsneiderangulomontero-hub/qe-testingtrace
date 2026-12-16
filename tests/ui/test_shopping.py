"""Catálogo y carrito con sesión iniciada (requiere red)."""

from __future__ import annotations

import pytest

from qe_testingtrace.pages import InventoryPage

pytestmark = pytest.mark.ui


@pytest.mark.risk("alto")
def test_add_to_cart_updates_badge(logged_in: InventoryPage) -> None:
    logged_in.add_first_product()

    assert logged_in.header.cart_badge_text() == "1"
    assert logged_in.products.remove_button_count() == 1


@pytest.mark.risk("medio")
def test_every_product_has_name_and_price(logged_in: InventoryPage) -> None:
    names, prices = logged_in.products.names(), logged_in.products.prices()

    assert names and len(names) == len(prices)
    assert all(names) and all(prices)


@pytest.mark.risk("bajo")
def test_sort_by_price_ascending(logged_in: InventoryPage) -> None:
    logged_in.sort_by("lohi")

    prices = logged_in.products.price_values()
    assert prices == sorted(prices)
