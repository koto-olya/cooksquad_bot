import calendar
from datetime import date, timedelta

from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.utils.keyboard import InlineKeyboardBuilder


def calendar_keyboard(year: int, month: int, prefix: str) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    # Заголовок с месяцем и годом
    builder.row(
        InlineKeyboardButton(
            text=f"{calendar.month_name[month]} {year}",
            callback_data=f"{prefix}:ignore"
        )
    )

    # Дни недели
    builder.row(*[
        InlineKeyboardButton(text=day, callback_data=f"{prefix}:ignore")
        for day in ["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"]
    ])

    # Дни месяца
    cal = calendar.Calendar()
    weeks = cal.monthdayscalendar(year, month)

    for week in weeks:
        row = []
        for day in week:
            if day == 0:
                row.append(InlineKeyboardButton(text=" ", callback_data=f"{prefix}:ignore"))
            else:
                row.append(InlineKeyboardButton(
                    text=str(day),
                    callback_data=f"{prefix}:date:{year}-{month:02d}-{day:02d}"
                ))
        builder.row(*row)

    # Навигация
    prev_month = date(year, month, 1) - timedelta(days=1)
    next_month = date(year, month, 28) + timedelta(days=4)
    next_month = next_month.replace(day=1)

    builder.row(
        InlineKeyboardButton(
            text="<< Prev",
            callback_data=f"{prefix}:month:{prev_month.year}:{prev_month.month}"
        ),
        InlineKeyboardButton(
            text="Next >>",
            callback_data=f"{prefix}:month:{next_month.year}:{next_month.month}"
        )
    )

    return builder.as_markup()
