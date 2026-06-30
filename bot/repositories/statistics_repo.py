from datetime import datetime

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from bot.models.base import CommunityEvent, EventDish, Dish, EventParticipant


class StatisticsRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def count_events_by_period(
        self,
        start: datetime,
        end: datetime,
        group_id: int | None = None,
    ) -> int:
        query = select(func.count(CommunityEvent.id)).where(
            CommunityEvent.event_date >= start,
            CommunityEvent.event_date < end,
        )
        if group_id:
            query = query.where(CommunityEvent.group_id == group_id)

        result = await self.session.execute(query)
        return result.scalar_one()

    async def count_events_by_status(self, group_id: int | None = None):
        query = select(
            CommunityEvent.status,
            func.count(CommunityEvent.id),
        ).group_by(CommunityEvent.status)

        if group_id:
            query = query.where(CommunityEvent.group_id == group_id)

        result = await self.session.execute(query)
        return {row[0]: row[1] for row in result.all()}

    async def top_dishes(
        self,
        limit: int = 10,
        group_id: int | None = None,
    ) -> list[dict]:
        query = (
            select(Dish.title, func.count(EventDish.id).label("count"))
            .join(EventDish, EventDish.dish_id == Dish.id)
            .join(CommunityEvent, CommunityEvent.id == EventDish.event_id)
            .group_by(Dish.title)
            .order_by(func.count(EventDish.id).desc())
            .limit(limit)
        )

        if group_id:
            query = query.where(CommunityEvent.group_id == group_id)

        result = await self.session.execute(query)
        return [{"title": row[0], "count": row[1]} for row in result.all()]

    async def user_activity(self, user_id: int) -> dict:
        organized_result = await self.session.execute(
            select(func.count(CommunityEvent.id)).where(
                CommunityEvent.organizer_id == user_id
            )
        )
        organized = organized_result.scalar_one()

        participated_result = await self.session.execute(
            select(func.count(EventParticipant.id)).where(
                EventParticipant.user_id == user_id
            )
        )
        participated = participated_result.scalar_one()

        return {
            "organized": organized,
            "participated": participated,
        }
