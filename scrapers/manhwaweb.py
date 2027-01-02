import re
from typing import Any
from playwright.async_api import Page
from scrapers.base import BaseScraper
from utils.helpers import parse_chapter_number, slugify


class ManhwaWebScraper(BaseScraper):
    """Scraper para manhwaweb.com"""

    @classmethod
    def can_handle(cls, url: str) -> bool:
        return "manhwaweb.com"in url.lower()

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
            print("Haciendo clic en 'Ver Todo'...")
            await ver_todo.click()
            await page.wait_for_timeout(1500)

        items = await page.locator("div.flex.p-2.gap-2.border-t").all()
        capitulos = []

        for item in items:
            try:
                # 1. Extraer link primero (también sirve de respaldo para el número)
                link_el = item.locator("a[href*='/leer/']").first
                link = await link_el.get_attribute("href")
                full_link = f"https://www.manhwaweb.com{link}" if link and not link.startswith("http") else (link or "")

                # 2. Extraer texto del número (nuevo HTML usa <h3>, antiguo usaba <div>)
                numero_text = ""
                h3_el = item.locator("h3").first
                if await h3_el.count() > 0:
                    numero_text = (await h3_el.inner_text()).strip()
                else:
                    # Fallback para estructura anterior (fuera del enlace <a>)
                    old_el = item.locator("div.flex.justify-between > div").first
                    if await old_el.count() > 0:
                        numero_text = (await old_el.inner_text()).strip()

                # Si aún no tiene número válido, inferir desde el link (..._ID-NUM_01)
                num_float = parse_chapter_number(numero_text)
                if num_float is None and link:
                    m_cap = re.search(r"_\d+-(\d+(?:\.\d+)?)", link)
                    if m_cap:
                        num_float = float(m_cap.group(1))
                        numero_text = f"Capitulo {m_cap.group(1)}"

                if not numero_text:
                    numero_text = f"Capitulo {num_float:g}" if num_float is not None else "Capitulo_Desconocido"

                # 3. Extraer fecha (nuevo HTML: span con fecha, antiguo: .text-verde-fin div)
                fecha = "N/A"
                fecha_el = item.locator(".text-verde-fin div").last
                if await fecha_el.count() > 0:
                    fecha = (await fecha_el.inner_text()).strip()
                else:
                    # Nuevo formato: <span>05/10/2026</span> dentro del enlace
                    spans = await link_el.locator("span").all_inner_texts()
                    for sp in reversed(spans):
                        sp = sp.strip()
                        if re.match(r"\d{2}/\d{2}/\d{4}", sp):
                            fecha = sp
                            break

                # 4. Extraer ID
                id_part = "N/A"
                if link:
                    match = re.search(r"_(\d+)", link)
                    if match:
                        id_part = match.group(1)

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

        real_img_selector = "div.flex-col img.w-full[src^='http']:not([src*='loading.gif'])"

        for intento in range(2):
            await page.goto(url, wait_until="domcontentloaded", timeout=60000)
            try:
                # Esperar a que la API del sitio termine y renderice al menos una imagen real
                await page.wait_for_selector(real_img_selector, timeout=30000)
                break
            except Exception:
                if intento == 0:
                    await page.wait_for_timeout(2000)
                    continue
                return []

        # Scroll para garantizar que se carguen todas las imágenes lazy-load
        await self.scroll_to_bottom(page, step=600, delay_ms=60)
        await page.wait_for_timeout(1000)

        image_elements = await page.locator(real_img_selector).all()
        urls_imagenes = []
        seen = set()
        for img in image_elements:
            src = (await img.get_attribute("src") or "").strip()
            if src and "loading.gif" not in src and src not in seen:
                seen.add(src)
                urls_imagenes.append(src)

        return urls_imagenes
