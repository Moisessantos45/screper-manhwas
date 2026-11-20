import argparse
import asyncio
import json
import os
from utils.downloader import descargar_todos

# --- CONFIGURACIÓN POR DEFECTO ---
DEFAULT_INPUT_FILE = "data_capitulos/master_data.json"
DEFAULT_BASE_DIR = "capitulos"
DEFAULT_CONCURRENCY = 10 # Por defecto 10 descargas simultáneas en la clase/script


def parse_args():
    parser = argparse.ArgumentParser(
        description="Descargador de imágenes de capítulos a partir de un archivo JSON."
    )
    parser.add_argument(
        "--file",
        "-f",
        default=DEFAULT_INPUT_FILE,
        help=f"Ruta al archivo JSON con los capítulos e imágenes (default: {DEFAULT_INPUT_FILE}).",
    )
    parser.add_argument(
        "--concurrency",
        "--max-downloads",
        "-c",
        type=int,
        default=DEFAULT_CONCURRENCY,
        help=f"Número de descargas simultáneas de imágenes (default: {DEFAULT_CONCURRENCY}).",
    )
    parser.add_argument(
        "--delay",
        "-d",
        type=float,
        default=1.0,
        help="Retardo en segundos entre capítulos para evitar rate limiting (default: 1.0).",
    )
    parser.add_argument(
        "--image-delay",
        type=float,
        default=0.0,
        help="Retardo en segundos entre descargas de imágenes individuales (default: 0.0).",
    )
    parser.add_argument(
        "--output-dir",
        "-o",
        default=DEFAULT_BASE_DIR,
        help=f"Carpeta base de destino (default: {DEFAULT_BASE_DIR}).",
    )
    return parser.parse_args()


async def main():
    args = parse_args()
    input_file = args.file

    if not os.path.exists(input_file):
        print(f" No se encontró {input_file}. Asegúrate de que el archivo exista.")
        return

    print("=" * 60)
    print(" DESCARGADOR DE CAPÍTULOS")
    print(f" Archivo: {input_file}")
    print(f" Concurrencia de descargas: {args.concurrency} (default: {DEFAULT_CONCURRENCY})")
    print(f" Delay entre capítulos: {args.delay}s")
    if args.image_delay > 0:
        print(f" Delay entre imágenes: {args.image_delay}s")
    print("=" * 60)

    with open(input_file, "r", encoding="utf-8") as f:
        data = json.load(f)

    if isinstance(data, dict):
        data = data.get("capitulos") or data.get("chapters") or []

    await descargar_todos(
        capitulos=data,
        base_dir=args.output_dir,
        max_concurrent=args.concurrency,
        delay=args.delay,
        image_delay=args.image_delay,
        simulate_ip=True,
    )


if __name__ == "__main__":
    asyncio.run(main())
