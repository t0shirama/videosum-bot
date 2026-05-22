# 🎬 VideoSum Bot — конспекты из видео

Telegram-бот который делает структурированные конспекты из видео.

**Поддерживает:**
- YouTube ссылки
- Rutube ссылки  
- VK Видео ссылки
- Видеофайлы (до 50 МБ)

---

## Быстрый старт

### 1. Установи зависимости

```bash
python -m venv venv
venv\Scripts\activate     # Windows
pip install -r requirements.txt
```

### 2. Установи ffmpeg (если ещё нет)

```bash
winget install Gyan.FFmpeg
```

### 3. Создай .env файл

```
TELEGRAM_BOT_TOKEN=токен_от_botfather
OPENAI_API_KEY=ключ_от_openai
```

### 4. Запусти

```bash
python bot.py
```

---

## Команды бота

- `/start` — приветствие
- `/transcript` — получить полную транскрипцию последнего видео файлом

---

## Стоимость

- Whisper: ~$0.006/мин аудио
- GPT-4o: ~$0.03-0.15 за конспект
- Видео на 1 час ≈ $0.4-0.5 итого

---

## Кастомизация стиля конспекта

Редактируй `SYSTEM_PROMPT` в `summarizer.py`
