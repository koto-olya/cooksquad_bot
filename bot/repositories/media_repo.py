from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from bot.models.base import EventMedia


class MediaRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(
        self,
        event_id: int,
        message_id: int,
        chat_id: int,
        media_group_id: str | None,
        media_type: str,
        added_by_id: int,
    ) -> EventMedia:
        media = EventMedia(
            event_id=event_id,
            message_id=message_id,
            chat_id=chat_id,
            media_group_id=media_group_id,
            media_type=media_type,
            added_by_id=added_by_id,
        )
        self.session.add(media)
        await self.session.flush()
        return media

    async def exists_for_event(
        self,
        event_id: int,
        message_id: int | None = None,
        media_group_id: str | None = None,
    ) -> bool:
        conditions = [EventMedia.event_id == event_id]

        if message_id is not None and media_group_id is not None:
            conditions.append(
                (EventMedia.message_id == message_id) | (EventMedia.media_group_id == media_group_id)
            )
        elif message_id is not None:
            conditions.append(EventMedia.message_id == message_id)
        elif media_group_id is not None:
            conditions.append(EventMedia.media_group_id == media_group_id)
        else:
            return False

        result = await self.session.execute(select(EventMedia).where(*conditions))
        return result.scalar_one_or_none() is not None

    async def list_by_event(self, event_id: int):
        result = await self.session.execute(
            select(EventMedia)
            .where(EventMedia.event_id == event_id)
            .options(selectinload(EventMedia.added_by))
            .order_by(EventMedia.created_at)
        )
        return result.scalars().all()
