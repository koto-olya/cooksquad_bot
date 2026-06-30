from datetime import datetime, date, timedelta

from sqlalchemy import select, delete, func
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from bot.enums import EventStatus
from bot.models.base import CommunityEvent, EventDish, EventParticipant, EventMedia, Dish, User, Group


class EventRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(
        self,
        group_id: int,
        organizer_id: int,
        title: str,
        event_date: datetime,
        has_time: bool,
    ) -> CommunityEvent:
        event = CommunityEvent(
            group_id=group_id,
            organizer_id=organizer_id,
            title=title,
            event_date=event_date,
            has_time=has_time,
            status=EventStatus.PLANNED.value,
        )
        self.session.add(event)
        await self.session.flush()
        return event

    async def get_by_id(self, event_id: int) -> CommunityEvent | None:
        result = await self.session.execute(
            select(CommunityEvent)
            .where(CommunityEvent.id == event_id)
            .options(selectinload(CommunityEvent.organizer))
            .options(selectinload(CommunityEvent.group))
        )
        return result.scalar_one_or_none()

    async def get_by_id_with_dishes(self, event_id: int) -> CommunityEvent | None:
        result = await self.session.execute(
            select(CommunityEvent)
            .where(CommunityEvent.id == event_id)
            .options(selectinload(CommunityEvent.organizer))
            .options(
                selectinload(CommunityEvent.event_dishes).selectinload(EventDish.dish)
            )
            .options(
                selectinload(CommunityEvent.event_dishes).selectinload(EventDish.assigned_by)
            )
            .options(selectinload(CommunityEvent.participants).selectinload(EventParticipant.user))
        )
        return result.scalar_one_or_none()

    async def list_upcoming_by_group(self, group_id: int):
        result = await self.session.execute(
            select(CommunityEvent)
            .where(
                CommunityEvent.group_id == group_id,
                CommunityEvent.event_date >= datetime.now().replace(hour=0, minute=0, second=0, microsecond=0),
                CommunityEvent.status != EventStatus.CANCELLED.value,
            )
            .order_by(CommunityEvent.event_date)
        )
        return result.scalars().all()

    async def list_by_group_and_date(self, group_id: int, target_date: date):
        start = datetime.combine(target_date, datetime.min.time())
        end = start + timedelta(days=1)
        result = await self.session.execute(
            select(CommunityEvent)
            .where(
                CommunityEvent.group_id == group_id,
                CommunityEvent.event_date >= start,
                CommunityEvent.event_date < end,
                CommunityEvent.status != EventStatus.CANCELLED.value,
            )
            .order_by(CommunityEvent.event_date)
        )
        return result.scalars().all()

    async def list_by_group_since(self, group_id: int, since: datetime):
        result = await self.session.execute(
            select(CommunityEvent)
            .where(
                CommunityEvent.group_id == group_id,
                CommunityEvent.event_date >= since,
                CommunityEvent.event_date <= datetime.now(),
                CommunityEvent.status != EventStatus.CANCELLED.value,
            )
            .order_by(CommunityEvent.event_date)
        )
        return result.scalars().all()

    async def list_recent_with_media(self, group_id: int, days: int = 30, limit: int = 10):
        since = datetime.now() - timedelta(days=days)
        result = await self.session.execute(
            select(CommunityEvent)
            .join(EventMedia, EventMedia.event_id == CommunityEvent.id)
            .where(
                CommunityEvent.group_id == group_id,
                CommunityEvent.event_date >= since,
                CommunityEvent.status != EventStatus.CANCELLED.value,
            )
            .group_by(CommunityEvent.id)
            .order_by(CommunityEvent.event_date.desc())
            .limit(limit)
        )
        return result.scalars().all()

    async def get_by_group_and_date(self, group_id: int, event_date: date) -> CommunityEvent | None:
        """Ищет тусовку группы на конкретную дату."""
        start = datetime.combine(event_date, datetime.min.time())
        end = start + timedelta(days=1)
        result = await self.session.execute(
            select(CommunityEvent)
            .where(
                CommunityEvent.group_id == group_id,
                CommunityEvent.event_date >= start,
                CommunityEvent.event_date < end,
                CommunityEvent.status != EventStatus.CANCELLED.value,
            )
            .order_by(CommunityEvent.event_date)
        )
        return result.scalars().first()

    async def update_date(
        self,
        event_id: int,
        event_date: datetime,
        has_time: bool,
    ) -> CommunityEvent | None:
        result = await self.session.execute(
            select(CommunityEvent).where(CommunityEvent.id == event_id)
        )
        event = result.scalar_one_or_none()
        if not event:
            return None

        event.event_date = event_date
        event.has_time = has_time
        await self.session.flush()
        return event

    async def cancel(self, event_id: int) -> bool:
        result = await self.session.execute(
            select(CommunityEvent).where(CommunityEvent.id == event_id)
        )
        event = result.scalar_one_or_none()
        if not event:
            return False
        event.status = EventStatus.CANCELLED.value
        await self.session.flush()
        return True

    async def add_participant(self, event_id: int, user_id: int):
        result = await self.session.execute(
            select(EventParticipant).where(
                EventParticipant.event_id == event_id,
                EventParticipant.user_id == user_id,
            )
        )
        if result.scalar_one_or_none():
            return False

        participant = EventParticipant(event_id=event_id, user_id=user_id)
        self.session.add(participant)
        await self.session.flush()
        return True

    async def remove_participant(self, event_id: int, user_id: int):
        result = await self.session.execute(
            delete(EventParticipant).where(
                EventParticipant.event_id == event_id,
                EventParticipant.user_id == user_id,
            )
        )
        await self.session.flush()
        return result.rowcount > 0

    async def is_participant(self, event_id: int, user_id: int) -> bool:
        result = await self.session.execute(
            select(EventParticipant).where(
                EventParticipant.event_id == event_id,
                EventParticipant.user_id == user_id,
            )
        )
        return result.scalar_one_or_none() is not None

    async def add_dish(
        self,
        event_id: int,
        dish_id: int,
        assigned_by_id: int,
    ) -> EventDish:
        result = await self.session.execute(
            select(EventDish).where(
                EventDish.event_id == event_id,
                EventDish.dish_id == dish_id,
            )
        )
        existing = result.scalar_one_or_none()
        if existing:
            return existing

        event_dish = EventDish(
            event_id=event_id,
            dish_id=dish_id,
            assigned_by_id=assigned_by_id,
        )
        self.session.add(event_dish)
        await self.session.flush()
        return event_dish
