"""Base de los componentes: acceso a la página y utilidades de espera."""

from __future__ import annotations

from playwright.sync_api import Locator, Page
from playwright.sync_api import TimeoutError as PlaywrightTimeout

PRESENCE_TIMEOUT_MS = 3_000


def is_attached(locator: Locator, timeout_ms: int = PRESENCE_TIMEOUT_MS) -> bool:
    """True si el elemento existe en el DOM; espera hasta ``timeout_ms`` a que se pinte."""
    try:
        locator.first.wait_for(state="attached", timeout=timeout_ms)
    except PlaywrightTimeout:
        return False
    return True


class BaseComponent:
    """Un fragmento de UI presente en varias páginas. No hace aserciones de negocio."""

    def __init__(self, page: Page) -> None:
        self.page = page
