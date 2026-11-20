import json
import asyncio
import os
from playwright.async_api import async_playwright

# Configuración
INPUT_FILE = "capitulos.json"
OUTPUT_DIR = "data_capitulos"


async def scroll_to_bottom(page):
    """Hace scroll para disparar el lazy loading de las imágenes."""
    await page.evaluate(
        """
        async () => {
            await new Promise((resolve) => {
                let totalHeight = 0;
                let distance = 500;
                let timer = setInterval(() => {
                    let scrollHeight = document.body.scrollHeight;
                    window.scrollBy(0, distance);
                    totalHeight += distance;
                    if(totalHeight >= scrollHeight){
                        clearInterval(timer);
                        resolve();
                    }
                }, 100);
            });
        }
    """
    )


async def procesar_capitulo(context, cap_info):
    """Visita un capítulo y extrae sus imágenes."""
    page = await context.new_page()
    url = cap_info["link"]
    numero = cap_info["numero"]

    print(f"Procesando {numero}...")

    try:
        # Navegación
        await page.goto(url, wait_until="domcontentloaded", timeout=60000)

        # Esperar a que el contenedor de imágenes exista
        await page.wait_for_selector("div.flex-col", timeout=10000)

        # Scroll para cargar imágenes lazy
        await scroll_to_bottom(page)
        await page.wait_for_timeout(1000)  # Respiro para renderizado final

        # Extracción de imágenes reales
        # Filtramos las que son de la clase w-full dentro del contenedor de lectura
        image_elements = await page.locator("div.flex-col img.w-full").all()

        urls_imagenes = []
        for img in image_elements:
            src = await img.get_attribute("src")
            if src and "loading.gif" not in src:
                urls_imagenes.append(src)

        print(f"{numero}: {len(urls_imagenes)} imágenes encontradas.")

        # Guardar resultado individual
        cap_info["imagenes"] = urls_imagenes

    except Exception as e:
        print(f"Error en {numero}: {e}")
        cap_info["imagenes"] = []

    await page.close()
    return cap_info


async def main():
    # 1. Cargar el JSON generado anteriormente
    if not os.path.exists(INPUT_FILE):
        print(f"No se encontró el archivo {INPUT_FILE}")
        return

    with open(INPUT_FILE, "r", encoding="utf-8") as f:
        lista_capitulos = json.load(f)

    # 2. Preparar carpeta de salida
    if not os.path.exists(OUTPUT_DIR):
        os.makedirs(OUTPUT_DIR)

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        # Usamos un solo contexto para todas las páginas (más eficiente)
        context = await browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36"
        )

        resultados_finales = []

        # 3. Iterar sobre cada capítulo
        for cap in lista_capitulos:
            res = await procesar_capitulo(context, cap)
            resultados_finales.append(res)

            # Guardar progreso parcial para no perder datos si falla
            with open(f"{OUTPUT_DIR}/master_data.json", "w", encoding="utf-8") as f:
                json.dump(resultados_finales, f, ensure_ascii=False, indent=2)

        await browser.close()
        print(f"\nProceso terminado. Datos guardados en {OUTPUT_DIR}/master_data.json")


if __name__ == "__main__":
    asyncio.run(main())
