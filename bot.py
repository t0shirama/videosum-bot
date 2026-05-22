import logging
import os
import tempfile
import asyncio
from pathlib import Path

from telegram import Update
from telegram.ext import Application, MessageHandler, CommandHandler, filters, ContextTypes
from dotenv import load_dotenv

from downloader import download_audio
from transcriber import transcribe_audio
from summarizer import summarize

load_dotenv()

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
logger = logging.getLogger(__name__)

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
MAX_FILE_SIZE_MB = 50


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "👋 Привет! Я делаю конспекты из видео.\n\n"
        "Что умею:\n"
        "🔗 Ссылки — YouTube, Rutube, VK Видео\n"
        "📁 Видеофайл — отправь прямо в чат (до 50 МБ)\n\n"
        "Просто отправь ссылку или файл — получишь структурированный конспект."
    )


async def handle_url(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip()

    # Detect if message contains a video URL
    video_domains = ["youtube.com", "youtu.be", "rutube.ru", "vk.com/video", "vkvideo.ru"]
    is_video_url = any(d in text for d in video_domains)

    if not is_video_url:
        return  # Not a video link, ignore

    await process_url(update, context, text)


async def process_url(update: Update, context: ContextTypes.DEFAULT_TYPE, url: str):
    msg = await update.message.reply_text("🔗 Получил ссылку, скачиваю аудио...")

    try:
        with tempfile.TemporaryDirectory() as tmpdir:
            await msg.edit_text("⬇️ Скачиваю видео...")
            audio_path, video_title = await asyncio.get_event_loop().run_in_executor(
                None, download_audio, url, tmpdir
            )

            if not audio_path or not Path(audio_path).exists():
                await msg.edit_text("❌ Не удалось скачать видео. Проверь ссылку.")
                return

            file_size_mb = Path(audio_path).stat().st_size / (1024 * 1024)
            if file_size_mb > 200:
                await msg.edit_text("❌ Видео слишком длинное. Попробуй видео до 2 часов.")
                return

            await msg.edit_text(f"📝 Транскрибирую: «{video_title[:50]}»...")
            transcript = await asyncio.get_event_loop().run_in_executor(
                None, transcribe_audio, audio_path
            )

            if not transcript or len(transcript.strip()) < 50:
                await msg.edit_text("❌ Не удалось распознать речь в видео.")
                return

            await msg.edit_text("✍️ Составляю конспект...")
            summary = await asyncio.get_event_loop().run_in_executor(
                None, summarize, transcript, video_title
            )

            await msg.delete()
            # Split if too long for Telegram
            if len(summary) > 4000:
                parts = split_text(summary, 4000)
                for i, part in enumerate(parts):
                    if i == 0:
                        await update.message.reply_text(part, parse_mode="HTML")
                    else:
                        await update.message.reply_text(part, parse_mode="HTML")
            else:
                await update.message.reply_text(summary, parse_mode="HTML")

            # Save transcript
            context.user_data["last_transcript"] = transcript

    except Exception as e:
        logger.error(f"Error: {e}", exc_info=True)
        await msg.edit_text(
            f"❌ Что-то пошло не так.\n\n<code>{str(e)[:300]}</code>",
            parse_mode="HTML"
        )


async def handle_video_file(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.message
    file_obj = message.video or message.document or message.audio

    if not file_obj:
        return

    # Check if document is a video
    if message.document:
        mime = message.document.mime_type or ""
        if not mime.startswith("video/") and not mime.startswith("audio/"):
            return

    file_size_mb = (file_obj.file_size or 0) / (1024 * 1024)
    if file_size_mb > MAX_FILE_SIZE_MB:
        await message.reply_text(f"❌ Файл слишком большой. Максимум {MAX_FILE_SIZE_MB} МБ.")
        return

    msg = await message.reply_text("📁 Получил файл, обрабатываю...")

    try:
        with tempfile.TemporaryDirectory() as tmpdir:
            file = await context.bot.get_file(file_obj.file_id)
            ext = ".mp4"
            if message.audio:
                ext = ".mp3"
            elif message.document and message.document.file_name:
                ext = Path(message.document.file_name).suffix or ".mp4"

            video_path = Path(tmpdir) / f"video{ext}"
            audio_path = Path(tmpdir) / "audio.mp3"

            await msg.edit_text("⬇️ Скачиваю файл...")
            await file.download_to_drive(str(video_path))

            await msg.edit_text("🔊 Извлекаю аудио...")
            os.system(f'ffmpeg -i "{video_path}" -q:a 0 -map a "{audio_path}" -y -loglevel quiet')

            if not audio_path.exists():
                # Try direct transcription if it's already audio
                audio_path = video_path

            await msg.edit_text("📝 Транскрибирую...")
            transcript = await asyncio.get_event_loop().run_in_executor(
                None, transcribe_audio, str(audio_path)
            )

            if not transcript or len(transcript.strip()) < 50:
                await msg.edit_text("❌ Не удалось распознать речь.")
                return

            title = message.document.file_name if message.document else "Видео"
            await msg.edit_text("✍️ Составляю конспект...")
            summary = await asyncio.get_event_loop().run_in_executor(
                None, summarize, transcript, title
            )

            await msg.delete()
            if len(summary) > 4000:
                for part in split_text(summary, 4000):
                    await message.reply_text(part, parse_mode="HTML")
            else:
                await message.reply_text(summary, parse_mode="HTML")

            context.user_data["last_transcript"] = transcript

    except Exception as e:
        logger.error(f"Error processing file: {e}", exc_info=True)
        await msg.edit_text(
            f"❌ Ошибка обработки файла.\n\n<code>{str(e)[:300]}</code>",
            parse_mode="HTML"
        )


async def get_transcript(update: Update, context: ContextTypes.DEFAULT_TYPE):
    transcript = context.user_data.get("last_transcript")
    if not transcript:
        await update.message.reply_text("Нет сохранённой транскрипции. Сначала отправь видео.")
        return
    # Send as file to avoid length limits
    with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False, encoding='utf-8') as f:
        f.write(transcript)
        tmp_path = f.name
    await update.message.reply_document(
        document=open(tmp_path, 'rb'),
        filename="transcript.txt",
        caption="📋 Полная транскрипция"
    )
    os.unlink(tmp_path)


def split_text(text: str, max_len: int) -> list:
    parts = []
    while len(text) > max_len:
        split_at = text.rfind('\n', 0, max_len)
        if split_at == -1:
            split_at = max_len
        parts.append(text[:split_at])
        text = text[split_at:].lstrip('\n')
    if text:
        parts.append(text)
    return parts


def main():
    import asyncio
    try:
        asyncio.get_event_loop()
    except RuntimeError:
        asyncio.set_event_loop(asyncio.new_event_loop())
    
    if not BOT_TOKEN:
        raise ValueError("TELEGRAM_BOT_TOKEN not set in .env")

    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("transcript", get_transcript))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_url))
    app.add_handler(MessageHandler(filters.VIDEO | filters.AUDIO | filters.Document.ALL, handle_video_file))

    logger.info("Video Summary Bot started!")
    import asyncio
    asyncio.run(app.run_polling(allowed_updates=Update.ALL_TYPES))


if __name__ == "__main__":
    main()
