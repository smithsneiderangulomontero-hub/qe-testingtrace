"""Page Objects de SauceDemo: selectores y acciones por pantalla (sin aserciones de negocio)."""

from qe_testingtrace.pages.base_page import BasePage
from qe_testingtrace.pages.cart_page import CartPage
from qe_testingtrace.pages.checkout_page import CheckoutPage
from qe_testingtrace.pages.inventory_page import InventoryPage
from qe_testingtrace.pages.login_page import LoginPage
from qe_testingtrace.pages.ui import Ui

__all__ = ["BasePage", "CartPage", "CheckoutPage", "InventoryPage", "LoginPage", "Ui"]
