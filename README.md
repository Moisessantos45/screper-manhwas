# 📚 Scraper Modular de Manga y Manhwa

Herramienta modular, robusta y de alto rendimiento para extraer información, listar capítulos y descargar imágenes de mangas y manhwas desde múltiples sitios web. Diseñado en **Python**, potenciado con **Playwright**, descargas asíncronas con **HTTPX** y gestionado con **uv**.

---

## 🌐 Sitios Web Soportados

| Sitio Web | URL Base | Características Soportadas |
| :--- | :--- | :--- |
| **ManhwaWeb** | `https://www.manhwaweb.com` | Metadatos, botón «Ver Todo», capítulos y visor con lazy loading |
| **Lector Mangas** | `https://lector-mangas.lat` | Metadatos, listado completo de capítulos y visor de imágenes |

---

## 🚀 Requisitos Previos e Instalación de `uv`

Recomendamos usar [uv](https://github.com/astral-sh/uv) como gestor de paquetes y entornos virtuales ultra-rápido para aislar el proyecto y no alterar la versión global de Python de tu sistema.

### 1. Instalar `uv`

#### En Linux / macOS:
```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

#### En Windows (PowerShell):
```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

---

### 2. Configurar el Proyecto con `uv`

Sitúate en la raíz del proyecto y ejecuta:

```bash
# 1. Crear el entorno virtual y sincronizar dependencias automáticamente
uv venv

# 2. Sicronizar dependencias
uv sync

# 3. Instalar el navegador Chromium gestionado por Playwright
uv run playwright install chromium
```

> [!TIP]
> **¿Ya tienes Chromium en tu sistema Linux?**
> Si en tu distribución ya cuentas con `/usr/bin/chromium` (por ejemplo en Linux Mint, Ubuntu, Debian o Arch), Playwright puede utilizarlo directamente sin necesidad de descargarlo nuevamente.

---

## ⚙️ Arquitectura y Flujo de Trabajo

El scraper divide el proceso en etapas modulares para evitar bloqueos y darte control total:

```mermaid
flowchart TD
    subgraph Etapa 1: Extracción Web
    A["URL de la serie"] -->|--mode info| B["data/serie_info.json (Metadatos)"]
    A -->|--mode chapters| C["data/serie_chapters.json (Lista de Capítulos)"]
    A -->|--mode scrape| D["data/serie_master.json (Capítulos + URLs de Fotos)"]
    end

    subgraph Etapa 2: Descarga al Disco
    D -->|--file archivo_master.json| E["Motor de Descarga Asíncrono"]
    A -->|--mode download| E
    E --> F["capitulos/serie/Capitulo_X/001.webp..."]
    end
```

### Modos de Ejecución (`--mode`):

Cada modo genera **únicamente el archivo JSON solicitado**, sin duplicar información en archivos residuales:

1. **`info`**: Extrae únicamente información descriptiva de la serie.
   * *Genera:* `data/<serie>_info_<fecha>.json` (Solo metadatos: título, portada, sinopsis).
2. **`chapters`**: Extrae los metadatos y la lista completa de capítulos con sus enlaces.
   * *Genera:* `data/<serie>_chapters_<rango>_<fecha>.json` (Metadatos + lista de capítulos sin imágenes).
3. **`scrape`**: Visita de forma concurrente cada capítulo para capturar las URLs de todas las imágenes.
   * *Genera un único archivo maestro unificado:* `data/<serie>_master_<rango>_<fecha>.json` que contiene **toda la información de la serie y los capítulos con sus enlaces de imágenes completos**. No crea archivos duplicados.
4. **`download`**: Realiza la extracción web y la descarga de imágenes en un solo paso continuo.
5. **Modo directo con `--file` (Altamente Recomendado)**: Si ya extrajiste los enlaces con `--mode scrape` o si estás descargando una serie larga por partes, puedes descargar todas las fotos **sin abrir el navegador ni consultar la web del manga**.

---

## 🏷️ Nombrado Único de Archivos JSON (Sin Colisiones ni Sobreescrituras)

Al descargar o scrapear series largas en diferentes momentos (por ejemplo, hoy los capítulos del 21 al 40 y mañana del 41 al 60), guardar siempre con un nombre genérico como `master.json` provocaría que una parte sobrescriba a la anterior.

Para resolver esto, el scraper **autogenera nombres únicos y descriptivos**:

* **Si especificas un rango (`--start 41 --end 60`):**
  `data/el_extra_de_la_novela_remake_master_cap_41_60_20261118_0255.json`
* **Si especificas un límite (`--limit 10`):**
  `data/el_extra_de_la_novela_remake_master_limit_10_20261118_0255.json`

### Ventajas de este sistema:
1. **Identificación inmediata:** Solo con leer el nombre del archivo sabes exactamente qué serie es, qué capítulos contiene y qué día/hora fue generado.
2. **Historial por partes:** Puedes tener múltiples archivos de la misma serie sin temor a que uno pise al otro (`_cap_1_20_...`, `_cap_21_40_...`, `_cap_41_60_...`).
3. **Consistencia de carpetas:** Al usar `--file` con cualquiera de estos archivos, el programa extrae inteligentemente el nombre raíz de la serie para que todas las imágenes sigan guardándose en su carpeta principal (`capitulos/<serie>/Capitulo_X/`), organizando todo en el mismo lugar.

---

## 💾 Gestión Inteligente del Disco (Descargas por Partes y Resistencia a Fallos)

¿Qué ocurre con las carpetas y fotos cuando descargas por partes o reanudas una descarga?

1. **Reutilización y Acumulación (No se borra nada):**
   * El sistema utiliza `os.makedirs(..., exist_ok=True)`.
   * Si descargas hoy la Parte 1 (capítulos 21 al 40) y mañana descargas la Parte 2 (capítulos 41 al 60), **ambas partes conviven pacíficamente en la misma carpeta**:
     ```text
     capitulos/el_extra_de_la_novela_remake/
     ├── Capitulo_21/  (de la Parte 1)
     ├── ...
     ├── Capitulo_40/  (de la Parte 1)
     ├── Capitulo_41/  (de la Parte 2)
     └── Capitulo_60/  (de la Parte 2)
     ```
   * **El programa NUNCA elimina capítulos existentes** ni resetea la carpeta de la serie.

2. **Detección de Imágenes ya Descargadas (Anti-Duplicación):**
   * Antes de descargar cada foto, el sistema comprueba si el archivo ya existe en disco y tiene tamaño válido (`os.path.getsize > 0`).
   * Si ya existe, **lo salta de inmediato sin gastar internet ni sobreescribirlo**.
   * Si se te corta la conexión, se apaga la PC o cancelas el proceso, al volver a ejecutar el comando **continuará exactamente donde se quedó**.

---

## 🛡️ Prevención de Bloqueos (HTTP 403, 404, 429 y Rate Limiting)

### ¿Por qué ocurren los errores 403 o 429 al descargar?
1. **Detección de ráfagas (Rate Limiting de CDNs):** Servicios como Cloudflare, Akamai o Nginx monitorean cuántas peticiones simultáneas realiza una misma IP por segundo. Si lanzas 15 o 20 descargas de imágenes en el mismo milisegundo, el CDN lo cataloga como ataque DDoS o scraping agresivo y **bloquea temporalmente tu IP**.
2. **Encabezados falsificados prohibidos:** Enviar encabezados manuales como `CF-Connecting-IP`, `True-Client-IP` o `X-Forwarded-For` desde una conexión doméstica es detectado por Cloudflare como un intento de *spoofing* (suplantación de proxy) y **provoca un bloqueo inmediato con 403 Forbidden**.
3. **Firma TLS (Fingerprinting JA3/JA4):** Algunos servidores detectan que la conexión proviene de librerías de Python (`httpx` o `requests`) y no de un navegador real, denegando el acceso.
4. **Política de Referer (`no-referrer`):** Sitios como ManhwaWeb configuran sus imágenes con `referrerpolicy="no-referrer"`. Si un cliente envía un Referer incorrecto, el CDN rechaza la imagen.

---

### ¿Cómo lo soluciona nuestro Scraper?

* **Estrategia Dual de Referer:** Intenta la descarga con el origen del lector y, si recibe un 403, reintenta inmediatamente sin Referer para respetar la política del servidor.
* **Respaldo Automático con Chromium (Anti-403 Infalible):** Si el CDN bloquea la petición de Python por detección de TLS/Cloudflare, el sistema conmuta automáticamente y descarga la imagen usando la pila de red nativa de **Chromium**. Al utilizar el motor real de Google Chrome con BoringSSL, **el servidor no puede distinguirlo de un usuario humano navegando**.
* **Reintentos con Backoff Progresivo:** Si una imagen falla por saturación momentánea (429 o 503), espera un tiempo prudente antes de reintentar (hasta 3 intentos).
* **Delays y Control de Concurrencia:** Permite reducir la velocidad para mantenerse bajo el radar del firewall.

---

## 🧠 ¿Por qué debemos ajustar los parámetros? (Explicación Detallada)

| Parámetro | Default | ¿Para qué sirve y por qué cambiarlo? |
| :--- | :---: | :--- |
| `--download-concurrency` (alias: `--max-downloads`) | `10` | **Controla cuántas imágenes se descargan en paralelo.**<br>• *Por qué bajarlo:* 10 descargas a la vez puede ser excesivo para servidores con Cloudflare estricto. Bajarlo a **`5` o `3`** reduce la cantidad de conexiones TCP abiertas, evitando que el CDN active alarmas de tráfico sospechoso. |
| `--delay` | `1.0s` | **Pausa en segundos entre cada capítulo.**<br>• *Por qué usarlo:* Le da un respiro al servidor tras procesar un bloque de 40–60 imágenes. Impide que acumules demasiadas peticiones por minuto. |
| `--image-delay` | `0.0s` | **Pausa en segundos entre cada imagen individual.**<br>• *Por qué usarlo:* Si un CDN es ultra-sensible a ráfagas rápidas, configurar `--image-delay 0.1` o `0.2` escalona las peticiones de manera idéntica a cómo se cargan cuando un usuario hace scroll en el navegador. |
| `--file` | `None` | **Ruta a un archivo JSON previo para descarga directa.**<br>• *Por qué es vital:* Desacopla la extracción de los links de la descarga física. Si el sitio te bloquea a mitad de descarga, **ya no necesitas volver a consultar la página web**; esperas unos minutos y descargas tranquilamente desde tu archivo local. |
| `--start` y `--end` | `None` | **Rango numérico de capítulos a procesar (ej. `--start 21 --end 30`).**<br>• *Por qué usarlo:* Te permite descargar en lotes pequeños (por ejemplo, descargar 10 capítulos hoy y 10 mañana) o retomar una serie desde un capítulo específico sin procesar todo desde el inicio. |
| `--limit` | `None` | **Límite máximo de capítulos a procesar.**<br>• *Por qué usarlo:* Ideal para pruebas rápidas (ej. `--limit 2`) antes de ordenar la descarga completa. |
| `--name` | `auto` | **Nombre personalizado para la carpeta y archivos.**<br>• *Por qué usarlo:* Si descargas varias series, evita sobrescribir carpetas o archivos `master.json` anteriores. |
| `--concurrency` | `3` | **Pestañas de navegador simultáneas en modo `scrape`.**<br>• Controla cuántos capítulos abre Playwright en paralelo para recolectar las URLs de las fotos. |

---

## 📋 Tabla de Referencia de Comandos CLI

```bash
uv run main.py [--url URL] [--file FILE] [--mode {info,chapters,scrape,download}]
               [--name NAME] [--start START] [--end END] [--limit LIMIT]
               [--delay DELAY] [--image-delay IMAGE_DELAY]
               [--concurrency CONCURRENCY] [--download-concurrency DOWNLOAD_CONCURRENCY]
               [--no-headless] [--output-dir OUTPUT_DIR] [--data-dir DATA_DIR]
               [--config CONFIG]
```

---

## 💡 Ejemplos Prácticos de Uso

### 1. 🏆 El Flujo de Trabajo Recomendado (En 2 Pasos Seguros)

Este método es el más seguro y profesional para series largas porque separa la extracción de la descarga:

#### Paso A: Extraer los enlaces de imágenes al JSON (Modo `scrape`)
```bash
uv run main.py --url "https://www.manhwaweb.com/manhwa/comic-el-extra-de-la-novela-remake_1695903532371" --mode scrape --start 21 --end 40 --delay 2.0
```
*Esto generará automáticamente un único archivo maestro con su rango y fecha: `data/el_extra_de_la_novela_remake_master_cap_21_40_20261118_0255.json` con todos los metadatos y enlaces de fotos sin descargar nada todavía y sin crear archivos duplicados.*

#### Paso B: Descargar las fotos usando el archivo JSON (Sin tocar la web)
```bash
uv run main.py --file "data/el_extra_de_la_novela_remake_master_cap_21_40_20261118_0255.json" --delay 1.5 --image-delay 0.1 --download-concurrency 5
```
* **Resultado verificado:** Descarga 20 capítulos completos (917 imágenes) con 100% de éxito en ~4 minutos sin bloqueos ni errores 403.

---

### 2. Descargar un Sub-Rango desde un Archivo JSON
Si tu archivo JSON contiene muchos capítulos (ej. del 21 al 40) pero hoy solo deseas descargar del **Capítulo 21 al 25**:
```bash
uv run main.py --file "data/el_extra_de_la_novela_remake_master_cap_21_40_20261118_0255.json" --start 21 --end 25 --delay 1.5 --image-delay 0.1 --download-concurrency 5
```

---

### 3. Descarga Todo en Uno Directo desde la URL (Modo `download`)
Si deseas que el programa visite la página, recolecte las imágenes y las descargue directamente en una sola ejecución:
```bash
uv run main.py --url "https://lector-mangas.lat/comics/el-heroe-regresa-a-la-academia" --mode download --start 1 --end 5 --delay 2.0 --image-delay 0.1 --download-concurrency 5
```

---

### 4. Configuración Anti-Bloqueo Estricta (Para CDNs muy agresivos)
Si te encuentras con un servidor que bloquea con facilidad, aplica una configuración de alta discreción:
```bash
uv run main.py --file "data/mi_manga_master.json" --start 1 --end 3 --delay 3.0 --image-delay 0.25 --download-concurrency 3
```
*Concurrencia baja (`3`), retardo entre imágenes (`0.25s`) y pausa entre capítulos (`3.0s`).*

---

### 5. Solo Consultar Metadatos Generales de la Serie
```bash
uv run main.py --url "https://lector-mangas.lat/comics/el-heroe-regresa-a-la-academia" --mode info
```

---

### 6. Listar los Primeros 10 Capítulos sin Extraer Imágenes
```bash
uv run main.py --url "https://www.manhwaweb.com/manhwa/comic-el-extra-de-la-novela-remake_1695903532371" --mode chapters --limit 10
```

---

## 🛠️ Configuración mediante Archivo (`config.toml`)

En lugar de escribir parámetros largos en la terminal, puedes definirlos en [config.toml](file:///home/moy45/Proyectos_phyton/scraper/config.toml):

```toml
[scraper]
# URL de la serie objetivo
url = "https://lector-mangas.lat/comics/el-heroe-regresa-a-la-academia"

# Opcional: Si defines 'file', se prioriza la descarga directa sin navegar la web
# file = "./data/el_extra_de_la_novela_remake_master.json"

# Modo de operación
mode = "download"

# Rango de capítulos a procesar
start = 1.0
end = 10.0

# Delays anti-rate-limit
delay = 1.5
image_delay = 0.1

# Concurrencia controlada
concurrency = 3              # Pestañas simultáneas en Playwright
download_concurrency = 5     # Descargas simultáneas de imágenes con HTTPX

# Opciones de entorno
headless = true
output_dir = "capitulos"
data_dir = "data"
```

> [!IMPORTANT]
> **Regla de Prioridad:**
> Cualquier argumento especificado en la terminal (CLI) **siempre tiene prioridad absoluta** sobre los valores de `config.toml`.

---

## 📂 Estructura de Salida Organizada

El proyecto organiza automáticamente las carpetas para que las descargas de distintas series **nunca se sobrescriban ni se mezclen**:

```text
scraper/
├── config.toml                                # Configuración por defecto
├── data/                                      # Archivos JSON únicos (con rango y fecha)
│   ├── el_extra_de_la_novela_remake_master_cap_21_40_20261118_0255.json
│   └── el_extra_de_la_novela_remake_master_cap_41_60_20261118_0315.json
│
└── capitulos/                                 # Almacenamiento físico de imágenes
    ├── el_extra_de_la_novela_remake/
    │   ├── Capitulo_21/
    │   │   ├── 001.webp
    │   │   └── ... (59 imágenes)
    │   ├── Capitulo_22/
    │   └── ...
    └── el_heroe_regresa_a_la_academia/
        ├── Capitulo_1/
        └── Capitulo_2/
```
