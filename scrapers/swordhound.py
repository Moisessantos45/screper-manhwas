import re
from typing import Any
from urllib.parse import urlparse
from playwright.async_api import Page
from scrapers.base import BaseScraper
from utils.helpers import parse_chapter_number, slugify


class SwordHoundScraper(BaseScraper):
    """Scraper para swordhound.com (ej. w29.swordhound.com - WordPress/Elementor)."""

    @classmethod
    def can_handle(cls, url: str) -> bool:
        return "swordhound.com" in url.lower()

    async def _ensure_loaded(self, page: Page, url: str) -> None:
        current = (page.url or "").rstrip("/")
        target = url.rstrip("/")
        if current != target:
            await page.goto(url, wait_until="domcontentloaded", timeout=60000)

    async def extract_info(self, page: Page, url: str) -> dict[str, Any]:
        await self._ensure_loaded(page, url)
        await page.wait_for_selector("h1", timeout=20000)

        # Título (limpiando sufijo "Chapter N" si se pasó la URL de un capítulo)
        title_el = page.locator("h1").first
        raw_title = (await title_el.inner_text()).strip() if await title_el.count() > 0 else ""
        title = re.sub(r"\s+chapter\s+\d+(?:\.\d+)?.*$", "", raw_title, flags=re.I).strip()
        if not title:
            title = "Revenge of the Iron-Blooded Sword Hound"

        # Portada (solo del dominio swordhound.com para evitar banners promocionales)
        cover_url = ""
        cover_candidates = await page.locator("img[src*='wp-content/uploads/'], img[data-src*='wp-content/uploads/']").all()
        for img in cover_candidates:
            src = ((await img.get_attribute("data-src")) or (await img.get_attribute("src")) or "").strip()
            lower = src.lower()
            if not src or "swordhound.com" not in lower or "lazy_placeholder" in lower or "click.gif" in lower:
                continue
            if "header" not in lower:
                cover_url = src
                break
            if not cover_url:
                cover_url = src

        # Descripción si existe en el home o meta description
        descripcion = ""
        meta_desc = page.locator("meta[name='description']").first
        if await meta_desc.count() > 0:
            descripcion = ((await meta_desc.get_attribute("content")) or "").strip()

        parsed = urlparse(url)
        sitio = parsed.netloc or "swordhound.com"
        slug = slugify(title)

        return {
            "sitio": sitio,
            "url": url,
            "titulo": title,
            "slug": slug,
            "portada": cover_url,
            "descripcion": descripcion,
        }

    async def extract_chapters(self, page: Page, url: str) -> list[dict[str, Any]]:
        await self._ensure_loaded(page, url)

        capitulos: list[dict[str, Any]] = []
        seen_links: set[str] = set()

        # 1. Estrategia principal: selector <select id="rpdropdown"> presente en páginas de capítulo
        dropdown_options = await page.locator("select#rpdropdown option").all()
        if dropdown_options:
            for opt in dropdown_options:
                try:
                    href = ((await opt.get_attribute("value")) or "").strip()
                    label = ((await opt.text_content()) or "").strip()
                    if not href or not href.startswith("http"):
                        continue

                    norm_link = href.rstrip("/") + "/"
                    if norm_link in seen_links:
                        continue
                    seen_links.add(norm_link)

                    num_float = parse_chapter_number(label)
                    if num_float is None:
                        m = re.search(r"chapter-(\d+(?:\.\d+)?)", href, flags=re.I)
                        if m:
                            num_float = float(m.group(1))

                    numero = label or (f"Chapter {num_float:g}" if num_float is not None else "Chapter")
                    capitulos.append(
                        {
                            "numero": numero,
                            "numero_float": num_float,
                            "link": norm_link,
                            "fecha": "N/A",
                            "id": f"{num_float:g}" if num_float is not None else slugify(numero),
                        }
                    )
                except Exception:
                    continue
        else:
            # 2. Fallback para página principal (home): artículos de Elementor
            await page.wait_for_selector("article.elementor-post h3.elementor-post__title a, a[href*='-chapter-']", timeout=15000)
            links = await page.locator("article.elementor-post h3.elementor-post__title a").all()
            if not links:
                links = await page.locator("a[href*='-chapter-']").all()

            for link_el in links:
                try:
                    href = ((await link_el.get_attribute("href")) or "").strip()
                    if not href or "-chapter-" not in href.lower():
                        continue
                    if href.startswith("/"):
                        parsed = urlparse(url)
                        href = f"{parsed.scheme}://{parsed.netloc}{href}"

                    norm_link = href.rstrip("/") + "/"
                    if norm_link in seen_links:
                        continue
                    seen_links.add(norm_link)

                    raw_text = ((await link_el.text_content()) or "").strip()
                    m = re.search(r"chapter[\s-]+(\d+(?:\.\d+)?)", raw_text, flags=re.I) or re.search(
                        r"chapter-(\d+(?:\.\d+)?)", href, flags=re.I
                    )
                    num_float = float(m.group(1)) if m else parse_chapter_number(raw_text)
                    numero = f"Chapter {num_float:g}" if num_float is not None else (raw_text or "Chapter")

                    capitulos.append(
                        {
                            "numero": numero,
                            "numero_float": num_float,
                            "link": norm_link,
                            "fecha": "N/A",
                            "id": f"{num_float:g}" if num_float is not None else slugify(numero),
                        }
                    )
                except Exception:
                    continue

        capitulos.sort(key=lambda c: c.get("numero_float") if c.get("numero_float") is not None else 999999)
        return capitulos

    async def extract_chapter_images(self, page: Page, chapter: dict[str, Any]) -> list[str]:
        url = chapter.get("link", "")
        if not url:
            return []

        await page.goto(url, wait_until="domcontentloaded", timeout=60000)
        await page.wait_for_selector(".elementor-widget-html img", timeout=20000)

        # Extraer solo imágenes de páginas (descartando banners promocionales envueltos en <a>)
        raw_urls = await page.eval_on_selector_all(
            ".elementor-widget-html img",
            """(imgs) => imgs
                .filter(img => !img.closest('a'))
                .map(img => (img.getAttribute('data-src') || img.getAttribute('src') || '').trim())
            """,
        )

        urls_imagenes: list[str] = []
        seen: set[str] = set()

        for src in raw_urls:
            if not src or not src.startswith("http"):
                continue

            lower = src.lower()
            if (
                "lazy_placeholder" in lower
                or "click.gif" in lower
                or "new.gif" in lower
                or "/wp-content/plugins/" in lower
                or "/wp-content/uploads/" in lower
                or "header.webp" in lower
            ):
                continue

            if src not in seen:
                seen.add(src)
                urls_imagenes.append(src)

        return urls_imagenes
