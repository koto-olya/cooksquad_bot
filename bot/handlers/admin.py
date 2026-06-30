from datetime import datetime

from aiogram import Router, types, F
from aiogram.filters import Command
from sqlalchemy.ext.asyncio import AsyncSession

from bot.filters.admin import IsAdmin
from bot.repositories.statistics_repo import StatisticsRepository

router = Router()
router.message.filter(F.chat.type == "private")


@router.message(Command("stats"), IsAdmin())
async def cmd_stats(message: types.Message, session: AsyncSession):
    stats_repo = StatisticsRepository(session)

    now = datetime.now()
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    year_start = now.replace(month=1, day=1, hour=0, minute=0, second=0, microsecond=0)

    month_count = await stats_repo.count_events_by_period(month_start, now)
    year_count = await stats_repo.count_events_by_period(year_start, now)
    status_counts = await stats_repo.count_events_by_status()
    top_dishes = await stats_repo.top_dishes(limit=5)

    top_dishes_text = "\n".join(
        [f"{i+1}. {d['title']} — {d['count']} раз" for i, d in enumerate(top_dishes)]
    ) or "Пока нет данных"

    text = (
        f"📊 <b>Статистика бота</b>\n\n"
        f"Тусовок за месяц: {month_count}\n"
        f"Тусовок за год: {year_count}\n\n"
        f"По статусам:\n"
        f"• Запланировано: {status_counts.get('planned', 0)}\n"
        f"• Проведено: {status_counts.get('done', 0)}\n"
        f"• Отменено: {status_counts.get('cancelled', 0)}\n\n"
        f"🔥 Топ блюд:\n{top_dishes_text}"
    )

    await message.answer(text, parse_mode="HTML")
