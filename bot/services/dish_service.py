from aiogram.types import User as TgUser

from bot.enums import DishScope
from bot.parser.link_parser import parse_input
from bot.repositories.dish_repo import DishRepository
from bot.repositories.user_repo import UserRepository


class DishService:
    def __init__(self, user_repo: UserRepository, dish_repo: DishRepository):
        self.user_repo = user_repo
        self.dish_repo = dish_repo

    async def add_personal(self, telegram_user: TgUser, raw_input: str):
        user = await self.user_repo.get_or_create(telegram_user)
        source_type, url, title = await parse_input(raw_input)
        return await self.dish_repo.create(
            user_id=user.id,
            scope=DishScope.PERSONAL,
            source_type=source_type.value,
            title=title or raw_input,
            raw_input=raw_input,
            url=url,
        )

    async def add_community(
        self,
        telegram_user: TgUser,
        chat,
        raw_input: str,
    ):
        from bot.repositories.group_repo import GroupRepository
        user = await self.user_repo.get_or_create(telegram_user)
        group = await GroupRepository(self.dish_repo.session).get_or_create(chat)
        source_type, url, title = await parse_input(raw_input)
        return await self.dish_repo.create(
            user_id=user.id,
            group_id=group.id,
            scope=DishScope.COMMUNITY,
            source_type=source_type.value,
            title=title or raw_input,
            raw_input=raw_input,
            url=url,
        )
