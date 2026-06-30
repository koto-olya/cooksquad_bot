import asyncio
import logging
import re

import aiohttp
import yt_dlp
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

YOUTUBE_RE = re.compile(r"(?:youtube\.com|youtu\.be)")


def _fetch_youtube_title(url: str) -> str | None:
    """Получает название ролика через yt-dlp (обходит 429 YouTube)."""
    try:
        ydl_opts = {
            "quiet": True,
            "no_warnings": True,
            "skip_download": True,
        }
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
            return info.get("title") if info else None
    except Exception as e:
        logger.warning(f"yt-dlp не смог получить title для {url}: {e}")
        return None


async def fetch_website_title(url: str) -> str | None:
    """Получает <title> страницы через aiohttp + BeautifulSoup."""
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(
                url,
                timeout=aiohttp.ClientTimeout(total=15),
                headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"},
                allow_redirects=True,
            ) as response:
                if response.status != 200:
                    logger.warning(f"HTTP {response.status} для {url}")
                    return None

                html = await response.text()
                soup = BeautifulSoup(html, "html.parser")

                # Пробуем разные источники title
                title = None
                if soup.title and soup.title.string:
                    title = soup.title.string.strip()

                if not title:
                    meta_title = soup.find("meta", property="og:title")
                    if meta_title and meta_title.get("content"):
                        title = meta_title["content"].strip()

                return title if title else None

    except Exception as e:
        logger.warning(f"Ошибка при парсинге {url}: {e}")
        return None


async def fetch_url_title(url: str) -> str | None:
    """
    Универсальная функция: вытаскивает заголовок страницы.
    Для YouTube используем yt-dlp, чтобы обойти ограничения aiohttp.
    """
    if YOUTUBE_RE.search(url):
        title = await asyncio.to_thread(_fetch_youtube_title, url)
        if title:
            return title

    return await fetch_website_title(url)
