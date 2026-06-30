from aiogram import Bot
from aiogram.types import BotCommand, BotCommandScopeAllPrivateChats, BotCommandScopeAllGroupChats


async def set_commands(bot: Bot) -> None:
    private_commands = [
        BotCommand(command="start", description="Начать"),
        BotCommand(command="add", description="Добавить блюдо в личную очередь"),
        BotCommand(command="list", description="Моя личная очередь"),
        BotCommand(command="plan", description="Запланировать блюдо на дату"),
        BotCommand(command="edit", description="Изменить дату запланированного блюда"),
        BotCommand(command="delete", description="Удалить блюдо из очереди"),
    ]

    group_commands = [
        BotCommand(command="start", description="Начать"),
        BotCommand(command="push", description="Добавить блюдо в общую очередь"),
        BotCommand(command="push_ls", description="Блюда без тусовки для планирования"),
        BotCommand(command="sbor", description="Создать кулинарную тусовку"),
        BotCommand(command="sbor_ls", description="Список тусовок и меню"),
        BotCommand(command="sbor_mv", description="Перенести тусовку"),
        BotCommand(command="kill_push", description="Удалить непривязанное блюдо"),
        BotCommand(command="kill_sbor", description="Отменить тусовку"),
        BotCommand(command="mem", description="Сохранить фото/видео в архив"),
        BotCommand(command="mem_ls", description="Архив воспоминаний тусовок"),
    ]

    await bot.set_my_commands(private_commands, scope=BotCommandScopeAllPrivateChats())
    await bot.set_my_commands(group_commands, scope=BotCommandScopeAllGroupChats())
