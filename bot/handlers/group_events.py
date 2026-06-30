from datetime import datetime, date, timedelta

from aiogram import Router, types, F, Bot
from aiogram.filters import Command, CommandObject, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from bot.config import settings
from bot.keyboards.events import rsvp_keyboard
from bot.keyboards.inline_calendar import calendar_keyboard
from bot.parser.date_parser import format_event_datetime
from bot.repositories.dish_repo import DishRepository
from bot.repositories.event_repo import EventRepository
from bot.repositories.group_repo import GroupRepository
from bot.repositories.media_repo import MediaRepository
from bot.repositories.user_repo import UserRepository
from bot.scheduler.jobs import schedule_event_reminders, remove_event_reminders
from bot.services.dish_service import DishService
from bot.services.event_service import EventService
from bot.models.base import Dish, EventDish, PersonalSchedule
from bot.utils.link_extractor import extract_url

router = Router()
router.message.filter(F.chat.type.in_({"group", "supergroup"}))
router.callback_query.filter(F.message.chat.type.in_({"group", "supergroup"}))


class SborDishState(StatesGroup):
    waiting_dish = State()


WEEKDAYS = ["понедельник", "вторник", "среда", "четверг", "пятница", "суббота", "воскресенье"]
MONTHS = ["января", "февраля", "марта", "апреля", "мая", "июня",
          "июля", "августа", "сентября", "октября", "ноября", "декабря"]


def _format_date_ru(d: date) -> str:
    return f"{WEEKDAYS[d.weekday()].capitalize()}, {d.day} {MONTHS[d.month - 1]}"


def _build_participant_mentions(participants: list) -> str:
    if not participants:
        return ""

    mentions = []
    for participant in participants:
        user = participant.user
        name = user.first_name or user.username or "Участник"
        mentions.append(f'<a href="tg://user?id={user.telegram_id}">{name}</a>')

    return " ".join(mentions)


def build_event_card_text(event) -> str:
    menu_lines = []
    for event_dish in event.event_dishes:
        by = event_dish.assigned_by.first_name or event_dish.assigned_by.username or "кто-то"
        menu_lines.append(f"• {event_dish.dish.title} (добавил {by})")

    menu_text = "\n".join(menu_lines) if menu_lines else "Блюда пока не выбраны."

    organizer = event.organizer.first_name or event.organizer.username or "Неизвестно"
    date_text = format_event_datetime(event.event_date, event.has_time)

    participant_names = [
        p.user.first_name or p.user.username or "Участник"
        for p in event.participants
    ]
    participants_count = len(participant_names)
    participants_text = ", ".join(participant_names) if participant_names else "пока никто"

    return (
        f"🎉 <b>{event.title}</b>\n"
        f"Дата: {date_text}\n"
        f"👤 Организатор: {organizer}\n\n"
        f"Меню:\n{menu_text}\n\n"
        f"👥 Идут ({participants_count}): {participants_text}"
    )


def _can_manage_event(event, telegram_user_id: int) -> bool:
    is_organizer = event.organizer.telegram_id == telegram_user_id
    is_bot_admin = telegram_user_id in settings.ADMIN_IDS
    return is_organizer or is_bot_admin


def _message_link(chat_id: int, message_id: int) -> str:
    """Формирует ссылку на сообщение в Telegram."""
    chat_str = str(chat_id)
    if chat_str.startswith("-100"):
        chat_id_positive = chat_str[4:]
    elif chat_id < 0:
        chat_id_positive = chat_str[1:]
    else:
        chat_id_positive = chat_str
    return f"https://t.me/c/{chat_id_positive}/{message_id}"


async def _get_or_create_event_for_date(
    session: AsyncSession,
    group_id: int,
    organizer_user: types.User,
    event_date: date,
    chat=None,
) -> CommunityEvent:
    """Ищет тусовку на дату или создаёт новую."""
    event_repo = EventRepository(session)
    event = await event_repo.get_by_group_and_date(group_id, event_date)
    if event:
        return event

    event_service = EventService(
        UserRepository(session),
        GroupRepository(session),
        event_repo,
    )
    return await event_service.create(
        organizer_user,
        chat,
        f"Кулинарная тусовка {event_date.strftime('%d.%m')}",
        datetime.combine(event_date, datetime.min.time()),
        False,
    )


@router.message(Command("push"))
async def cmd_push(message: types.Message, command: CommandObject, session: AsyncSession):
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
    dish = await service.add_community(message.from_user, message.chat, raw_input)

    await message.answer(
        f"🍳 {message.from_user.first_name} добавил в общую очередь: {dish.title}",
        reply_markup=types.InlineKeyboardMarkup(inline_keyboard=[[
            types.InlineKeyboardButton(
                text="Запланировать на тусовку",
                callback_data=f"schedule_comm:{dish.id}"
            )
        ]])
    )


@router.message(Command("push_ls"))
async def cmd_push_ls(message: types.Message, session: AsyncSession):
    group = await GroupRepository(session).get_or_create(message.chat)
    dishes = await DishRepository(session).list_community_unattached(group.id)

    if not dishes:
        await message.answer("Все блюда уже привязаны к тусовкам. Добавь новое: /push")
        return

    buttons = [
        [types.InlineKeyboardButton(
            text=dish.title[:64],
            callback_data=f"push_ls_select:{dish.id}"
        )]
        for dish in dishes
    ]

    await message.answer(
        "Блюда без тусовки. Выбери, чтобы запланировать:",
        reply_markup=types.InlineKeyboardMarkup(inline_keyboard=buttons),
    )


@router.callback_query(F.data.startswith("push_ls_select:"))
async def push_ls_select_callback(callback: types.CallbackQuery):
    dish_id = int(callback.data.split(":")[1])
    today = date.today()
    await callback.message.edit_text(
        "Выбери дату тусовки:",
        reply_markup=calendar_keyboard(today.year, today.month, f"cal_push_ls:{dish_id}")
    )
    await callback.answer()


@router.callback_query(F.data.startswith("cal_push_ls:"))
async def calendar_push_ls_callback(callback: types.CallbackQuery, session: AsyncSession, bot: Bot):
    parts = callback.data.split(":")
    action = parts[2]

    if action == "ignore":
        await callback.answer()
        return

    if action == "month":
        year, month = int(parts[3]), int(parts[4])
        dish_id = int(parts[1])
        await callback.message.edit_reply_markup(
            reply_markup=calendar_keyboard(year, month, f"cal_push_ls:{dish_id}")
        )
        await callback.answer()
        return

    if action == "date":
        dish_id = int(parts[1])
        selected_date = date.fromisoformat(parts[3])

        group = await GroupRepository(session).get_or_create(callback.message.chat)
        dish = await DishRepository(session).get_by_id(dish_id)

        event = await _get_or_create_event_for_date(
            session, group.id, callback.from_user, selected_date, callback.message.chat
        )

        event_service = EventService(
            UserRepository(session),
            GroupRepository(session),
            EventRepository(session),
        )
        await event_service.attach_dish(event.id, dish.id, callback.from_user)

        existing_jobs = [
            bot.scheduler.get_job(f"event_{event.id}_3d"),
            bot.scheduler.get_job(f"event_{event.id}_1d"),
        ]
        if not any(existing_jobs):
            schedule_event_reminders(bot.scheduler, event, bot, session)

        await callback.message.edit_text(
            f"✅ {dish.title} запланировано на {_format_date_ru(selected_date)}!"
        )
        await callback.answer()


@router.message(Command("kill_push"))
async def cmd_kill_push(message: types.Message, session: AsyncSession):
    group = await GroupRepository(session).get_or_create(message.chat)
    dishes = await DishRepository(session).list_community_unattached(group.id)

    if not dishes:
        await message.answer("Нет непривязанных блюд для удаления.")
        return

    buttons = [
        [types.InlineKeyboardButton(
            text=f"❌ {dish.title[:60]}",
            callback_data=f"kill_push_select:{dish.id}"
        )]
        for dish in dishes
    ]

    await message.answer(
        "🗑 Выбери блюдо для удаления:",
        reply_markup=types.InlineKeyboardMarkup(inline_keyboard=buttons),
    )


@router.callback_query(F.data.startswith("kill_push_select:"))
async def kill_push_select_callback(callback: types.CallbackQuery, session: AsyncSession):
    dish_id = int(callback.data.split(":")[1])

    dish = await DishRepository(session).get_by_id(dish_id)
    if not dish:
        await callback.message.edit_text("Блюдо не найдено.")
        await callback.answer()
        return

    title = dish.title
    await session.execute(delete(EventDish).where(EventDish.dish_id == dish_id))
    await session.execute(delete(PersonalSchedule).where(PersonalSchedule.dish_id == dish_id))
    await session.execute(delete(Dish).where(Dish.id == dish_id))
    await session.flush()

    await callback.message.edit_text(f"🗑 Блюдо «{title}» удалено.")
    await callback.answer("Удалено")


@router.callback_query(F.data.startswith("schedule_comm:"))
async def schedule_comm_callback(callback: types.CallbackQuery):
    dish_id = int(callback.data.split(":")[1])
    today = date.today()
    await callback.message.edit_text(
        "Выбери дату тусовки:",
        reply_markup=calendar_keyboard(today.year, today.month, f"cal_comm:{dish_id}")
    )
    await callback.answer()


@router.callback_query(F.data.startswith("cal_comm:"))
async def calendar_comm_callback(callback: types.CallbackQuery, session: AsyncSession, bot: Bot):
    parts = callback.data.split(":")
    action = parts[2]

    if action == "ignore":
        await callback.answer()
        return

    if action == "month":
        year, month = int(parts[3]), int(parts[4])
        dish_id = int(parts[1])
        await callback.message.edit_reply_markup(
            reply_markup=calendar_keyboard(year, month, f"cal_comm:{dish_id}")
        )
        await callback.answer()
        return

    if action == "date":
        dish_id = int(parts[1])
        selected_date = date.fromisoformat(parts[3])

        group = await GroupRepository(session).get_or_create(callback.message.chat)
        dish = await DishRepository(session).get_by_id(dish_id)

        event = await _get_or_create_event_for_date(
            session, group.id, callback.from_user, selected_date, callback.message.chat
        )

        event_service = EventService(
            UserRepository(session),
            GroupRepository(session),
            EventRepository(session),
        )
        await event_service.attach_dish(event.id, dish.id, callback.from_user)

        # Ставим напоминания только если их ещё нет
        existing_jobs = [
            bot.scheduler.get_job(f"event_{event.id}_3d"),
            bot.scheduler.get_job(f"event_{event.id}_1d"),
        ]
        if not any(existing_jobs):
            schedule_event_reminders(bot.scheduler, event, bot, session)

        await callback.message.edit_text(
            f"✅ {dish.title} запланировано на {_format_date_ru(selected_date)}!"
        )
        await callback.answer()


@router.message(Command("sbor"))
async def cmd_sbor(message: types.Message, session: AsyncSession):
    today = date.today()
    await message.answer(
        "Выбери дату тусовки:",
        reply_markup=calendar_keyboard(today.year, today.month, "cal_sbor:0")
    )


@router.callback_query(F.data.startswith("cal_sbor:"))
async def calendar_sbor_callback(callback: types.CallbackQuery, session: AsyncSession):
    parts = callback.data.split(":")
    action = parts[2]

    if action == "ignore":
        await callback.answer()
        return

    if action == "month":
        year, month = int(parts[3]), int(parts[4])
        await callback.message.edit_reply_markup(
            reply_markup=calendar_keyboard(year, month, "cal_sbor:0")
        )
        await callback.answer()
        return

    if action == "date":
        selected_date = date.fromisoformat(parts[3])

        group = await GroupRepository(session).get_or_create(callback.message.chat)
        dishes = await DishRepository(session).list_community(group.id)

        if not dishes:
            await callback.message.edit_text(
                f"На {_format_date_ru(selected_date)} пока нет блюд в очереди.\n"
                f"Отправь ссылку или название блюда ответом на это сообщение, и я добавлю её в тусовку."
            )
            await callback.answer()
            return

        buttons = [
            [types.InlineKeyboardButton(
                text=dish.title[:64],
                callback_data=f"sbor_attach:{selected_date.isoformat()}:{dish.id}"
            )]
            for dish in dishes
        ]
        buttons.append([types.InlineKeyboardButton(
            text="➕ Добавить другое блюдо",
            callback_data=f"sbor_add_new:{selected_date.isoformat()}"
        )])

        await callback.message.edit_text(
            f"Тусовка на {_format_date_ru(selected_date)}.\n"
            f"Выбери блюдо из очереди:",
            reply_markup=types.InlineKeyboardMarkup(inline_keyboard=buttons)
        )
        await callback.answer()


@router.callback_query(F.data.startswith("sbor_attach:"))
async def sbor_attach_callback(callback: types.CallbackQuery, session: AsyncSession, bot: Bot):
    parts = callback.data.split(":")
    selected_date = date.fromisoformat(parts[1])
    dish_id = int(parts[2])

    group = await GroupRepository(session).get_or_create(callback.message.chat)
    dish = await DishRepository(session).get_by_id(dish_id)

    event = await _get_or_create_event_for_date(
        session, group.id, callback.from_user, selected_date, callback.message.chat
    )

    event_service = EventService(
        UserRepository(session),
        GroupRepository(session),
        EventRepository(session),
    )
    await event_service.attach_dish(event.id, dish.id, callback.from_user)

    existing_jobs = [
        bot.scheduler.get_job(f"event_{event.id}_3d"),
        bot.scheduler.get_job(f"event_{event.id}_1d"),
    ]
    if not any(existing_jobs):
        schedule_event_reminders(bot.scheduler, event, bot, session)

    await callback.message.edit_text(
        f"✅ {dish.title} запланировано на {_format_date_ru(selected_date)}!"
    )
    await callback.answer()


@router.callback_query(F.data.startswith("sbor_add_new:"))
async def sbor_add_new_callback(callback: types.CallbackQuery, state: FSMContext):
    selected_date = date.fromisoformat(callback.data.split(":")[1])
    await state.set_state(SborDishState.waiting_dish)
    await state.update_data(event_date=selected_date.isoformat())
    await callback.message.edit_text(
        f"Отправь ссылку или название блюда ответом на это сообщение, "
        f"и я добавлю его в тусовку на {_format_date_ru(selected_date)}."
    )
    await callback.answer()


@router.message(StateFilter(SborDishState.waiting_dish))
async def sbor_dish_input(
    message: types.Message,
    session: AsyncSession,
    state: FSMContext,
    bot: Bot,
):
    data = await state.get_data()
    selected_date_str = data.get("event_date")
    if not selected_date_str:
        await state.clear()
        return

    # Обрабатываем только ответы на сообщение бота с приглашением
    if (
        not message.reply_to_message
        or message.reply_to_message.from_user.id != bot.id
    ):
        return

    selected_date = date.fromisoformat(selected_date_str)
    await state.clear()

    raw_input = (message.text or message.caption or "").strip()
    if not raw_input:
        await message.answer("Отправь ссылку или название блюда.")
        await state.set_state(SborDishState.waiting_dish)
        await state.update_data(event_date=selected_date.isoformat())
        return

    dish = await DishService(
        UserRepository(session), DishRepository(session)
    ).add_community(message.from_user, message.chat, raw_input)

    group = await GroupRepository(session).get_or_create(message.chat)
    event = await _get_or_create_event_for_date(
        session, group.id, message.from_user, selected_date, message.chat
    )

    event_service = EventService(
        UserRepository(session),
        GroupRepository(session),
        EventRepository(session),
    )
    await event_service.attach_dish(event.id, dish.id, message.from_user)

    existing_jobs = [
        bot.scheduler.get_job(f"event_{event.id}_3d"),
        bot.scheduler.get_job(f"event_{event.id}_1d"),
    ]
    if not any(existing_jobs):
        schedule_event_reminders(bot.scheduler, event, bot, session)

    await message.answer(
        f"✅ {dish.title} запланировано на {_format_date_ru(selected_date)}!"
    )


@router.message(Command("sbor_mv"))
async def cmd_sbor_mv(message: types.Message, session: AsyncSession):
    group = await GroupRepository(session).get_or_create(message.chat)
    event_repo = EventRepository(session)
    upcoming = await event_repo.list_upcoming_by_group(group.id)

    if not upcoming:
        await message.answer("Предстоящих тусовок пока нет.")
        return

    buttons = []
    for event in upcoming:
        event_with_dishes = await event_repo.get_by_id_with_dishes(event.id)
        if not event_with_dishes or not _can_manage_event(event_with_dishes, message.from_user.id):
            continue
        date_text = _format_date_ru(event_with_dishes.event_date.date())
        dishes_text = _plain_dish_titles(event_with_dishes)
        btn_text = f"✏️ {date_text} — {dishes_text}"
        if len(btn_text) > 64:
            btn_text = btn_text[:63] + "…"
        buttons.append([types.InlineKeyboardButton(
            text=btn_text,
            callback_data=f"sbor_mv_select:{event.id}"
        )])

    if not buttons:
        await message.answer("Нет тусовок, которые ты мог бы редактировать.")
        return

    await message.answer(
        "Какую тусовку перенести?",
        reply_markup=types.InlineKeyboardMarkup(inline_keyboard=buttons)
    )


@router.callback_query(F.data.startswith("sbor_mv_select:"))
async def sbor_mv_select_callback(callback: types.CallbackQuery):
    event_id = int(callback.data.split(":")[1])
    today = date.today()
    await callback.message.edit_text(
        "Выбери новую дату:",
        reply_markup=calendar_keyboard(today.year, today.month, f"cal_sbor_mv:{event_id}")
    )
    await callback.answer()


@router.callback_query(F.data.startswith("cal_sbor_mv:"))
async def calendar_sbor_mv_callback(
    callback: types.CallbackQuery,
    session: AsyncSession,
    bot: Bot,
):
    parts = callback.data.split(":")
    action = parts[2]

    if action == "ignore":
        await callback.answer()
        return

    if action == "month":
        year, month = int(parts[3]), int(parts[4])
        event_id = int(parts[1])
        await callback.message.edit_reply_markup(
            reply_markup=calendar_keyboard(year, month, f"cal_sbor_mv:{event_id}")
        )
        await callback.answer()
        return

    if action == "date":
        event_id = int(parts[1])
        selected_date = date.fromisoformat(parts[3])

        event_repo = EventRepository(session)
        event = await event_repo.get_by_id(event_id)

        if not event:
            await callback.answer("Тусовка не найдена.")
            return

        if not _can_manage_event(event, callback.from_user.id):
            await callback.answer("Редактировать может только организатор или администратор.")
            return

        if event.status == "cancelled":
            await callback.answer("Эта тусовка уже отменена.")
            return

        remove_event_reminders(bot.scheduler, event_id)
        new_event_date = datetime.combine(selected_date, datetime.min.time())
        updated_event = await event_repo.update_date(event_id, new_event_date, False)
        schedule_event_reminders(bot.scheduler, updated_event, bot, session)

        event_with_dishes = await event_repo.get_by_id_with_dishes(event_id)
        dishes_text = _plain_dish_titles(event_with_dishes)

        await callback.message.edit_text(
            f"✏️ {dishes_text}\n"
            f"{_format_date_ru(selected_date)}\n"
            f"Напоминания обновлены."
        )
        await callback.answer()


@router.message(Command("kill_sbor"))
async def cmd_kill_sbor(message: types.Message, session: AsyncSession):
    group = await GroupRepository(session).get_or_create(message.chat)
    event_repo = EventRepository(session)
    upcoming = await event_repo.list_upcoming_by_group(group.id)

    if not upcoming:
        await message.answer("Предстоящих тусовок пока нет.")
        return

    buttons = []
    for event in upcoming:
        event_with_dishes = await event_repo.get_by_id_with_dishes(event.id)
        if not event_with_dishes or not _can_manage_event(event_with_dishes, message.from_user.id):
            continue
        date_text = _format_date_ru(event_with_dishes.event_date.date())
        dishes_text = _plain_dish_titles(event_with_dishes)
        btn_text = f"❌ {date_text} — {dishes_text}"
        if len(btn_text) > 64:
            btn_text = btn_text[:63] + "…"
        buttons.append([types.InlineKeyboardButton(
            text=btn_text,
            callback_data=f"kill_sbor_select:{event.id}"
        )])

    if not buttons:
        await message.answer("Нет тусовок, которые ты мог бы отменить.")
        return

    await message.answer(
        "Какую тусовку отменить?",
        reply_markup=types.InlineKeyboardMarkup(inline_keyboard=buttons)
    )


@router.callback_query(F.data.startswith("kill_sbor_select:"))
async def kill_sbor_select_callback(
    callback: types.CallbackQuery,
    session: AsyncSession,
    bot: Bot,
):
    event_id = int(callback.data.split(":")[1])
    event_repo = EventRepository(session)
    event = await event_repo.get_by_id(event_id)

    if not event:
        await callback.answer("Тусовка не найдена.")
        return

    if not _can_manage_event(event, callback.from_user.id):
        await callback.answer("Отменить может только организатор или администратор.")
        return

    if event.status == "cancelled":
        await callback.answer("Эта тусовка уже отменена.")
        return

    await event_repo.cancel(event_id)
    remove_event_reminders(bot.scheduler, event_id)

    event_with_dishes = await event_repo.get_by_id_with_dishes(event_id)
    dishes_text = _plain_dish_titles(event_with_dishes)
    date_text = _format_date_ru(event.event_date.date())
    text = (
        f"❌ {dishes_text}\n"
        f"{date_text}\n"
        f"Отменил: {callback.from_user.first_name}"
    )

    await callback.message.edit_text(text, parse_mode="HTML", disable_web_page_preview=True)
    await callback.answer("Отменено")


def _dish_title_html(dish) -> str:
    title = dish.title
    if dish.url:
        return f'<a href="{dish.url}">{title}</a>'
    return title


def _plain_dish_titles(event_with_dishes) -> str:
    titles = [ed.dish.title for ed in event_with_dishes.event_dishes]
    return ", ".join(titles) if titles else "блюда не выбраны"


@router.message(Command("sbor_ls"))
async def cmd_sbor_ls(message: types.Message, session: AsyncSession):
    group = await GroupRepository(session).get_or_create(message.chat)
    events = await EventRepository(session).list_upcoming_by_group(group.id)

    if not events:
        await message.answer("Предстоящих тусовок пока нет. Создай: /sbor")
        return

    lines = []
    for event in events:
        event_with_dishes = await EventRepository(session).get_by_id_with_dishes(event.id)
        dish_titles = [_dish_title_html(ed.dish) for ed in event_with_dishes.event_dishes]

        if dish_titles:
            dishes_text = ", ".join(dish_titles)
        else:
            dishes_text = "блюда не выбраны"

        lines.append(f"{_format_date_ru(event.event_date.date())}\n{dishes_text}")

    await message.answer(
        "Предстоящие тусовки:\n\n" + "\n\n".join(lines),
        parse_mode="HTML",
        disable_web_page_preview=True,
    )


@router.callback_query(F.data.startswith("rsvp:"))
async def rsvp_callback(callback: types.CallbackQuery, session: AsyncSession):
    parts = callback.data.split(":")
    event_id = int(parts[1])
    action = parts[2]

    event_repo = EventRepository(session)
    user_repo = UserRepository(session)

    await user_repo.get_or_create(callback.from_user)

    if action == "yes":
        added = await event_repo.add_participant(event_id, callback.from_user.id)
        if not added:
            await callback.answer("Ты уже идёшь на эту тусовку 😉")
        else:
            await callback.answer("Отлично, записал!")
    else:
        removed = await event_repo.remove_participant(event_id, callback.from_user.id)
        if not removed:
            await callback.answer("Ты и так не шёл на эту тусовку")
        else:
            await callback.answer("Жаль, что ты передумал")

    event = await event_repo.get_by_id_with_dishes(event_id)
    text = build_event_card_text(event)

    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=rsvp_keyboard(event.id))


# ===== Медиаархив (/mem, /mem_ls) =====

@router.message(Command("mem"))
async def cmd_mem(message: types.Message, session: AsyncSession):
    if not message.reply_to_message:
        await message.answer(
            "Команда /mem должна быть ответом на фото или видео.\n"
            "Зажми сообщение с медиа → Ответить → напиши /mem"
        )
        return

    replied = message.reply_to_message
    if not replied.photo and not replied.video:
        await message.answer("Команда /mem работает только с фото и видео.")
        return

    media_type = "photo" if replied.photo else "video"
    message_id = replied.message_id
    chat_id = message.chat.id
    media_group_id = replied.media_group_id

    now = datetime.now()
    today = now.date()
    yesterday = today - timedelta(days=1)
    last_36h = now - timedelta(hours=36)

    group = await GroupRepository(session).get_or_create(message.chat)
    event_repo = EventRepository(session)

    today_events = await event_repo.list_by_group_and_date(group.id, today)
    recent_events = await event_repo.list_by_group_since(group.id, last_36h)
    yesterday_events = [e for e in recent_events if e.event_date.date() == yesterday]

    if not today_events and not yesterday_events:
        await message.answer("Не нашёл подходящей тусовки. Создайте /sbor.")
        return

    if len(today_events) == 1 and not yesterday_events:
        event = today_events[0]
        saved = await _save_media_to_event(
            session, event.id, message_id, chat_id, media_group_id, media_type, message.from_user
        )
        if saved:
            event_with_dishes = await event_repo.get_by_id_with_dishes(event.id)
            dishes_text = _plain_dish_titles(event_with_dishes)
            date_text = _format_date_ru(event.event_date.date())
            await message.answer(
                f"✅ Сохранено в архив тусовки:\n{date_text} — {dishes_text}"
            )
        else:
            await message.answer("Этот шедевр уже в архиве!")
        return

    if len(yesterday_events) == 1 and not today_events:
        event = yesterday_events[0]
        saved = await _save_media_to_event(
            session, event.id, message_id, chat_id, media_group_id, media_type, message.from_user
        )
        if saved:
            event_with_dishes = await event_repo.get_by_id_with_dishes(event.id)
            dishes_text = _plain_dish_titles(event_with_dishes)
            date_text = _format_date_ru(event.event_date.date())
            await message.answer(
                f"✅ Сохранено в архив вчерашней тусовки:\n{date_text} — {dishes_text}"
            )
        else:
            await message.answer("Этот шедевр уже в архиве!")
        return

    candidate_events = today_events + yesterday_events
    buttons = []
    for event in candidate_events:
        date_text = _format_date_ru(event.event_date.date())
        label = f"{'Сегодня' if event.event_date.date() == today else 'Вчера'}: {date_text}"
        callback = (
            f"mem_attach:{event.id}:{message_id}:{chat_id}:"
            f"{media_type}:{media_group_id or 'null'}"
        )
        buttons.append([types.InlineKeyboardButton(text=label, callback_data=callback)])

    await message.answer(
        "К какой тусовке привязать это медиа?",
        reply_markup=types.InlineKeyboardMarkup(inline_keyboard=buttons)
    )


@router.callback_query(F.data.startswith("mem_attach:"))
async def mem_attach_callback(callback: types.CallbackQuery, session: AsyncSession):
    parts = callback.data.split(":")
    event_id = int(parts[1])
    message_id = int(parts[2])
    chat_id = int(parts[3])
    media_type = parts[4]
    media_group_id = parts[5] if parts[5] != "null" else None

    saved = await _save_media_to_event(
        session, event_id, message_id, chat_id, media_group_id, media_type, callback.from_user
    )

    if saved:
        event_repo = EventRepository(session)
        event_with_dishes = await event_repo.get_by_id_with_dishes(event_id)
        dishes_text = _plain_dish_titles(event_with_dishes)
        date_text = _format_date_ru(event_with_dishes.event_date.date())
        await callback.message.edit_text(
            f"✅ Медиа добавлено в архив тусовки:\n{date_text} — {dishes_text}"
        )
    else:
        await callback.message.edit_text("Этот шедевр уже в архиве!")

    await callback.answer()


@router.message(Command("mem_ls"))
async def cmd_mem_ls(message: types.Message, session: AsyncSession):
    group = await GroupRepository(session).get_or_create(message.chat)
    event_repo = EventRepository(session)
    events = await event_repo.list_recent_with_media(group.id, days=30, limit=10)

    if not events:
        await message.answer("Пока нет сохранённых воспоминаний.")
        return

    buttons = []
    for event in events:
        event_with_dishes = await event_repo.get_by_id_with_dishes(event.id)
        dishes_text = _plain_dish_titles(event_with_dishes)
        date_text = _format_date_ru(event.event_date.date())
        btn_text = f"{date_text} — {dishes_text}"
        if len(btn_text) > 64:
            btn_text = btn_text[:63] + "…"
        buttons.append([types.InlineKeyboardButton(
            text=btn_text,
            callback_data=f"mem_ls_open:{event.id}"
        )])

    await message.answer(
        "Архивы воспоминаний:",
        reply_markup=types.InlineKeyboardMarkup(inline_keyboard=buttons)
    )


@router.callback_query(F.data.startswith("mem_ls_open:"))
async def mem_ls_open_callback(callback: types.CallbackQuery, session: AsyncSession):
    event_id = int(callback.data.split(":")[1])
    event_repo = EventRepository(session)
    media_repo = MediaRepository(session)

    event_with_dishes = await event_repo.get_by_id_with_dishes(event_id)
    if not event_with_dishes:
        await callback.answer("Тусовка не найдена.")
        return

    media = await media_repo.list_by_event(event_id)
    if not media:
        await callback.answer("В этой тусовке пока нет медиа.")
        return

    dishes_text = _plain_dish_titles(event_with_dishes)
    date_text = _format_date_ru(event_with_dishes.event_date.date())

    lines = [f"{date_text} — {dishes_text}"]
    seen_media_groups = set()

    for item in media:
        if item.media_group_id:
            if item.media_group_id in seen_media_groups:
                continue
            seen_media_groups.add(item.media_group_id)

        author = item.added_by.first_name or item.added_by.username or "Участник"
        if item.media_type == "photo":
            label = f"⭐️ Фотки от {author}"
        else:
            label = f"⭐️ Видео от {author}"
        link = _message_link(item.chat_id, item.message_id)
        lines.append(f'<a href="{link}">{label}</a>')

    await callback.message.edit_text(
        "\n".join(lines),
        parse_mode="HTML",
        disable_web_page_preview=True,
    )
    await callback.answer()


async def _save_media_to_event(
    session: AsyncSession,
    event_id: int,
    message_id: int,
    chat_id: int,
    media_group_id: str | None,
    media_type: str,
    added_by_telegram_user: types.User,
) -> bool:
    user_repo = UserRepository(session)
    media_repo = MediaRepository(session)

    user = await user_repo.get_or_create(added_by_telegram_user)

    already_exists = await media_repo.exists_for_event(
        event_id=event_id,
        message_id=message_id,
        media_group_id=media_group_id,
    )
    if already_exists:
        return False

    await media_repo.create(
        event_id=event_id,
        message_id=message_id,
        chat_id=chat_id,
        media_group_id=media_group_id,
        media_type=media_type,
        added_by_id=user.id,
    )
    return True
