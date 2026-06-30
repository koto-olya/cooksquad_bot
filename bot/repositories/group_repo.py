from aiogram.types import Chat
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.models.base import Group


class GroupRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_or_create(self, chat: Chat) -> Group:
        result = await self.session.execute(
            select(Group).where(Group.telegram_id == chat.id)
        )
        group = result.scalar_one_or_none()
        if not group:
            group = Group(telegram_id=chat.id, title=chat.title)
            self.session.add(group)
            await self.session.flush()
        return group
