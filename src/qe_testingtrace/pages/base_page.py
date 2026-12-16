"""Base de las páginas: navegación y elementos comunes."""

from __future__ import annotations

from playwright.sync_api import Page


class BasePage:
    #: Ruta de la página respecto al origen (p. ej. ``/inventory.html``).
    PATH = ""
    #: Patrón de URL para esperar a que la página esté cargada.
    URL_GLOB = "**/*"
    ERROR_BOX = "[data-test='error']"

    def __init__(self, page: Page, origin: str) -> None:
        self.page = page
        self.origin = origin

    @property
    def url(self) -> str:
        return self.page.url

    def open(self) -> None:
        self.page.goto(f"{self.origin}{self.PATH}", wait_until="domcontentloaded")

    def wait_for_page(self) -> None:
        self.page.wait_for_url(self.URL_GLOB)

    def error_text(self) -> str:
        """Espera al mensaje de error visible y devuelve su texto."""
        box = self.page.locator(self.ERROR_BOX)
        box.wait_for(state="visible")
        return (box.inner_text() or "").strip()
