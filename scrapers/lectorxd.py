import asyncio
import json
import re
from typing import Any
from urllib.parse import urlparse
from playwright.async_api import Page
from scrapers.base import BaseScraper
from utils.helpers import parse_chapter_number, slugify


def _decode_astro_prop(value: Any) -> Any:
    """Decodifica estructuras serializadas de props de Astro ([0, val] / [1, list])."""
    if isinstance(value, list) and len(value) == 2 and isinstance(value[0], int):
        tag, payload = value
        if tag == 0:
            if isinstance(payload, dict):
                return {k: _decode_astro_prop(v) for k, v in payload.items()}
            return payload
        if tag == 1 and isinstance(payload, list):
            return [_decode_astro_prop(item) for item in payload]
    if isinstance(value, dict):
        return {k: _decode_astro_prop(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_decode_astro_prop(item) for item in value]
    return value


class LectorXDScraper(BaseScraper):
    """Scraper para lectorxd.com (Astro + Svelte SSR)."""

    BASE_URL = "https://lectorxd.com"

    def __init__(self, headless: bool = True):
        self.headless = headless
        self._prompt_lock = asyncio.Lock()

    @classmethod
    def can_handle(cls, url: str) -> bool:
        return "lectorxd.com" in url.lower()

    async def _ensure_loaded(self, page: Page, url: str) -> None:
        """Navega a la URL solo si la pestaña no se encuentra ya en ella."""
        current = (page.url or "").rstrip("/")
        target = url.rstrip("/")
        if current != target:
            await page.goto(url, wait_until="domcontentloaded", timeout=60000)

    async def _is_cloudflare_page(self, page: Page) -> bool:
        title = (await page.title()).strip().lower()
        return "just a moment" in title or "attention required" in title

    async def _check_cloudflare(self, page: Page) -> None:
        """Detecta si Cloudflare detuvo la carga. En modo visible pausa para intervención manual del usuario."""
        if not await self._is_cloudflare_page(page):
            return

        if self.headless:
            raise RuntimeError(
                "Cloudflare detuvo la carga de lectorxd.com. "
                "Ejecuta con --no-headless para completar la verificación manualmente en el navegador."
            )

        async with self._prompt_lock:
            if await self._is_cloudflare_page(page):
                print("\n[!] Cloudflare requiere verificación manual en la ventana del navegador.")
                await asyncio.to_thread(
                    input,
                    "Completa la verificación en el navegador y presiona Enter aquí para continuar... ",
                )
                if await self._is_cloudflare_page(page):
                    raise RuntimeError(
                        "La página sigue mostrando la verificación de Cloudflare tras continuar."
                    )

    async def extract_info(self, page: Page, url: str) -> dict[str, Any]:
        await self._ensure_loaded(page, url)
        await self._check_cloudflare(page)
        await page.wait_for_selector("main section h1", timeout=20000)

        # Título
        title_el = page.locator("main section h1").first
        title = (await title_el.inner_text()).strip() if await title_el.count() > 0 else ""
        if not title:
            og_title = page.locator("meta[property='og:title']").first
            if await og_title.count() > 0:
                raw = (await og_title.get_attribute("content")) or ""
                title = re.sub(r"\s*\([^)]+\)\s*-\s*Lector\s*XD.*$", "", raw, flags=re.I).strip()
        if not title:
            title = url.rstrip("/").split("/")[-1].replace("-", " ").title()

        # Portada
        cover_url = ""
        og_img = page.locator("meta[property='og:image']").first
        if await og_img.count() > 0:
            cover_url = (await og_img.get_attribute("content")) or ""
        if not cover_url:
            cover_el = page.locator("main section img[src*='covers/']").first
            if await cover_el.count() > 0:
                cover_url = (await cover_el.get_attribute("src")) or ""

        # Sinopsis
        desc_el = page.locator("main section .prose p").first
        descripcion = (await desc_el.inner_text()).strip() if await desc_el.count() > 0 else ""

        # Tipo (manhwa, manga, manhua, etc.)
        tipo = ""
        tipo_el = page.locator("main section a[href*='/catalogo?types=']").first
        if await tipo_el.count() > 0:
            tipo = (await tipo_el.inner_text()).strip()
        else:
            parts = [p for p in urlparse(url).path.split("/") if p]
            if parts:
                tipo = parts[0]

        # Géneros (text_content para incluir los que están en #manga-tags-rest con clase hidden)
        generos = []
        tag_els = await page.locator("#manga-tags a[href*='/catalogo?tags=']").all()
        for el in tag_els:
            txt = ((await el.text_content()) or "").strip()
            if txt and txt not in generos:
                generos.append(txt)

        # Títulos alternativos (incluyendo los ocultos en #alternative-titles-rest)
        alt_titles = []
        first_alt = page.locator("#alternative-titles span[title]").first
        if await first_alt.count() > 0:
            t = ((await first_alt.get_attribute("title")) or (await first_alt.text_content()) or "").strip()
            if t:
                alt_titles.append(t)
        rest_alts = await page.locator("#alternative-titles-rest > div").all()
        for el in rest_alts:
            t = ((await el.text_content()) or "").strip()
            if t and t not in alt_titles:
                alt_titles.append(t)

        slug = slugify(title)

        return {
            "sitio": "lectorxd.com",
            "url": url,
            "titulo": title,
            "slug": slug,
            "tipo": tipo,
            "portada": cover_url,
            "descripcion": descripcion,
            "generos": generos,
            "titulos_alternativos": alt_titles,
        }

    def _parse_chapters_from_html(self, html: str, fallback_url: str) -> list[dict[str, Any]]:
        """Extrae mangaType, mangaSlug y chaptersList del script inline de Astro."""
        type_match = re.search(r'const\s+mangaType\s*=\s*"([^"]+)"', html)
        slug_match = re.search(r'const\s+mangaSlug\s*=\s*"([^"]+)"', html)
        list_match = re.search(r"const\s+chaptersList\s*=\s*(\[.*?\]);", html, flags=re.S)

        parts = [p for p in urlparse(fallback_url).path.split("/") if p]
        manga_type = type_match.group(1) if type_match else (parts[0] if len(parts) >= 2 else "manhwa")
        manga_slug = slug_match.group(1) if slug_match else (parts[1] if len(parts) >= 2 else "")

        if not list_match or not manga_slug:
            return []

        raw_chapters = json.loads(list_match.group(1))
        capitulos = []
        seen_links = set()

        for item in raw_chapters:
            chap_str = str(item.get("chapter", "")).strip()
            if not chap_str:
                continue
            group_id = item.get("groupId")
            query = f"?g={group_id}" if group_id is not None else ""
            full_link = f"{self.BASE_URL}/{manga_type}/{manga_slug}/leer/{chap_str}{query}"
            if full_link in seen_links:
                continue
            seen_links.add(full_link)

            capitulos.append(
                {
                    "numero": f"Capítulo {chap_str}",
                    "numero_float": parse_chapter_number(chap_str),
                    "link": full_link,
                    "fecha": "N/A",
                    "id": chap_str,
                    "_key": (chap_str, group_id),
                }
            )

        return capitulos

    async def _extract_chapter_metadata(self, page: Page) -> dict[tuple[str, Any], dict[str, Any]]:
        """Extrae id y fecha (publishAt) desde los props de la isla ChapterList."""
        meta_by_key: dict[tuple[str, Any], dict[str, Any]] = {}
        island = page.locator("astro-island[component-url*='ChapterList']").first
        if await island.count() == 0:
            return meta_by_key

        props_raw = await island.get_attribute("props")
        if not props_raw:
            return meta_by_key

        try:
            props = _decode_astro_prop(json.loads(props_raw))
            for ch in props.get("chapters", []):
                if not isinstance(ch, dict):
                    continue
                chap_str = str(ch.get("chapter", "")).strip()
                group_id = ch.get("groupId")
                publish_at = ch.get("publishAt") or ch.get("createdAt") or ""
                fecha = publish_at[:10] if isinstance(publish_at, str) and len(publish_at) >= 10 else "N/A"
                meta_by_key[(chap_str, group_id)] = {
                    "id": str(ch["id"]) if ch.get("id") is not None else chap_str,
                    "fecha": fecha,
                    "title": ch.get("title") or f"Capítulo {chap_str}",
                }
        except Exception:
            pass

        return meta_by_key

    async def extract_chapters(self, page: Page, url: str) -> list[dict[str, Any]]:
        await self._ensure_loaded(page, url)
        await self._check_cloudflare(page)
        await page.wait_for_selector("#main-content", timeout=20000)

        html = await page.content()
        capitulos = self._parse_chapters_from_html(html, url)
        meta_by_key = await self._extract_chapter_metadata(page)

        if capitulos:
            for cap in capitulos:
                key = cap.pop("_key", None)
                meta = meta_by_key.get(key)
                if meta:
                    cap["id"] = meta["id"]
                    cap["fecha"] = meta["fecha"]
                    if meta.get("title"):
                        cap["numero"] = meta["title"]
        else:
            # Fallback: enlaces directos en el DOM si no se encontró el script inline
            links = await page.locator("a[href*='/leer/']").all()
            seen = set()
            for link_el in links:
                try:
                    href = await link_el.get_attribute("href")
                    if not href or "/leer/" not in href:
                        continue
                    full_link = f"{self.BASE_URL}{href}" if href.startswith("/") else href
                    if full_link in seen:
                        continue
                    seen.add(full_link)
                    chap_part = urlparse(full_link).path.rstrip("/").split("/")[-1]
                    num_float = parse_chapter_number(chap_part)
                    capitulos.append(
                        {
                            "numero": f"Capítulo {chap_part}",
                            "numero_float": num_float,
                            "link": full_link,
                            "fecha": "N/A",
                            "id": chap_part,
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
        await self._check_cloudflare(page)
        await page.wait_for_selector("#reader-content img.page-image", timeout=20000)

        imgs = await page.locator("#reader-content .page-container img.page-image").all()
        if not imgs:
            imgs = await page.locator("#reader-content img.page-image").all()

        urls_imagenes: list[str] = []
        for img in imgs:
            # Priorizar data-original-src / data-src porque src usa placeholder SVG en lazy-load
            src = (
                await img.get_attribute("data-original-src")
                or await img.get_attribute("data-src")
                or await img.get_attribute("src")
                or ""
            ).strip()

            if not src or src.startswith("data:"):
                continue
            if src.startswith("/"):
                src = f"{self.BASE_URL}{src}"
            if src.startswith("http"):
                urls_imagenes.append(src)

        return urls_imagenes
