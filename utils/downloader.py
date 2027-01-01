import asyncio
import os
import random
import urllib.parse
import httpx
from utils.helpers import sanitize_name

# Pool de User-Agents de navegadores reales
USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/132.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/132.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:134.0) Gecko/20100101 Firefox/134.0",
]


def obtener_referer_adecuado(url: str, intento: int = 1) -> str | None:
    """
    Determina el Referer adecuado.
    En intento 1 prueba el dominio principal del sitio.
    En intento 2 (si hubo 403) prueba sin Referer (debido a referrerpolicy="no-referrer").
    """
    if intento == 2:
        return None # Probar sin Referer

    url_lower = url.lower()
    if "lector-mangas.lat"in url_lower:
        return "https://lector-mangas.lat/"
    if "lectorxd.com" in url_lower or "cdnlxd.xyz" in url_lower:
        return "https://lectorxd.com/"
    if "swordhound.com" in url_lower or "abyssrift.com" in url_lower:
        return "https://w29.swordhound.com/"
    if "manhwaweb.com"in url_lower or "img1mw.xyz"in url_lower or "img2mw.xyz"in url_lower:
        return "https://www.manhwaweb.com/"

    parsed = urllib.parse.urlparse(url)
    if parsed.netloc:
        return f"https://{parsed.netloc}/"
    return None


def construir_encabezados(url: str, intento: int = 1) -> dict[str, str]:
    """Construye encabezados limpios e idénticos a los de un navegador real."""
    headers = {
        "User-Agent": random.choice(USER_AGENTS),
        "Accept": "image/avif,image/webp,image/apng,image/svg+xml,image/*,*/*;q=0.8",
        "Accept-Language": "es-ES,es;q=0.9,en;q=0.8",
        "Sec-Fetch-Dest": "image",
        "Sec-Fetch-Mode": "no-cors",
        "Sec-Fetch-Site": "cross-site",
    }
    ref = obtener_referer_adecuado(url, intento=intento)
    if ref:
        headers["Referer"] = ref
    return headers


async def descargar_imagen(
    client: httpx.AsyncClient,
    url: str,
    ruta_destino: str,
    semaphore: asyncio.Semaphore,
    playwright_context=None,
    max_retries: int = 3,
) -> bool:
    """
    Descarga una imagen con estrategia anti-bloqueo:
    1. Intenta vía HTTPX con Referer del sitio.
    2. Si da 403, reintenta sin Referer (política no-referrer).
    3. Si sigue dando 403 por bloqueo de TLS/Cloudflare, usa el motor de Chromium como fallback.
    """
    async with semaphore:
        for intento in range(1, max_retries + 1):
            headers = construir_encabezados(url, intento=intento)
            try:
                response = await client.get(url, headers=headers, timeout=25.0)

                if response.status_code == 200:
                    with open(ruta_destino, "wb") as f:
                        f.write(response.content)
                    return True

                if response.status_code in (403, 404, 429, 502, 503):
                    # Si recibimos 403 en HTTPX y tenemos contexto de Playwright disponible,
                    # descargamos a través de la pila de red real de Chromium (bypassa Cloudflare)
                    if response.status_code == 403 and playwright_context is not None:
                        try:
                            ref = obtener_referer_adecuado(url, intento=1)
                            req_headers = {"Referer": ref} if ref else {}
                            pw_res = await playwright_context.request.get(url, headers=req_headers, timeout=30000)
                            if pw_res.status == 200:
                                body = await pw_res.body()
                                with open(ruta_destino, "wb") as f:
                                    f.write(body)
                                return True
                        except Exception:
                            pass

                    if intento < max_retries:
                        espera = intento * 1.5 + random.uniform(0.3, 0.8)
                        await asyncio.sleep(espera)
                        continue
                    else:
                        print(f"[Error {response.status_code}] Falló tras {max_retries} intentos: {url}")
                        return False

            except Exception as e:
                if intento < max_retries:
                    await asyncio.sleep(intento * 1.5)
                    continue
                print(f"[Fallo en imagen]: {url} ({e})")
                return False

        return False


async def descargar_capitulo(
    client: httpx.AsyncClient,
    capitulo: dict,
    base_dir: str,
    semaphore: asyncio.Semaphore,
    playwright_context=None,
    image_delay: float = 0.0,
) -> int:
    """Descarga todas las imágenes de un capítulo en su carpeta correspondiente."""
    numero_raw = capitulo.get("numero", "capitulo_desconocido")
    nombre_folder = sanitize_name(numero_raw)
    ruta_capitulo = os.path.join(base_dir, nombre_folder)
    os.makedirs(ruta_capitulo, exist_ok=True)

    imagenes = capitulo.get("imagenes", [])
    if not imagenes:
        print(f"{numero_raw}: Sin imágenes registradas.")
        return 0

    print(f"Descargando {numero_raw} ({len(imagenes)} imágenes)...")

    descargadas = 0
    tareas = []
    for i, url in enumerate(imagenes):
        ext = ".webp"
        url_lower = url.lower()
        if ".png"in url_lower:
            ext = ".png"
        elif ".jpg"in url_lower or ".jpeg"in url_lower:
            ext = ".jpg"

        nombre_archivo = f"{i+1:03d}{ext}"
        ruta_archivo = os.path.join(ruta_capitulo, nombre_archivo)

        if not os.path.exists(ruta_archivo) or os.path.getsize(ruta_archivo) == 0:
            tareas.append(
                descargar_imagen(
                    client=client,
                    url=url,
                    ruta_destino=ruta_archivo,
                    semaphore=semaphore,
                    playwright_context=playwright_context,
                )
            )
        else:
            descargadas += 1

    if tareas:
        if image_delay > 0:
            for t in tareas:
                res = await t
                if res:
                    descargadas += 1
                await asyncio.sleep(image_delay)
        else:
            resultados = await asyncio.gather(*tareas)
            descargadas += sum(1 for r in resultados if r)

    print(f"{numero_raw}: Finalizado ({descargadas}/{len(imagenes)} descargadas).")
    return descargadas


async def descargar_todos(
    capitulos: list[dict],
    base_dir: str,
    max_concurrent: int = 10,
    delay: float = 0.0,
    image_delay: float = 0.0,
    playwright_context=None,
    use_browser_fallback: bool = True,
):
    """
    Descarga todos los capítulos con control de concurrencia y rate limit.
    Si se detectan 403, utiliza un contexto Chromium como respaldo infalible.
    """
    os.makedirs(base_dir, exist_ok=True)
    semaphore = asyncio.Semaphore(max_concurrent)

    # Si no se pasó un contexto de Playwright pero se permite fallback, preparamos uno liviano
    pw_instance = None
    pw_browser = None
    if playwright_context is None and use_browser_fallback:
        try:
            from playwright.async_api import async_playwright
            pw_instance = await async_playwright().start()
            pw_browser = await pw_instance.chromium.launch(headless=True)
            playwright_context = await pw_browser.new_context(
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/132.0.0.0 Safari/537.36"
            )
        except Exception:
            playwright_context = None

    try:
        async with httpx.AsyncClient(follow_redirects=True) as client:
            for idx, cap in enumerate(capitulos):
                await descargar_capitulo(
                    client=client,
                    capitulo=cap,
                    base_dir=base_dir,
                    semaphore=semaphore,
                    playwright_context=playwright_context,
                    image_delay=image_delay,
                )
                if delay > 0 and idx < len(capitulos) - 1:
                    print(f"Pausa anti-rate-limit entre capítulos ({delay}s)...")
                    await asyncio.sleep(delay)
    finally:
        if pw_browser:
            await pw_browser.close()
        if pw_instance:
            await pw_instance.stop()
