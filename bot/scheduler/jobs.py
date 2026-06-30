from datetime import datetime, timedelta

from aiogram import Bot
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.models.base import CommunityEvent, EventDish, Dish, Group
from bot.parser.date_parser import format_event_datetime


async def send_event_reminder(bot: Bot, session: AsyncSession, event_id: int, days_before: int):
    result = await session.execute(
        select(CommunityEvent).where(CommunityEvent.id == event_id)
    )
    event = result.scalar_one_or_none()
    if not event or event.status == "cancelled":
        return

    group_result = await session.execute(select(Group).where(Group.id == event.group_id))
    group = group_result.scalar_one()

    dishes_result = await session.execute(
        select(Dish)
        .join(EventDish, EventDish.dish_id == Dish.id)
        .where(EventDish.event_id == event.id)
    )
    dishes = dishes_result.scalars().all()
    dishes_text = "\n".join([f"• {dish.title}" for dish in dishes]) or "Блюда пока не выбраны."

    when_text = "через 3 дня" if days_before == 3 else "завтра"
    date_text = format_event_datetime(event.event_date, event.has_time)

    text = (
        f"⏰ Напоминание: тусовка {when_text}!\n"
        f"{date_text}\n"
        f"Меню:\n{dishes_text}"
    )

    await bot.send_message(chat_id=group.telegram_id, text=text)


def schedule_event_reminders(
    scheduler: AsyncIOScheduler,
    event: CommunityEvent,
    bot: Bot,
    session: AsyncSession,
):
    """
    Ставит два напоминания:
    - за 3 дня до события в 12:00
    - за 1 день до события в 12:00
    """
    event_date = event.event_date

    def at_noon(days_before: int) -> datetime | None:
        reminder_date = (event_date - timedelta(days=days_before)).date()
        reminder_dt = datetime.combine(reminder_date, datetime.min.time().replace(hour=12, minute=0))

        if reminder_dt < datetime.now():
            return None
        return reminder_dt

    reminder_3d = at_noon(3)
    reminder_1d = at_noon(1)

    if reminder_3d:
        scheduler.add_job(
            send_event_reminder,
            "date",
            run_date=reminder_3d,
            args=[bot, session, event.id, 3],
            id=f"event_{event.id}_3d",
            replace_existing=True,
        )

    if reminder_1d:
        scheduler.add_job(
            send_event_reminder,
            "date",
            run_date=reminder_1d,
            args=[bot, session, event.id, 1],
            id=f"event_{event.id}_1d",
            replace_existing=True,
        )


def remove_event_reminders(scheduler, event_id: int):
    """Удаляет запланированные напоминания для события."""
    for suffix in ["3d", "1d"]:
        job_id = f"event_{event_id}_{suffix}"
        try:
            scheduler.remove_job(job_id)
        except Exception:
            pass
