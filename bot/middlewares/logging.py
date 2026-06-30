import logging
from typing import Callable, Awaitable, Dict, Any

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject, Message, CallbackQuery

logger = logging.getLogger(__name__)


class LoggingMiddleware(BaseMiddleware):
    """Логирует входящие сообщения и callback-запросы."""

    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any],
    ) -> Any:
        if isinstance(event, Message):
            chat = event.chat
            user = event.from_user
            text = event.text or event.caption or ""
            logger.info(
                "msg chat_id=%s user_id=%s username=%s text=%r",
                chat.id if chat else None,
                user.id if user else None,
                user.username if user else None,
                text,
            )
        elif isinstance(event, CallbackQuery):
            user = event.from_user
            logger.info(
                "callback user_id=%s username=%s data=%r message_id=%s",
                user.id if user else None,
                user.username if user else None,
                event.data,
                event.message.message_id if event.message else None,
            )

        return await handler(event, data)
