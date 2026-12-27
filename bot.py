import os
import asyncio
import logging
import tempfile
from pathlib import Path
from urllib.parse import urlparse

from telegram import Update
from telegram.constants import ChatAction
from telegram.ext import Application, CommandHandler, MessageHandler, ContextTypes, filters
import yt_dlp

logging.basicConfig(
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    level=logging.INFO
)
log = logging.getLogger("vdy")

TOKEN = os.environ["BOT_TOKEN"]
ADMIN_ID = int(os.environ["ADMIN_ID"])
MAX_FILE_MB = int(os.getenv("MAX_FILE_MB", "45"))
MAX_FILE_BYTES = MAX_FILE_MB * 1024 * 1024

ALLOWED_DOMAINS = (
    "facebook.com", "fb.watch", "tiktok.com", "vm.tiktok.com",
    "instagram.com", "youtube.com", "youtu.be"
)

def valid_url(url: str) -> bool:
    try:
        host = (urlparse(url).hostname or "").lower()
        return any(host == d or host.endswith("." + d) for d in ALLOWED_DOMAINS)
    except Exception:
        return False

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if user.id != ADMIN_ID:
        await update.message.reply_text("هذا البوت قيد التجربة الخاصة حالياً.")
        return
    await update.message.reply_text(
        "أهلاً بك في Video Downloader Yemen 🎬\n"
        "أرسل رابط فيديو عام من Facebook أو TikTok أو Instagram أو YouTube.\n"
        "للاستخراج الصوتي أرسل /mp3 ثم الرابط.\n"
        "استخدم فقط المحتوى الذي تملك حق تنزيله."
    )

async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        await update.message.reply_text("البوت قيد التجربة الخاصة.")
        return
    await update.message.reply_text("أرسل رابطاً عاماً. للصوت: /mp3 ثم الرابط.")

async def download_and_send(update: Update, context: ContextTypes.DEFAULT_TYPE, audio=False):
    user = update.effective_user
    if user.id != ADMIN_ID:
        await update.message.reply_text("هذا البوت قيد التجربة الخاصة حالياً.")
        return

    url = " ".join(context.args) if audio and context.args else update.message.text.strip()
    if not valid_url(url):
        await update.message.reply_text("أرسل رابطاً صحيحاً من Facebook أو TikTok أو Instagram أو YouTube.")
        return

    await update.message.reply_text("⏳ جارٍ فحص الرابط وتجهيز الملف...")
    await context.bot.send_chat_action(chat_id=update.effective_chat.id, action=ChatAction.UPLOAD_DOCUMENT)

    with tempfile.TemporaryDirectory() as tmp:
        output = str(Path(tmp) / "%(title).80s.%(ext)s")
        opts = {
            "outtmpl": output,
            "noplaylist": True,
            "quiet": True,
            "no_warnings": True,
            "restrictfilenames": True,
            "max_filesize": MAX_FILE_BYTES,
            "socket_timeout": 25,
            "retries": 2,
        }
        if audio:
            opts.update({
                "format": "bestaudio/best",
                "postprocessors": [{
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": "mp3",
                    "preferredquality": "192",
                }],
            })
        else:
            opts.update({
                "format": "best[ext=mp4][filesize<45M]/best[filesize<45M]/best",
                "merge_output_format": "mp4",
            })

        try:
            def run_download():
                with yt_dlp.YoutubeDL(opts) as ydl:
                    ydl.download([url])
            await asyncio.to_thread(run_download)

            candidates = [p for p in Path(tmp).iterdir() if p.is_file()]
            if not candidates:
                await update.message.reply_text("لم أتمكن من استخراج الملف. قد يكون الرابط خاصاً أو غير مدعوم.")
                return

            file_path = max(candidates, key=lambda p: p.stat().st_size)
            if file_path.stat().st_size > MAX_FILE_BYTES:
                await update.message.reply_text(
                    f"حجم الملف أكبر من الحد التجريبي ({MAX_FILE_MB} MB). جرّب فيديو أقصر."
                )
                return

            with file_path.open("rb") as f:
                if audio:
                    await update.message.reply_audio(audio=f, filename=file_path.name, caption="تم استخراج الصوت 🎵")
                else:
                    await update.message.reply_video(video=f, filename=file_path.name, caption="تم تجهيز الفيديو 🎬")
        except Exception as exc:
            log.exception("Download failed")
            await update.message.reply_text(
                "تعذر تحميل هذا الرابط. قد يكون المحتوى خاصاً، أو يتطلب تسجيل دخول، "
                "أو غير متاح للتنزيل، أو تجاوز حد الحجم."
            )

async def video_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await download_and_send(update, context, audio=False)

async def mp3_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await download_and_send(update, context, audio=True)

def main():
    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("mp3", mp3_handler))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, video_handler))
    log.info("Video Downloader Yemen bot starting")
    app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()
