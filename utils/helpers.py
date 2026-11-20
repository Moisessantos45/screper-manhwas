import re
import unicodedata
from datetime import datetime


def sanitize_name(name: str) -> str:
    """Limpia caracteres inválidos para crear carpetas válidas en Linux y Windows."""
    cleaned = re.sub(r'[\\/*?:"<>|]', "", name).strip()
    cleaned = re.sub(r"\s+", "_", cleaned)
    return cleaned or "sin_nombre"


def slugify(text: str) -> str:
    """Convierte texto en un slug amigable para carpetas y nombres de archivos."""
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("utf-8")
    text = re.sub(r"[^\w\s-]", "", text).strip().lower()
    return re.sub(r"[-\s]+", "_", text)


def parse_chapter_number(num_str: str) -> float | None:
    """Extrae el valor numérico (incluyendo decimales) de una cadena de capítulo."""
    if not num_str:
        return None
    match = re.search(r"(\d+(?:\.\d+)?)", str(num_str))
    if match:
        try:
            return float(match.group(1))
        except ValueError:
            return None
    return None


def filter_chapters(
    chapters: list[dict],
    start: float | None = None,
    end: float | None = None,
    limit: int | None = None,
) -> list[dict]:
    """Filtra capítulos por rango (start, end) y límite de cantidad."""
    result = []
    for cap in chapters:
        num = cap.get("numero_float")
        if num is None:
            num = parse_chapter_number(cap.get("numero", ""))

        if start is not None and num is not None and num < start:
            continue
        if end is not None and num is not None and num > end:
            continue

        result.append(cap)

    if limit is not None and limit > 0:
        result = result[:limit]

    return result


def build_json_filename(
    series_name: str,
    mode: str,
    start: float | None = None,
    end: float | None = None,
    limit: int | None = None,
    custom_name: str | None = None,
) -> str:
    """
    Genera un nombre de archivo JSON único con rango y fecha/hora para evitar colisiones.
    Ejemplos:
    - el_extra_de_la_novela_remake_master_cap_41_60_20261118_0255.json
    - el_extra_de_la_novela_remake_chapters_20261118_0255.json
    - el_extra_de_la_novela_remake_info_20261118_0255.json
    """
    if custom_name:
        name = custom_name.replace(".json", "")
        return f"{name}.json"

    tag_rango = ""
    if start is not None and end is not None:
        tag_rango = f"_cap_{start:g}_{end:g}"
    elif start is not None:
        tag_rango = f"_cap_{start:g}_fin"
    elif end is not None:
        tag_rango = f"_cap_1_{end:g}"
    elif limit is not None:
        tag_rango = f"_limit_{limit}"

    fecha_hora = datetime.now().strftime("%Y%m%d_%H%M")

    if mode == "info":
        return f"{series_name}_info_{fecha_hora}.json"
    elif mode == "chapters":
        return f"{series_name}_chapters{tag_rango}_{fecha_hora}.json"
    else:  # scrape o download
        return f"{series_name}_master{tag_rango}_{fecha_hora}.json"
