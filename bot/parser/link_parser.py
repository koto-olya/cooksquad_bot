import re

from bot.enums import DishSourceType
from bot.utils.ai_cleaner import clean_dish_name_with_ai
from bot.utils.parser import fetch_url_title


YOUTUBE_RE = re.compile(r"(?:youtube\.com|youtu\.be)")
URL_RE = re.compile(r"^https?://\S+")


def detect_source_type(text: str) -> DishSourceType:
    if YOUTUBE_RE.search(text):
        return DishSourceType.YOUTUBE
    if URL_RE.match(text):
        return DishSourceType.WEBSITE
    return DishSourceType.TEXT


async def parse_input(text: str) -> tuple[DishSourceType, str | None, str | None]:
    source_type = detect_source_type(text)

    if source_type == DishSourceType.TEXT:
        cleaned = await clean_dish_name_with_ai(text.strip())
        return source_type, None, cleaned

    url = text.strip()
    raw_title = await fetch_url_title(url)

    if raw_title:
        cleaned_title = await clean_dish_name_with_ai(raw_title)
    else:
        cleaned_title = url

    return source_type, url, cleaned_title
