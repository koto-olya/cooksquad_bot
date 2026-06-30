from datetime import date

from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession

from bot.models.base import PersonalSchedule, Dish


class ScheduleRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(self, user_id: int, dish_id: int, scheduled_date: date) -> PersonalSchedule:
        schedule = PersonalSchedule(
            user_id=user_id,
            dish_id=dish_id,
            scheduled_date=scheduled_date,
        )
        self.session.add(schedule)
        await self.session.flush()
        return schedule

    async def list_by_user(self, user_id: int):
        result = await self.session.execute(
            select(PersonalSchedule)
            .where(PersonalSchedule.user_id == user_id)
            .order_by(PersonalSchedule.scheduled_date)
        )
        return result.scalars().all()

    async def list_by_user_with_dishes(self, user_id: int):
        """Возвращает пары (PersonalSchedule, Dish), отсортированные по дате."""
        result = await self.session.execute(
            select(PersonalSchedule, Dish)
            .join(Dish, PersonalSchedule.dish_id == Dish.id)
            .where(PersonalSchedule.user_id == user_id)
            .order_by(PersonalSchedule.scheduled_date)
        )
        return result.all()

    async def list_unscheduled_personal_dishes(self, user_id: int):
        """Возвращает личные блюда без запланированной даты."""
        result = await self.session.execute(
            select(Dish)
            .outerjoin(PersonalSchedule, PersonalSchedule.dish_id == Dish.id)
            .where(
                Dish.user_id == user_id,
                Dish.scope == "personal",
                PersonalSchedule.id.is_(None),
            )
            .order_by(Dish.created_at.desc())
        )
        return result.scalars().all()

    async def get_by_user_and_dish(
        self,
        user_id: int,
        dish_id: int,
    ) -> PersonalSchedule | None:
        result = await self.session.execute(
            select(PersonalSchedule).where(
                PersonalSchedule.user_id == user_id,
                PersonalSchedule.dish_id == dish_id,
            )
        )
        return result.scalar_one_or_none()

    async def upsert_personal(
        self,
        user_id: int,
        dish_id: int,
        scheduled_date: date,
    ) -> PersonalSchedule:
        schedule = await self.get_by_user_and_dish(user_id, dish_id)
        if schedule:
            schedule.scheduled_date = scheduled_date
            await self.session.flush()
            return schedule
        return await self.create(user_id, dish_id, scheduled_date)

    async def delete_by_user_and_dish(
        self,
        user_id: int,
        dish_id: int,
    ) -> bool:
        result = await self.session.execute(
            delete(PersonalSchedule).where(
                PersonalSchedule.user_id == user_id,
                PersonalSchedule.dish_id == dish_id,
            )
        )
        await self.session.flush()
        return result.rowcount > 0
