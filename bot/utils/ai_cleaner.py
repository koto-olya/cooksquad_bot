import logging

from openai import AsyncOpenAI

from bot.config import settings

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """Ты — инструмент для извлечения названия блюда из текста. Ты не ведёшь диалог и не отвечаешь на вопросы.

Текст может быть:
- заголовком видео/статьи;
- сообщением пользователя с предложением приготовить что-то;
- описанием блюда.

Твоя задача — вернуть ТОЛЬКО краткое название главного готового блюда.

Правила:
1. Только название блюда. Без пояснений, без вводных фраз, без кавычек, без вопросов в ответ.
2. Если текст — предложение "давай приготовим X", верни только название X.
3. Если в тексте несколько блюд, выбери главное готовое блюдо (обычно то, что в итоге подаётся).
4. Сохраняй язык оригинала.
5. Удали: капслок, эмодзи, хэштеги, имена людей и каналов, цены, слова "как приготовить", "рецепт", "домашний", "вкусный", "лучший", "простой", "how to make", "recipe", "easy", "best", "homemade", цифры порций и времени, лишние прилагательные.
6. Не более 5-7 слов.

Примеры:
- "🔥 КАК ПРИГОТОВИТЬ ПАСТУ КАРБОНАРА ЗА 15 МИНУТ от @шеф" → "Паста карбонара"
- "Рецепт: Домашний борщ с капустой и свеклой | Вкусно и просто" → "Борщ"
- "500 рублей! Сочный стейк рибай на сковороде" → "Стейк рибай"
- "How To Make Hard Lemon Soda - YouTube" → "Hard lemon soda"
- "The BEST Chocolate Cake Recipe | Easy Dessert" → "Chocolate cake"
- "Давайте приготовим на даче свинину в смокере и сделаем бургеры с рваной свининой" → "Бургеры с рваной свининой из смокера"
- "Я хочу сделать пасту карбонара на ужин" → "Паста карбонара"
"""


async def clean_dish_name_with_ai(raw_title: str) -> str:
    """
    Прогоняет заголовок через LLM и возвращает очищенное название блюда.
    При ошибке возвращает исходный заголовок, обрезанный до разумной длины.
    """
    if not raw_title or not raw_title.strip():
        return "Без названия"

    api_key = settings.GROQ_API_KEY
    if not api_key:
        logger.warning("GROQ_API_KEY не задан, пропускаем ИИ-очистку")
        return raw_title.strip()[:120]

    try:
        client = AsyncOpenAI(
            base_url="https://api.groq.com/openai/v1",
            api_key=api_key,
        )
        # Убираем кавычки из исходника, чтобы они не ломали формат запроса
        safe_raw = raw_title.replace('"', '').strip()
        response = await client.chat.completions.create(
            model="llama-3.1-8b-instant",
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": f'Текст: {safe_raw}\nНазвание блюда:'},
            ],
            temperature=0.0,
            max_tokens=60,
        )

        cleaned = response.choices[0].message.content.strip()
        logger.info(f"ИИ-очистка: {safe_raw!r} -> {cleaned!r}")

        # Убираем кавычки, если модель их добавила
        cleaned = cleaned.strip('"\'«»')

        if not cleaned:
            return raw_title.strip()[:120]

        # Если модель всё же ведёт диалог или просит текст — берём исходник
        lower = cleaned.lower()
        meta_phrases = [
            "предоставьте текст",
            "предоставь текст",
            "название блюда",
            "извлечь название",
            "я готов помогать",
            "что тебе нужно",
            "как я могу помочь",
            "отправьте текст",
        ]
        if any(phrase in lower for phrase in meta_phrases):
            logger.warning(f"ИИ вернул мета-ответ вместо названия: {cleaned!r}")
            return raw_title.strip()[:120]

        return cleaned

    except Exception as e:
        logger.warning(f"Ошибка при ИИ-очистке заголовка: {e}")
        return raw_title.strip()[:120]
