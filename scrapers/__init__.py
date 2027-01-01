from scrapers.base import BaseScraper
from scrapers.manhwaweb import ManhwaWebScraper
from scrapers.lector_mangas import LectorMangasScraper
from scrapers.lectorxd import LectorXDScraper
from scrapers.swordhound import SwordHoundScraper

SCRAPERS = [
    ManhwaWebScraper,
    LectorMangasScraper,
    LectorXDScraper,
    SwordHoundScraper,
]


def get_scraper(url: str) -> BaseScraper:
    """Retorna la instancia del scraper adecuado para la URL dada."""
    for scraper_cls in SCRAPERS:
        if scraper_cls.can_handle(url):
            return scraper_cls()
    raise ValueError(f"No hay scraper compatible para la URL: {url}")
