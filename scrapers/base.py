from abc import ABC, abstractmethod
from typing import Any
from playwright.async_api import Page


class BaseScraper(ABC):
    """Clase base abstracta para scrapers de sitios de cómics y manhwas."""

    @classmethod
    @abstractmethod
    def can_handle(cls, url: str) -> bool:
        """Determina si este scraper puede procesar la URL dada."""
        pass

    @abstractmethod
    async def extract_info(self, page: Page, url: str) -> dict[str, Any]:
        """Extrae metadatos generales de la serie (título, descripción, etc.)."""
        pass

    @abstractmethod
    async def extract_chapters(self, page: Page, url: str) -> list[dict[str, Any]]:
        """Extrae la lista de capítulos con sus enlaces y metadatos básicos."""
        pass

    @abstractmethod
    async def extract_chapter_images(self, page: Page, chapter: dict[str, Any]) -> list[str]:
        """Extrae las URLs de todas las imágenes pertenecientes a un capítulo."""
        pass

    async def scroll_to_bottom(self, page: Page, step: int = 500, delay_ms: int = 80):
        """Scroll suave para activar el lazy loading de imágenes."""
        await page.evaluate(
            f"""
            async () => {{
                await new Promise((resolve) => {{
                    let totalHeight = 0;
                    let distance = {step};
                    let timer = setInterval(() => {{
                        let scrollHeight = document.body.scrollHeight;
                        window.scrollBy(0, distance);
                        totalHeight += distance;
                        if (totalHeight >= scrollHeight) {{
                            clearInterval(timer);
                            resolve();
                        }}
                    }}, {delay_ms});
                }});
            }}
            """
        )
