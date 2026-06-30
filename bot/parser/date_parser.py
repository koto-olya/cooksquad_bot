from datetime import datetime, time

import dateparser


def parse_user_date(text: str) -> tuple[datetime, bool]:
    """
    Парсит дату/время из свободного текста.

    Возвращает кортеж (datetime, has_time):
    - has_time=True — пользователь указал время явно
    - has_time=False — время не указано, в datetime стоит 00:00

    :raises ValueError: если дату не удалось распознать
    """
    settings = {
        "DATE_ORDER": "DMY",
        "PREFER_DATES_FROM": "future",
        "RETURN_AS_TIMEZONE_AWARE": False,
        "STRICT_PARSING": False,
        "RELATIVE_BASE": datetime.now().replace(hour=0, minute=0, second=0, microsecond=0),
    }

    parsed = dateparser.parse(
        text,
        languages=["ru", "en"],
        settings=settings,
    )

    if not parsed:
        raise ValueError(
            "Не удалось распознать дату. Попробуй: 16.07, 5 января или 5 января 18:00"
        )

    has_time = not (parsed.hour == 0 and parsed.minute == 0)

    now = datetime.now()
    if parsed < now.replace(hour=0, minute=0, second=0, microsecond=0):
        parsed = parsed.replace(year=now.year + 1)

    return parsed, has_time


def format_event_datetime(event_date: datetime, has_time: bool) -> str:
    """Форматирует дату/время события для вывода пользователю."""
    if has_time:
        return event_date.strftime("%d.%m.%Y %H:%M")
    return event_date.strftime("%d.%m.%Y")
