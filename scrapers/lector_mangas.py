import re
from typing import Any
from playwright.async_api import Page
from scrapers.base import BaseScraper
from utils.helpers import parse_chapter_number, slugify


class LectorMangasScraper(BaseScraper):
    """Scraper para lector-mangas.lat"""

    @classmethod
    def can_handle(cls, url: str) -> bool:
        return "lector-mangas.lat" in url.lower()

    async def extract_info(self, page: Page, url: str) -> dict[str, Any]:
        await page.goto(url, wait_until="domcontentloaded", timeout=45000)
        await page.wait_for_timeout(1000)

        # Título
        title_el = page.locator("h1").first
        title = (await title_el.inner_text()).strip() if await title_el.count() > 0 else ""
        if not title:
            title = url.rstrip("/").split("/")[-1].replace("-", " ").title()

        # Portada
        cover_el = page.locator("img[alt*='Portada'], img[src*='portadas']").first
        cover_url = await cover_el.get_attribute("src") if await cover_el.count() > 0 else ""

        # Sinopsis / Descripción
        desc_el = page.locator("div.comic-description, p[data-astro-cid-qk4b6pcw], div.v-card__text").first
        descripcion = (await desc_el.inner_text()).strip() if await desc_el.count() > 0 else ""

        slug = slugify(title)

        return {
            "sitio": "lector-mangas.lat",
            "url": url,
            "titulo": title,
            "slug": slug,
            "portada": cover_url,
            "descripcion": descripcion,
        }

    async def extract_chapters(self, page: Page, url: str) -> list[dict[str, Any]]:
        await page.goto(url, wait_until="domcontentloaded", timeout=45000)
        await page.wait_for_selector("div[data-chapter-num], a[href*='/capitulo-'], a[href*='/chapter-']", timeout=15000)

        chapter_divs = await page.locator("div[data-chapter-num]").all()
        capitulos = []

        if chapter_divs:
            for div in chapter_divs:
                try:
                    num_attr = await div.get_attribute("data-chapter-num")
                    link_el = div.locator("a").first
                    href = await link_el.get_attribute("href")
                    if not href:
                        continue

                    full_link = f"https://lector-mangas.lat{href}" if href.startswith("/") else href
                    raw_text = (await link_el.inner_text()).strip()
                    # Limpiar texto de capítulo (ej. "Capítulo 1 hace 3 meses ...")
                    clean_text = re.sub(r"\s+", " ", raw_text)
                    if " hace" in clean_text:
                        first_line = clean_text.split(" hace")[0].strip()
                    else:
                        first_line = clean_text.split("\n")[0].strip() or f"Capítulo {num_attr}"

                    num_float = float(num_attr) if num_attr else parse_chapter_number(first_line)

                    # Buscar fecha o tiempo relativo
                    fecha = "N/A"
                    if " hace " in clean_text:
                        fecha = "hace " + clean_text.split(" hace ")[1].split(" ")[0] + " " + clean_text.split(" hace ")[1].split(" ")[1]

                    capitulos.append(
                        {
                            "numero": first_line,
                            "numero_float": num_float,
                            "link": full_link,
                            "fecha": fecha,
                            "id": str(num_attr or ""),
                        }
                    )
                except Exception:
                    continue
        else:
            # Fallback a enlaces directos si no hay div[data-chapter-num]
            links = await page.locator("a[href*='/capitulo-'], a[href*='/chapter-']").all()
            for link_el in links:
                try:
                    href = await link_el.get_attribute("href")
                    if not href:
                        continue
                    full_link = f"https://lector-mangas.lat{href}" if href.startswith("/") else href
                    text = (await link_el.inner_text()).strip().split("\n")[0]
                    num_float = parse_chapter_number(text)
                    capitulos.append(
                        {
                            "numero": text,
                            "numero_float": num_float,
                            "link": full_link,
                            "fecha": "N/A",
                            "id": str(num_float or ""),
                        }
                    )
                except Exception:
                    continue

        # Ordenar cronológicamente ascendente
        capitulos.sort(key=lambda c: c.get("numero_float") if c.get("numero_float") is not None else 999999)
        return capitulos

    async def extract_chapter_images(self, page: Page, chapter: dict[str, Any]) -> list[str]:
        url = chapter.get("link", "")
        if not url:
            return []

        await page.goto(url, wait_until="domcontentloaded", timeout=45000)
        await page.wait_for_selector("img.reader-page-img", timeout=15000)

        # Scroll para garantizar renderizado
        await self.scroll_to_bottom(page, step=800, delay_ms=50)
        await page.wait_for_timeout(800)

        imgs = await page.locator("img.reader-page-img").all()
        urls_imagenes = []
        for img in imgs:
            src = await img.get_attribute("src")
            if src and src.startswith("http"):
                urls_imagenes.append(src)

        return urls_imagenes
