"""Page Objects y componentes sobre HTML falso (sin red, solo Chromium local)."""

from __future__ import annotations

import pytest
from playwright.sync_api import sync_playwright

from qe_testingtrace.pages import Ui

pytestmark = pytest.mark.browser

CATALOG = """
<select data-test="product-sort-container">
  <option value="az">A</option><option value="lohi">L</option>
</select>
<a data-test="shopping-cart-link" href="#">cart<span class="shopping_cart_badge">2</span></a>
<button id="react-burger-menu-btn">menu</button>
<div class="inventory_item"><span class="inventory_item_name">Bolt</span>
  <span class="inventory_item_price">$9.99</span>
  <button data-test="add-to-cart-bolt">Add</button></div>
<div class="inventory_item"><span class="inventory_item_name">Bike</span>
  <span class="inventory_item_price">$29.99</span>
  <button data-test="remove-bike">Remove</button></div>
"""


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


@pytest.fixture
def ui(browser):
    page = browser.new_page()
    page.set_default_timeout(1_500)
    page.set_content(CATALOG)
    yield Ui(page, "https://example.test")
    page.close()


def test_product_list_reads_names_prices_and_buttons(ui):
    products = ui.inventory.products
    assert products.count() == 2
    assert products.names() == ["Bolt", "Bike"]
    assert products.prices() == ["$9.99", "$29.99"]
    assert products.price_values() == [9.99, 29.99]
    assert products.remove_button_count() == 1
    assert products.has_items() and products.has_add_buttons()


def test_header_reads_badge_and_detects_controls(ui):
    assert ui.header.cart_badge_text() == "2"
    assert ui.header.has_cart_link() and ui.header.has_menu()


def test_inventory_detects_sort_and_selects_option(ui):
    assert ui.inventory.has_sort()
    ui.inventory.sort_by("lohi")
    assert ui.page.locator(ui.inventory.SORT).input_value() == "lohi"


def test_presence_checks_return_false_instead_of_raising(browser):
    page = browser.new_page()
    page.set_content("<p>vacío</p>")
    ui = Ui(page, "https://example.test")
    from qe_testingtrace.components.base_component import is_attached

    assert is_attached(page.locator(ui.inventory.SORT), timeout_ms=200) is False
    page.close()
