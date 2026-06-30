from sqlalchemy import select, desc
from sqlalchemy.ext.asyncio import AsyncSession

from bot.enums import DishScope, DishStatus, EventStatus
from bot.models.base import Dish, EventDish, CommunityEvent


class DishRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(
        self,
        user_id: int,
        scope: DishScope,
        source_type: str,
        title: str,
        raw_input: str,
        url: str | None = None,
        group_id: int | None = None,
    ) -> Dish:
        dish = Dish(
            user_id=user_id,
            group_id=group_id,
            scope=scope.value,
            source_type=source_type,
            url=url,
            title=title,
            raw_input=raw_input,
            status=DishStatus.QUEUED.value,
        )
        self.session.add(dish)
        await self.session.flush()
        return dish

    async def get_by_id(self, dish_id: int) -> Dish | None:
        result = await self.session.execute(select(Dish).where(Dish.id == dish_id))
        return result.scalar_one_or_none()

    async def list_personal(self, user_id: int, limit: int = 20):
        result = await self.session.execute(
            select(Dish)
            .where(Dish.user_id == user_id, Dish.scope == DishScope.PERSONAL.value)
            .order_by(desc(Dish.created_at))
            .limit(limit)
        )
        return result.scalars().all()

    async def list_community(self, group_id: int, limit: int = 50):
        result = await self.session.execute(
            select(Dish)
            .where(Dish.group_id == group_id, Dish.scope == DishScope.COMMUNITY.value)
            .order_by(desc(Dish.created_at))
            .limit(limit)
        )
        return result.scalars().all()

    async def list_community_unattached(self, group_id: int, limit: int = 50):
        """Возвращает community-блюда, не прикреплённые к неотменённым тусовкам."""
        attached_subq = (
            select(EventDish.dish_id)
            .join(CommunityEvent, EventDish.event_id == CommunityEvent.id)
            .where(CommunityEvent.status != EventStatus.CANCELLED.value)
            .scalar_subquery()
        )
        result = await self.session.execute(
            select(Dish)
            .where(
                Dish.group_id == group_id,
                Dish.scope == DishScope.COMMUNITY.value,
                Dish.id.notin_(attached_subq),
            )
            .order_by(desc(Dish.created_at))
            .limit(limit)
        )
        return result.scalars().all()
