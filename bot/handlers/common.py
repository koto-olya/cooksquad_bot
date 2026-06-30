from aiogram import Router, types
from aiogram.filters import CommandStart, Command

router = Router()


@router.message(CommandStart())
async def cmd_start(message: types.Message):
    if message.chat.type == "private":
        text = (
            "Привет! Здесь ты ведёшь своё личное меню.\n\n"
            "Доступные команды:\n"
            "/add [ссылка или название] — добавить блюдо в личную очередь\n"
            "/list — посмотреть свою очередь\n"
            "/plan — запланировать блюдо на дату\n"
            "/edit — изменить дату или убрать её\n"
            "/delete — удалить блюдо\n\n"
            "Блюда можно добавлять ссылкой или просто текстом — ИИ сам подчистит название."
        )
    else:
        text = (
            "Привет, команда! Я помогаю планировать совместные кулинарные тусовки.\n\n"
            "Что умею:\n"
            "/push [ссылка или название] — добавить блюдо в общую очередь\n"
            "/push_ls — блюда без тусовки: запланировать одним нажатием\n"
            "/sbor — создать тусовку и выбрать блюда\n"
            "/sbor_ls — список предстоящих тусовок\n"
            "/sbor_mv — перенести тусовку\n"
            "/kill_push — удалить непривязанное блюдо\n"
            "/kill_sbor — отменить тусовку\n"
            "/mem — сохранить фото/видео в архив (ответом на медиа)\n"
            "/mem_ls — архив воспоминаний\n\n"
            "Блюда можно добавлять ссылкой или просто текстом — ИИ сам подчистит название."
        )
    await message.answer(text)


@router.message(Command("help"))
async def cmd_help(message: types.Message):
    if message.chat.type == "private":
        text = (
            "/start — начало\n"
            "/add [ссылка или название] — добавить в личную очередь\n"
            "/list — моя очередь\n"
            "/plan — запланировать блюдо\n"
            "/edit — изменить дату\n"
            "/delete — удалить блюдо"
        )
    else:
        text = (
            "/start — начало\n"
            "/push [ссылка или название] — добавить в общую очередь\n"
            "/push_ls — блюда без тусовки\n"
            "/sbor — создать тусовку\n"
            "/sbor_ls — список тусовок\n"
            "/sbor_mv — перенести тусовку\n"
            "/kill_push — удалить непривязанное блюдо\n"
            "/kill_sbor — отменить тусовку\n"
            "/mem — сохранить фото/видео (ответом на медиа)\n"
            "/mem_ls — архив воспоминаний"
        )
    await message.answer(text)
