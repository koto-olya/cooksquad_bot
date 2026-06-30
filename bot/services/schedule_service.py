from datetime import date

from aiogram.types import User as TgUser

from bot.repositories.schedule_repo import ScheduleRepository
from bot.repositories.user_repo import UserRepository


class ScheduleService:
    def __init__(self, user_repo: UserRepository, schedule_repo: ScheduleRepository):
        self.user_repo = user_repo
        self.schedule_repo = schedule_repo

    async def schedule_personal(
        self,
        telegram_user: TgUser,
        dish_id: int,
        scheduled_date: date,
    ):
        user = await self.user_repo.get_or_create(telegram_user)
        return await self.schedule_repo.upsert_personal(
            user.id, dish_id, scheduled_date
        )
