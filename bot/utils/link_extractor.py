import re


URL_RE = re.compile(r"https?://\S+")


def extract_url(text: str | None) -> str | None:
    """
    Ищет первый URL http/https в тексте.
    Возвращает найденный URL или None.
    """
    if not text:
        return None
    match = URL_RE.search(text)
    return match.group(0) if match else None
