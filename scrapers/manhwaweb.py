import re
from typing import Any
from playwright.async_api import Page
from scrapers.base import BaseScraper
from utils.helpers import parse_chapter_number, slugify


class ManhwaWebScraper(BaseScraper):
    """Scraper para manhwaweb.com"""

    @classmethod
    def can_handle(cls, url: str) -> bool:
        return "manhwaweb.com" in url.lower()

    async def extract_info(self, page: Page, url: str) -> dict[str, Any]:
        await page.goto(url, wait_until="domcontentloaded", timeout=60000)
        await page.wait_for_timeout(1000)

        # Título
        title_el = page.locator("h1").first
        title = (await title_el.inner_text()).strip() if await title_el.count() > 0 else ""
        if not title:
            # Fallback a URL slug
            slug_part = url.rstrip("/").split("/")[-1]
            title = slug_part.split("_")[0].replace("comic-", "").replace("-", " ").title()

        # Portada
        cover_el = page.locator("img[src*='/cover_']").first
        cover_url = await cover_el.get_attribute("src") if await cover_el.count() > 0 else ""

        # Sinopsis / Descripción
        desc_el = page.locator("p.text-gray-300, div.sinopsis, p.text-sm").first
        descripcion = (await desc_el.inner_text()).strip() if await desc_el.count() > 0 else ""

        # Slug identificador
        slug = slugify(title)

        return {
            "sitio": "manhwaweb.com",
            "url": url,
            "titulo": title,
            "slug": slug,
            "portada": cover_url,
            "descripcion": descripcion,
        }

    async def extract_chapters(self, page: Page, url: str) -> list[dict[str, Any]]:
        await page.goto(url, wait_until="domcontentloaded", timeout=60000)
        await page.wait_for_selector("div.border-t", timeout=15000)

        # Manejo de botón "Ver Todo"
        ver_todo = page.locator("button.ver_todo")
        if await ver_todo.is_visible():
            print(" Haciendo clic en 'Ver Todo'...")
            await ver_todo.click()
            await page.wait_for_timeout(1500)

        items = await page.locator("div.flex.p-2.gap-2.border-t").all()
        capitulos = []

        for item in items:
            try:
                # 1. Extraer texto del número
                numero_el = item.locator(
                    "div[class*='text-lg'], div[class*='text-sm']"
                ).first
                numero_text = (await numero_el.inner_text()).strip()

                # 2. Extraer link
                link_el = item.locator("a[href*='/leer/']")
                link = await link_el.get_attribute("href")
                full_link = f"https://www.manhwaweb.com{link}" if link and not link.startswith("http") else (link or "")

                # 3. Extraer fecha
                fecha_el = item.locator(".text-verde-fin div").last
                fecha = (
                    (await fecha_el.inner_text()).strip()
                    if await fecha_el.count() > 0
                    else "N/A"
                )

                # 4. Extraer ID
                id_part = "N/A"
                if link:
                    match = re.search(r"_(\d+)", link)
                    if match:
                        id_part = match.group(1)

                num_float = parse_chapter_number(numero_text)

                capitulos.append(
                    {
                        "numero": numero_text,
                        "numero_float": num_float,
                        "link": full_link,
                        "fecha": fecha,
                        "id": id_part,
                    }
                )
            except Exception:
                continue

        # Ordenar cronológicamente (de menor a mayor número si es posible)
        capitulos.sort(key=lambda c: c.get("numero_float") if c.get("numero_float") is not None else 999999)
        return capitulos

    async def extract_chapter_images(self, page: Page, chapter: dict[str, Any]) -> list[str]:
        url = chapter.get("link", "")
        if not url:
            return []

        await page.goto(url, wait_until="domcontentloaded", timeout=60000)
        await page.wait_for_selector("div.flex-col", timeout=15000)

        # Scroll para lazy load
        await self.scroll_to_bottom(page, step=500, delay_ms=70)
        await page.wait_for_timeout(1000)

        image_elements = await page.locator("div.flex-col img.w-full").all()
        urls_imagenes = []
        for img in image_elements:
            src = await img.get_attribute("src")
            if src and "loading.gif" not in src:
                urls_imagenes.append(src)

        return urls_imagenes
