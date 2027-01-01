import asyncio
import json
import os
import re
import sys
from playwright.async_api import async_playwright

from config import ScraperConfig, parse_args
from scrapers import get_scraper
from utils.downloader import descargar_todos
from utils.helpers import build_json_filename, filter_chapters, sanitize_name, slugify


async def procesar_capitulo_concurrente(
    context,
    scraper,
    capitulo: dict,
    semaphore: asyncio.Semaphore,
    delay: float,
    idx: int,
    total: int,
) -> dict:
    """Extrae las imágenes de un capítulo de forma concurrente con semáforo y delay anti-bloqueo."""
    async with semaphore:
        numero = capitulo.get("numero", f"Capítulo {idx+1}")
        print(f"[{idx+1}/{total}] Extrayendo imágenes de {numero}...")
        page = None
        try:
            page = await context.new_page()
            imagenes = await scraper.extract_chapter_images(page, capitulo)
            capitulo["imagenes"] = imagenes
            print(f"[{idx+1}/{total}] {numero}: {len(imagenes)} imágenes encontradas.")
        except Exception as e:
            print(f"[{idx+1}/{total}] Error en {numero}: {e}")
            capitulo["imagenes"] = []
        finally:
            if page:
                await page.close()

        # Respetar retardo para evitar rate limiter
        if delay > 0:
            await asyncio.sleep(delay)

        return capitulo


async def run_download_from_file(cfg: ScraperConfig):
    """Descarga imágenes directamente desde un archivo JSON previo sin navegar la web ni abrir navegador."""
    file_path = cfg.file
    if not os.path.exists(file_path):
        print(f"Error: El archivo especificado no existe: {file_path}")
        sys.exit(1)

    print("=" * 60)
    print("MODO DESCARGA DIRECTA DESDE ARCHIVO")
    print(f"Archivo fuente: {file_path}")
    print(f"Delay entre capítulos: {cfg.delay}s")
    if cfg.image_delay > 0:
        print(f"Delay entre imágenes: {cfg.image_delay}s")
    print(f"Respaldo Chromium (anti-403): Activado")
    print("=" * 60)

    try:
        with open(file_path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception as e:
        print(f"Error al leer el archivo JSON: {e}")
        sys.exit(1)

    # El JSON puede ser una lista de capítulos o un diccionario con metadatos + capítulos
    info_meta = {}
    if isinstance(data, list):
        todos_capitulos = data
    elif isinstance(data, dict):
        todos_capitulos = data.get("capitulos") or data.get("chapters") or data.get("items") or []
        info_meta = data.get("info", {})
    else:
        print("Error: Formato de archivo JSON no reconocido.")
        sys.exit(1)

    if not todos_capitulos:
        print("Error: No se encontraron capítulos en el archivo.")
        sys.exit(1)

    # Determinar nombre de la serie
    series_name = cfg.name
    if not series_name and info_meta.get("slug"):
        series_name = info_meta["slug"]
    if not series_name:
        base = os.path.basename(file_path).replace(".json", "")
        # Quitar sufijos como _master_cap_41_60_20261118_0255, _chapters, _info, etc.
        base = re.sub(r"(_|-)(master|chapters|info).*$", "", base)
        series_name = slugify(base) or "serie_descargada"

    print(f"Serie objetivo: {series_name}")
    print(f"Capítulos disponibles en archivo: {len(todos_capitulos)}")

    # Aplicar filtros (start, end, limit)
    capitulos = filter_chapters(
        todos_capitulos,
        start=cfg.start,
        end=cfg.end,
        limit=cfg.limit,
    )

    if cfg.start is not None or cfg.end is not None or cfg.limit is not None:
        print(f"Capítulos seleccionados tras filtros: {len(capitulos)}")
        if cfg.start is not None:
            print(f"  - Desde capítulo: {cfg.start}")
        if cfg.end is not None:
            print(f"  - Hasta capítulo: {cfg.end}")
        if cfg.limit is not None:
            print(f"  - Límite máximo: {cfg.limit}")

    if not capitulos:
        print("Advertencia: Ningún capítulo coincide con los filtros aplicados (--start, --end, --limit).")
        nums = [c.get("numero_float") for c in todos_capitulos if c.get("numero_float") is not None]
        if nums:
            print(f"Pista: Los capítulos disponibles en este archivo van del {min(nums):g} al {max(nums):g}.")
        return

    # Verificar que tengan imágenes
    con_imagenes = sum(1 for c in capitulos if c.get("imagenes"))
    if con_imagenes == 0:
        print("Advertencia: Ninguno de los capítulos seleccionados tiene el campo 'imagenes'.")
        print("Asegúrate de haber generado el archivo con el modo 'scrape' (ej: --mode scrape).")
        return

    total_imgs = sum(len(c.get("imagenes", [])) for c in capitulos)
    series_folder = os.path.join(cfg.output_dir, sanitize_name(series_name))

    print("\n" + "=" * 60)
    print(f"INICIANDO DESCARGA AL DISCO ({total_imgs} imágenes en total)")
    print(f"Carpeta de destino: {series_folder}/")
    print(f"Concurrencia de descarga: {cfg.download_concurrency}")
    print("=" * 60)

    await descargar_todos(
        capitulos=capitulos,
        base_dir=series_folder,
        max_concurrent=cfg.download_concurrency,
        delay=cfg.delay,
        image_delay=cfg.image_delay,
    )
    print("\n¡DESCARGA DESDE ARCHIVO COMPLETADA CON ÉXITO!")


async def run_scraper(cfg: ScraperConfig):
    # Si se pasó el parámetro --file, ejecutamos la descarga directa sin navegar
    if cfg.file:
        await run_download_from_file(cfg)
        return

    if not cfg.url:
        print("Error: No se proporcionó ninguna URL ni archivo (--file).")
        print('Uso con URL:   uv run main.py --url "https://..." [opciones]')
        print('Uso con archivo: uv run main.py --file "./data/serie_master.json"')
        print("O configura los parámetros en config.toml")
        sys.exit(1)

    try:
        scraper = get_scraper(cfg.url)
        scraper.headless = cfg.headless
    except ValueError as e:
        print(f"Error: {e}")
        sys.exit(1)

    # Crear carpetas de salida
    os.makedirs(cfg.data_dir, exist_ok=True)
    os.makedirs(cfg.output_dir, exist_ok=True)

    print("=" * 60)
    print("INICIANDO SCRAPER DE MANGA/MANHWA")
    print(f"URL objetivo: {cfg.url}")
    print(f"Modo: {cfg.mode.upper()}")
    print(f"Delay anti-rate-limit: {cfg.delay}s")
    if cfg.image_delay > 0:
        print(f"Delay entre imágenes: {cfg.image_delay}s")
    print(f"Respaldo Chromium (anti-403): Activado")
    if cfg.config_file:
        print(f"Configuración base cargada de: {cfg.config_file}")
    print("=" * 60)

    async with async_playwright() as p:
        # Usar chromium del sistema si está disponible, o el instalado por playwright
        browser = await p.chromium.launch(headless=cfg.headless)
        context = await browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36"
        )
        main_page = await context.new_page()

        # 1. Extraer metadatos de la serie
        print("Obteniendo información de la serie...")
        info = await scraper.extract_info(main_page, cfg.url)
        series_name = cfg.name or info.get("slug") or slugify(info.get("titulo", "serie"))
        info["series_name"] = series_name

        print(f"Título: {info.get('titulo')}")
        print(f"Identificador / Carpeta: {series_name}")

        # Si el modo es SOLO 'info', guardamos únicamente el JSON de info y terminamos
        if cfg.mode == "info":
            info_filename = build_json_filename(
                series_name=series_name,
                mode="info",
                custom_name=cfg.name,
            )
            info_file = os.path.join(cfg.data_dir, info_filename)
            with open(info_file, "w", encoding="utf-8") as f:
                json.dump(info, f, ensure_ascii=False, indent=2)
            print(f"\nMetadatos guardados exclusivamente en: {info_file}")
            await browser.close()
            return

        # 2. Extraer lista de capítulos
        print("\nObteniendo lista de capítulos...")
        todos_capitulos = await scraper.extract_chapters(main_page, cfg.url)
        print(f"Encontrados {len(todos_capitulos)} capítulos en total.")

        # Aplicar filtros (start, end, limit)
        capitulos = filter_chapters(
            todos_capitulos,
            start=cfg.start,
            end=cfg.end,
            limit=cfg.limit,
        )

        if cfg.start is not None or cfg.end is not None or cfg.limit is not None:
            print(f"Capítulos filtrados a procesar: {len(capitulos)}")
            if cfg.start is not None:
                print(f"  - Desde capítulo: {cfg.start}")
            if cfg.end is not None:
                print(f"  - Hasta capítulo: {cfg.end}")
            if cfg.limit is not None:
                print(f"  - Límite máximo: {cfg.limit}")

        if not capitulos:
            print("Advertencia: Ningún capítulo coincide con los filtros especificados.")
            await browser.close()
            return

        # Si el modo es SOLO 'chapters', guardamos únicamente la lista de capítulos con metadatos
        if cfg.mode == "chapters":
            chapters_filename = build_json_filename(
                series_name=series_name,
                mode="chapters",
                start=cfg.start,
                end=cfg.end,
                limit=cfg.limit,
                custom_name=cfg.name,
            )
            chapters_file = os.path.join(cfg.data_dir, chapters_filename)
            output_data = {
                "info": info,
                "capitulos": capitulos,
            }
            with open(chapters_file, "w", encoding="utf-8") as f:
                json.dump(output_data, f, ensure_ascii=False, indent=2)
            print(f"\nLista de capítulos guardada exclusivamente en: {chapters_file}")
            await browser.close()
            return

        # 3. Modo 'scrape' o 'download': Extraer enlaces de imágenes de cada capítulo de forma concurrente
        print(f"\nExtrayendo imágenes con concurrencia ({cfg.concurrency} pestañas)...")
        sem = asyncio.Semaphore(cfg.concurrency)

        tareas = [
            procesar_capitulo_concurrente(
                context=context,
                scraper=scraper,
                capitulo=cap,
                semaphore=sem,
                delay=cfg.delay,
                idx=i,
                total=len(capitulos),
            )
            for i, cap in enumerate(capitulos)
        ]

        capitulos_procesados = await asyncio.gather(*tareas)

        # Generar nombre único con rango y fecha/hora para el archivo master
        master_filename = build_json_filename(
            series_name=series_name,
            mode="scrape",
            start=cfg.start,
            end=cfg.end,
            limit=cfg.limit,
            custom_name=cfg.name,
        )
        master_file = os.path.join(cfg.data_dir, master_filename)

        # Guardar en un único JSON maestro que contiene info + capítulos con imágenes
        master_data = {
            "info": info,
            "capitulos": capitulos_procesados,
        }
        with open(master_file, "w", encoding="utf-8") as f:
            json.dump(master_data, f, ensure_ascii=False, indent=2)
        print(f"\nDatos completos con URLs de imágenes guardados en: {master_file}")

        # 4. Modo 'download': Descargar imágenes al disco (antes de cerrar el navegador para mantener el fallback)
        if cfg.mode == "download":
            total_imgs = sum(len(c.get("imagenes", [])) for c in capitulos_procesados)
            print("\n" + "=" * 60)
            print(f"INICIANDO DESCARGA DE IMÁGENES AL DISCO ({total_imgs} imágenes en total)")
            print(f"Directorio de descarga: {cfg.output_dir}/{series_name}/")
            print(f"Concurrencia de descargas: {cfg.download_concurrency}")
            print("=" * 60)

            series_folder = os.path.join(cfg.output_dir, sanitize_name(series_name))
            await descargar_todos(
                capitulos=capitulos_procesados,
                base_dir=series_folder,
                max_concurrent=cfg.download_concurrency,
                delay=cfg.delay,
                image_delay=cfg.image_delay,
                playwright_context=context,
            )
            print("\n¡PROCESO DE DESCARGA COMPLETADO CON ÉXITO!")

        # Cerrar navegador al finalizar todo
        await browser.close()


def main():
    config = parse_args()
    asyncio.run(run_scraper(config))


if __name__ == "__main__":
    main()
