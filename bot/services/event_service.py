from datetime import datetime

from aiogram.types import User as TgUser

from bot.repositories.event_repo import EventRepository
from bot.repositories.group_repo import GroupRepository
from bot.repositories.user_repo import UserRepository


class EventService:
    def __init__(
        self,
        user_repo: UserRepository,
        group_repo: GroupRepository,
        event_repo: EventRepository,
    ):
        self.user_repo = user_repo
        self.group_repo = group_repo
        self.event_repo = event_repo

    async def create(
        self,
        telegram_user: TgUser,
        chat,
        title: str,
        event_date: datetime,
        has_time: bool,
    ):
        user = await self.user_repo.get_or_create(telegram_user)
        group = await self.group_repo.get_or_create(chat)
        return await self.event_repo.create(group.id, user.id, title, event_date, has_time)

    async def attach_dish(
        self,
        event_id: int,
        dish_id: int,
        assigned_by_telegram_user: TgUser,
    ):
        user = await self.user_repo.get_or_create(assigned_by_telegram_user)
        await self.event_repo.add_dish(event_id, dish_id, user.id)
