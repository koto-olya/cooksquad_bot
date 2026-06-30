from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.utils.keyboard import InlineKeyboardBuilder


def rsvp_keyboard(event_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(
            text="✅ Иду",
            callback_data=f"rsvp:{event_id}:yes"
        ),
        InlineKeyboardButton(
            text="❌ Не иду",
            callback_data=f"rsvp:{event_id}:no"
        )
    )
    builder.row(
        InlineKeyboardButton(
            text="Добавить блюдо",
            callback_data=f"stol_btn:{event_id}"
        )
    )
    return builder.as_markup()
