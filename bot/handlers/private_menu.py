from datetime import date

from aiogram import Router, types, F
from aiogram.filters import Command, CommandObject
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from bot.keyboards.inline_calendar import calendar_keyboard
from bot.models.base import Dish, PersonalSchedule
from bot.repositories.dish_repo import DishRepository
from bot.repositories.schedule_repo import ScheduleRepository
from bot.repositories.user_repo import UserRepository
from bot.services.dish_service import DishService
from bot.services.schedule_service import ScheduleService
from bot.utils.link_extractor import extract_url

router = Router()
router.message.filter(F.chat.type == "private")
router.callback_query.filter(F.message.chat.type == "private")


WEEKDAYS = ["понедельник", "вторник", "среда", "четверг", "пятница", "суббота", "воскресенье"]
MONTHS = ["января", "февраля", "марта", "апреля", "мая", "июня",
          "июля", "августа", "сентября", "октября", "ноября", "декабря"]


def _format_date_ru(d: date) -> str:
    return f"{WEEKDAYS[d.weekday()].capitalize()}, {d.day} {MONTHS[d.month - 1]}"


def _dish_line(dish: Dish) -> str:
    title = dish.title
    if dish.url:
        return f"• [{title}]({dish.url})"
    return f"• {title}"


@router.message(Command("add"))
async def cmd_add(message: types.Message, command: CommandObject, session: AsyncSession):
    args = (command.args or "").strip()

    replied_text = ""
    if message.reply_to_message:
        replied_text = message.reply_to_message.text or message.reply_to_message.caption or ""

    # Сначала ищем ссылку в аргументах команды или в отвеченном сообщении.
    # Если ссылки нет — используем текст (название блюда).
    url = extract_url(args)
    if not url and replied_text:
        url = extract_url(replied_text)

    raw_input = url or args or replied_text
    if not raw_input:
        await message.answer(
            "Чтобы добавить блюдо, пришли ссылку или название вместе с командой, "
            "или ответь командой на сообщение с блюдом."
        )
        return

    service = DishService(UserRepository(session), DishRepository(session))
    dish = await service.add_personal(message.from_user, raw_input)

    await message.answer(
        f"Добавлено в личную очередь: {dish.title}",
        reply_markup=types.InlineKeyboardMarkup(inline_keyboard=[[
            types.InlineKeyboardButton(
                text="Запланировать",
                callback_data=f"schedule_personal:{dish.id}"
            )
        ]])
    )


@router.message(Command("list"))
async def cmd_list(message: types.Message, session: AsyncSession):
    user_repo = UserRepository(session)
    user = await user_repo.get_or_create(message.from_user)

    schedule_repo = ScheduleRepository(session)
    scheduled = await schedule_repo.list_by_user_with_dishes(user.id)
    unscheduled = await schedule_repo.list_unscheduled_personal_dishes(user.id)

    lines = []

    # Сначала запланированные, от ближайшей даты к самой далёкой
    if scheduled:
        lines.append("Запланировано:")
        for schedule, dish in scheduled:
            date_text = _format_date_ru(schedule.scheduled_date)
            lines.append(f"*{date_text}*\n{_dish_line(dish)}")

    # Затем без даты
    if unscheduled:
        if scheduled:
            lines.append("")
        lines.append("Без даты:")
        for dish in unscheduled:
            lines.append(_dish_line(dish))

    if not scheduled and not unscheduled:
        await message.answer("Твоя личная очередь пуста.")
        return

    await message.answer(
        "Твоя личная очередь:\n\n" + "\n\n".join(lines),
        parse_mode="Markdown",
        disable_web_page_preview=True,
    )


@router.message(Command("plan"))
async def cmd_plan(message: types.Message, session: AsyncSession):
    user_repo = UserRepository(session)
    user = await user_repo.get_or_create(message.from_user)

    schedule_repo = ScheduleRepository(session)
    unscheduled = await schedule_repo.list_unscheduled_personal_dishes(user.id)

    if not unscheduled:
        await message.answer("Нет блюд для планирования. Добавь через /add.")
        return

    buttons = [
        [types.InlineKeyboardButton(
            text=dish.title[:64],
            callback_data=f"plan_select:{dish.id}"
        )]
        for dish in unscheduled
    ]
    await message.answer(
        "Какое блюдо запланировать?",
        reply_markup=types.InlineKeyboardMarkup(inline_keyboard=buttons)
    )


@router.message(Command("delete"))
async def cmd_delete(message: types.Message, session: AsyncSession):
    user_repo = UserRepository(session)
    user = await user_repo.get_or_create(message.from_user)
    schedule_repo = ScheduleRepository(session)

    scheduled = await schedule_repo.list_by_user_with_dishes(user.id)
    unscheduled = await schedule_repo.list_unscheduled_personal_dishes(user.id)

    if not scheduled and not unscheduled:
        await message.answer("Твоя очередь пуста.")
        return

    buttons = []

    # Сначала запланированные, по возрастанию даты
    for schedule, dish in scheduled:
        date_text = _format_date_ru(schedule.scheduled_date)
        buttons.append([types.InlineKeyboardButton(
            text=f"❌ {dish.title[:50]} — {date_text}",
            callback_data=f"delete_confirm:{dish.id}"
        )])

    # Потом без даты
    for dish in unscheduled:
        buttons.append([types.InlineKeyboardButton(
            text=f"❌ {dish.title[:50]} — без даты",
            callback_data=f"delete_confirm:{dish.id}"
        )])

    await message.answer(
        "Какое блюдо удалить?",
        reply_markup=types.InlineKeyboardMarkup(inline_keyboard=buttons)
    )


@router.message(Command("edit"))
async def cmd_edit(message: types.Message, session: AsyncSession):
    user_repo = UserRepository(session)
    user = await user_repo.get_or_create(message.from_user)
    schedule_repo = ScheduleRepository(session)
    scheduled = await schedule_repo.list_by_user_with_dishes(user.id)

    if not scheduled:
        await message.answer("У тебя пока нет запланированных блюд.")
        return

    buttons = [
        [types.InlineKeyboardButton(
            text=f"{dish.title[:50]} — {_format_date_ru(schedule.scheduled_date)}",
            callback_data=f"edit_select:{dish.id}"
        )]
        for schedule, dish in scheduled
    ]
    await message.answer(
        "Какое блюдо перенести?",
        reply_markup=types.InlineKeyboardMarkup(inline_keyboard=buttons)
    )


@router.callback_query(F.data.startswith("schedule_personal:"))
async def schedule_personal_callback(callback: types.CallbackQuery):
    dish_id = int(callback.data.split(":")[1])
    today = date.today()
    await callback.message.edit_text(
        "Выбери дату готовки:",
        reply_markup=calendar_keyboard(today.year, today.month, f"cal_pers:{dish_id}")
    )
    await callback.answer()


@router.callback_query(F.data.startswith("plan_select:"))
async def plan_select_callback(callback: types.CallbackQuery):
    dish_id = int(callback.data.split(":")[1])
    today = date.today()
    await callback.message.edit_text(
        "Выбери дату готовки:",
        reply_markup=calendar_keyboard(today.year, today.month, f"cal_pers:{dish_id}")
    )
    await callback.answer()


@router.callback_query(F.data.startswith("cal_pers:"))
async def calendar_personal_callback(callback: types.CallbackQuery, session: AsyncSession):
    parts = callback.data.split(":")
    action = parts[2]

    if action == "ignore":
        await callback.answer()
        return

    if action == "month":
        year, month = int(parts[3]), int(parts[4])
        dish_id = int(parts[1])
        await callback.message.edit_reply_markup(
            reply_markup=calendar_keyboard(year, month, f"cal_pers:{dish_id}")
        )
        await callback.answer()
        return

    if action == "date":
        dish_id = int(parts[1])
        scheduled_date = date.fromisoformat(parts[3])

        service = ScheduleService(UserRepository(session), ScheduleRepository(session))
        await service.schedule_personal(callback.from_user, dish_id, scheduled_date)

        await callback.message.edit_text(
            f"✅ Блюдо запланировано на {_format_date_ru(scheduled_date)}"
        )
        await callback.answer()


@router.callback_query(F.data.startswith("delete_confirm:"))
async def delete_confirm_callback(callback: types.CallbackQuery, session: AsyncSession):
    dish_id = int(callback.data.split(":")[1])

    dish = await DishRepository(session).get_by_id(dish_id)
    if not dish:
        await callback.message.edit_text("Блюдо не найдено.")
        return

    await session.execute(delete(PersonalSchedule).where(PersonalSchedule.dish_id == dish_id))
    await session.execute(delete(Dish).where(Dish.id == dish_id))
    await session.flush()

    await callback.message.edit_text(f"🗑 Блюдо «{dish.title}» удалено.")
    await callback.answer("Удалено")


@router.callback_query(F.data.startswith("edit_select:"))
async def edit_select_callback(callback: types.CallbackQuery):
    dish_id = int(callback.data.split(":")[1])
    today = date.today()
    markup = calendar_keyboard(today.year, today.month, f"cal_edit:{dish_id}")
    markup.inline_keyboard.append([
        types.InlineKeyboardButton(
            text="🗑 Убрать дату",
            callback_data=f"edit_remove:{dish_id}"
        )
    ])
    await callback.message.edit_text(
        "Выбери новую дату:",
        reply_markup=markup
    )
    await callback.answer()


@router.callback_query(F.data.startswith("cal_edit:"))
async def calendar_edit_callback(callback: types.CallbackQuery, session: AsyncSession):
    parts = callback.data.split(":")
    action = parts[2]

    if action == "ignore":
        await callback.answer()
        return

    if action == "month":
        year, month = int(parts[3]), int(parts[4])
        dish_id = int(parts[1])
        markup = calendar_keyboard(year, month, f"cal_edit:{dish_id}")
        markup.inline_keyboard.append([
            types.InlineKeyboardButton(
                text="🗑 Убрать дату",
                callback_data=f"edit_remove:{dish_id}"
            )
        ])
        await callback.message.edit_reply_markup(reply_markup=markup)
        return

    if action == "date":
        dish_id = int(parts[1])
        scheduled_date = date.fromisoformat(parts[3])

        service = ScheduleService(UserRepository(session), ScheduleRepository(session))
        await service.schedule_personal(callback.from_user, dish_id, scheduled_date)

        await callback.message.edit_text(
            f"✅ Дата обновлена: {_format_date_ru(scheduled_date)}"
        )
        await callback.answer()


@router.callback_query(F.data.startswith("edit_remove:"))
async def edit_remove_callback(callback: types.CallbackQuery, session: AsyncSession):
    dish_id = int(callback.data.split(":")[1])

    user_repo = UserRepository(session)
    user = await user_repo.get_or_create(callback.from_user)
    schedule_repo = ScheduleRepository(session)
    removed = await schedule_repo.delete_by_user_and_dish(user.id, dish_id)

    if removed:
        await callback.message.edit_text("🗑 Дата убрана. Блюдо вернулось в очередь без даты.")
    else:
        await callback.message.edit_text("Блюдо не найдено в запланированных.")
    await callback.answer()
