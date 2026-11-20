import argparse
import json
import os
import tomllib
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class ScraperConfig:
    url: str = ""
    mode: str = "download"  # "info", "chapters", "scrape", "download"
    file: Optional[str] = None  # Archivo JSON con capítulos/imágenes para descargar sin consultar la web
    name: Optional[str] = None
    start: Optional[float] = None
    end: Optional[float] = None
    limit: Optional[int] = None
    delay: float = 1.0  # Retardo en segundos entre capítulos
    image_delay: float = 0.0  # Retardo en segundos entre descarga de cada imagen individual
    concurrency: int = 3  # Pestañas simultáneas para extraer imágenes de capítulos
    download_concurrency: int = 10  # Descargas simultáneas de imágenes
    headless: bool = True
    output_dir: str = "capitulos"
    data_dir: str = "data"
    config_file: Optional[str] = None

    @classmethod
    def from_file(cls, path: str) -> "ScraperConfig":
        """Carga configuración desde un archivo TOML o JSON."""
        if not os.path.exists(path):
            return cls()

        data = {}
        if path.endswith(".toml"):
            with open(path, "rb") as f:
                data = tomllib.load(f)
        elif path.endswith(".json"):
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)

        # Si el toml tiene una sección [scraper], tomamos de ahí o de la raíz
        scraper_data = data.get("scraper", data)
        valid_keys = {f.name for f in cls.__dataclass_fields__.values()}
        filtered = {k: v for k, v in scraper_data.items() if k in valid_keys and v is not None}
        return cls(**filtered)


def parse_args() -> ScraperConfig:
    """Parsea argumentos de línea de comandos y combina con TOML/JSON (CLI tiene prioridad)."""
    parser = argparse.ArgumentParser(
        description="Scraper modular de Manhwa y Manga con soporte para múltiples sitios."
    )

    parser.add_argument(
        "--url",
        type=str,
        help='URL del manhwa o manga a procesar (entre comillas, ej: "https://...").',
    )
    parser.add_argument(
        "--file",
        type=str,
        help="Ruta a archivo JSON previo (ej: data/serie_master.json) para descargar imágenes directamente sin navegar la web.",
    )
    parser.add_argument(
        "--mode",
        choices=["info", "chapters", "scrape", "download"],
        help="Nivel de ejecución: 'info' (solo metadatos), 'chapters' (info + lista de capítulos), 'scrape' (info + capítulos + links de imágenes), 'download' (todo + descarga de imágenes).",
    )
    parser.add_argument(
        "--name",
        type=str,
        help="Nombre personalizado para la serie (se usará para la carpeta y archivos generados).",
    )
    parser.add_argument(
        "--start",
        type=float,
        help="Número de capítulo inicial para filtrar (ej. --start 1).",
    )
    parser.add_argument(
        "--end",
        type=float,
        help="Número de capítulo final para filtrar (ej. --end 10).",
    )
    parser.add_argument(
        "--limit",
        type=int,
        help="Límite máximo de capítulos a procesar (ej. --limit 5).",
    )
    parser.add_argument(
        "--delay",
        type=float,
        help="Retardo en segundos entre capítulos para evitar bloqueos por rate limiting (ej. --delay 2.0).",
    )
    parser.add_argument(
        "--image-delay",
        type=float,
        dest="image_delay",
        help="Retardo en segundos entre descargas de imágenes individuales (ej. --image-delay 0.2).",
    )
    parser.add_argument(
        "--concurrency",
        type=int,
        help="Número de pestañas simultáneas al extraer imágenes de capítulos (default: 3).",
    )
    parser.add_argument(
        "--download-concurrency",
        "--concurrency-download",
        "--max-downloads",
        "-dc",
        type=int,
        dest="download_concurrency",
        help="Número de descargas simultáneas de imágenes (por defecto en la clase es 10; si se especifica este parámetro, se usará ese valor).",
    )
    parser.add_argument(
        "--no-headless",
        action="store_true",
        help="Abre el navegador en modo visible con interfaz gráfica.",
    )
    parser.add_argument(
        "--output-dir",
        type=str,
        dest="output_dir",
        help="Carpeta base donde se descargarán los capítulos.",
    )
    parser.add_argument(
        "--data-dir",
        type=str,
        dest="data_dir",
        help="Carpeta donde se guardarán los archivos JSON.",
    )
    parser.add_argument(
        "--config",
        type=str,
        help="Ruta a archivo de configuración TOML o JSON alternativo.",
    )

    args = parser.parse_args()

    # 1. Determinar archivo de configuración a buscar
    config_file = args.config
    if not config_file:
        if os.path.exists("config.toml"):
            config_file = "config.toml"
        elif os.path.exists("config.json"):
            config_file = "config.json"

    # 2. Cargar base desde archivo o defaults
    if config_file and os.path.exists(config_file):
        cfg = ScraperConfig.from_file(config_file)
        cfg.config_file = config_file
    else:
        cfg = ScraperConfig()

    # 3. Sobrescribir con valores de CLI (CLI siempre tiene prioridad si se especificó)
    if args.url is not None:
        cfg.url = args.url
    if args.file is not None:
        cfg.file = args.file
    if args.mode is not None:
        cfg.mode = args.mode
    if args.name is not None:
        cfg.name = args.name
    if args.start is not None:
        cfg.start = args.start
    if args.end is not None:
        cfg.end = args.end
    if args.limit is not None:
        cfg.limit = args.limit
    if args.delay is not None:
        cfg.delay = args.delay
    if args.image_delay is not None:
        cfg.image_delay = args.image_delay
    if args.concurrency is not None:
        cfg.concurrency = args.concurrency
    if args.download_concurrency is not None:
        cfg.download_concurrency = args.download_concurrency
    if args.no_headless:
        cfg.headless = False
    if args.output_dir is not None:
        cfg.output_dir = args.output_dir
    if args.data_dir is not None:
        cfg.data_dir = args.data_dir

    return cfg
