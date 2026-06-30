import asyncio
import logging

from aiogram import Bot, Dispatcher
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker

from bot.commands import set_commands
from bot.config import settings
from bot.logging_config import setup_logging
from bot.models.base import Base
from bot.handlers import common, private_menu, group_events, admin
from bot.middlewares.db_session import DbSessionMiddleware
from bot.middlewares.logging import LoggingMiddleware

setup_logging(level=logging.INFO)


async def main():
    engine = create_async_engine(settings.DATABASE_URL, echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    sessionmaker = async_sessionmaker(engine, expire_on_commit=False)

    bot = Bot(token=settings.BOT_TOKEN)
    dp = Dispatcher()

    scheduler = AsyncIOScheduler()
    scheduler.start()
    bot.scheduler = scheduler

    dp.update.middleware(DbSessionMiddleware(sessionmaker))
    dp.update.middleware(LoggingMiddleware())

    dp.include_router(common.router)
    dp.include_router(private_menu.router)
    dp.include_router(group_events.router)
    dp.include_router(admin.router)

    await set_commands(bot)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
