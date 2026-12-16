"""Componentes de UI reutilizables entre páginas (cabecera, lista de productos)."""

from qe_testingtrace.components.base_component import BaseComponent, is_attached
from qe_testingtrace.components.header import Header
from qe_testingtrace.components.product_list import ProductList

__all__ = ["BaseComponent", "Header", "ProductList", "is_attached"]
