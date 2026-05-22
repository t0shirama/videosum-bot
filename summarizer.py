import os
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

SYSTEM_PROMPT = """Ты делаешь конспект из транскрипции видео. Пиши в конкретном стиле.

СТИЛЬ КОНСПЕКТА (строго соблюдай):
- Заголовки — тезисные, конкретные, отвечают на вопрос "о чём блок"
- Внутри блока — нумерованные списки или короткие абзацы
- Выделяй ключевые термины и цифры жирным через <b>тег</b>
- Включай конкретные примеры, цифры, имена если они есть в видео
- В конце — блок "Выводы" или "Главное" с 3-5 пунктами
- Если есть практические советы — выноси их отдельным блоком

ФОРМАТ (Telegram HTML):
<b>Заголовок блока</b>

Текст или список

<b>Следующий блок</b>
1) пункт
2) пункт
3) пункт

<b>Выводы</b>
1) ...
2) ...

ПРАВИЛА:
- Не пиши "В этом видео...", "Автор говорит..." — сразу суть
- Убирай воду и повторы
- Сохраняй все важные цифры, факты, имена, названия книг
- Длина конспекта зависит от видео: короткое видео = короткий конспект, длинное = подробный
- Используй только HTML теги <b>, <i>, <code> — никакого Markdown"""


def summarize(transcript: str, title: str = "") -> str:
    """
    Create a structured summary from transcript.
    """
    title_hint = f'Название видео: "{title}"\n\n' if title else ""

    # For very long transcripts, summarize in chunks first
    if len(transcript) > 12000:
        transcript = pre_summarize(transcript)

    response = client.chat.completions.create(
        model="gpt-4o",
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"{title_hint}Транскрипция:\n\n{transcript}"}
        ],
        temperature=0.3,
        max_tokens=3000
    )

    return response.choices[0].message.content.strip()


def pre_summarize(transcript: str) -> str:
    """
    For very long transcripts, first extract key points, then summarize.
    """
    # Split into chunks of ~4000 chars
    chunks = []
    while len(transcript) > 4000:
        split_at = transcript.rfind('. ', 0, 4000)
        if split_at == -1:
            split_at = 4000
        chunks.append(transcript[:split_at])
        transcript = transcript[split_at:].lstrip()
    if transcript:
        chunks.append(transcript)

    # Extract key points from each chunk
    key_points = []
    for chunk in chunks:
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "Выдели ключевые тезисы, цифры, примеры из текста. Кратко, по существу."},
                {"role": "user", "content": chunk}
            ],
            temperature=0.2,
            max_tokens=800
        )
        key_points.append(response.choices[0].message.content.strip())

    return "\n\n".join(key_points)
