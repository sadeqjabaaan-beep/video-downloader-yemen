
import os
import asyncio
import logging
import tempfile
import hmac
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlparse

import uvicorn
import yt_dlp

from fastapi import FastAPI, Request, HTTPException
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.constants import ChatAction
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    CallbackQueryHandler,
    filters,
)

logging.basicConfig(
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    level=logging.INFO,
)

log = logging.getLogger("vdy")

TOKEN = os.environ["BOT_TOKEN"]
WEBHOOK_SECRET = os.environ["WEBHOOK_SECRET"]
RENDER_EXTERNAL_URL = os.environ["RENDER_EXTERNAL_URL"].rstrip("/")

MAX_FILE_MB = int(os.getenv("MAX_FILE_MB", "45"))
MAX_FILE_BYTES = MAX_FILE_MB * 1024 * 1024

WEBHOOK_PATH = "/telegram-webhook"

CHANNEL_USERNAME = "@VideoDownloaderYemen"
CHANNEL_URL = "https://t.me/VideoDownloaderYemen"

ALLOWED_DOMAINS = (
    "facebook.com",
    "fb.watch",
    "tiktok.com",
    "instagram.com",
    "youtube.com",
    "youtu.be",
    "x.com",
    "twitter.com",
    "t.co",
)


def valid_url(url: str) -> bool:
    try:
        parsed = urlparse(url.strip())

        if parsed.scheme not in ("http", "https"):
            return False

        host = (parsed.hostname or "").lower()

        return any(
            host == domain or host.endswith("." + domain)
            for domain in ALLOWED_DOMAINS
        )

    except Exception:
        return False


async def is_subscribed(
    context: ContextTypes.DEFAULT_TYPE,
    user_id: int,
) -> bool:
    try:
        member = await context.bot.get_chat_member(
            chat_id=CHANNEL_USERNAME,
            user_id=user_id,
        )

        return member.status in (
            "member",
            "administrator",
            "creator",
        )

    except Exception:
        log.exception("Could not verify channel membership")
        return False


async def require_subscription(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> bool:
    user = update.effective_user
    message = update.effective_message

    if not user or not message:
        return False

    if await is_subscribed(context, user.id):
        return True

    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "📢 اشترك في القناة",
                url=CHANNEL_URL,
            )
        ],
        [
            InlineKeyboardButton(
                "✅ تحقّق من الاشتراك",
                callback_data="check_subscription",
            )
        ],
    ])

    await message.reply_text(
        "لاستخدام Video Downloader Yemen يجب الاشتراك "
        "في قناتنا أولاً.\n"
        "اشترك في القناة ثم اضغط «تحقّق من الاشتراك».",
        reply_markup=keyboard,
    )

    return False


async def subscription_callback(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    query = update.callback_query
    await query.answer()

    if await is_subscribed(context, query.from_user.id):
        await query.edit_message_text(
            "✅ تم التحقق من اشتراكك.\n"
            "أرسل رابط الفيديو الآن، أو أرسل /mp3 ثم الرابط "
            "لاستخراج الصوت."
        )
    else:
        keyboard = InlineKeyboardMarkup([
            [
                InlineKeyboardButton(
                    "📢 اشترك في القناة",
                    url=CHANNEL_URL,
                )
            ],
            [
                InlineKeyboardButton(
                    "🔄 إعادة التحقق",
                    callback_data="check_subscription",
                )
            ],
        ])

        await query.edit_message_text(
            "لم يظهر اشتراكك بعد. اشترك في القناة أولاً "
            "ثم أعد التحقق.",
            reply_markup=keyboard,
        )


async def start(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    if not await require_subscription(update, context):
        return

    await update.effective_message.reply_text(
        "أهلاً بك في Video Downloader Yemen 🎬\n\n"
        "أرسل رابط فيديو عام من:\n"
        "Facebook أو TikTok أو Instagram أو YouTube أو X.\n\n"
        "لاستخراج الصوت أرسل:\n"
        "/mp3 ثم الرابط.\n\n"
        "استخدم فقط المحتوى الذي تملك حق تنزيله."
    )


async def help_cmd(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    if not await require_subscription(update, context):
        return

    await update.effective_message.reply_text(
        "أرسل رابط فيديو عام من Facebook أو TikTok "
        "أو Instagram أو YouTube أو X.\n\n"
        "لاستخراج الصوت:\n"
        "/mp3 ثم الرابط."
    )


async def download_and_send(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    audio=False,
):
    if not await require_subscription(update, context):
        return

    message = update.effective_message

    if audio:
        url = " ".join(context.args).strip()
    else:
        url = (message.text or "").strip()

    if not valid_url(url):
        await message.reply_text(
            "أرسل رابطاً صحيحاً من Facebook أو TikTok "
            "أو Instagram أو YouTube أو X (Twitter)."
        )
        return

    status_message = await message.reply_text(
        "⏳ جارٍ فحص الرابط وتجهيز الملف..."
    )

    await context.bot.send_chat_action(
        chat_id=update.effective_chat.id,
        action=ChatAction.UPLOAD_DOCUMENT,
    )

    with tempfile.TemporaryDirectory() as tmp:
        output = str(Path(tmp) / "%(title).80s.%(ext)s")

        opts = {
            "outtmpl": output,
            "noplaylist": True,
            "quiet": True,
            "no_warnings": True,
            "restrictfilenames": True,
            "max_filesize": MAX_FILE_BYTES,
            "socket_timeout": 30,
            "retries": 2,
            "fragment_retries": 2,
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
                "format": (
                    f"best[ext=mp4][filesize<{MAX_FILE_MB}M]"
                    f"/best[filesize<{MAX_FILE_MB}M]/best"
                ),
                "merge_output_format": "mp4",
            })

        try:
            def run_download():
                with yt_dlp.YoutubeDL(opts) as ydl:
                    ydl.download([url])

            await asyncio.to_thread(run_download)

            candidates = [
                p for p in Path(tmp).iterdir()
                if p.is_file()
            ]

            if not candidates:
                await status_message.edit_text(
                    "لم أتمكن من استخراج الملف. "
                    "قد يكون الرابط خاصاً أو غير مدعوم."
                )
                return

            file_path = max(
                candidates,
                key=lambda p: p.stat().st_size,
            )

            if file_path.stat().st_size > MAX_FILE_BYTES:
                await status_message.edit_text(
                    f"حجم الملف أكبر من الحد ({MAX_FILE_MB} MB). "
                    "جرّب فيديو أقصر."
                )
                return

            await status_message.delete()

            with file_path.open("rb") as f:
                if audio:
                    await message.reply_audio(
                        audio=f,
                        filename=file_path.name,
                        caption="تم استخراج الصوت 🎵",
                    )
                else:
                    await message.reply_video(
                        video=f,
                        filename=file_path.name,
                        caption="تم تجهيز الفيديو 🎬",
                    )

        except Exception:
            log.exception("Download failed")

            try:
                await status_message.edit_text(
                    "تعذر تحميل هذا الرابط.\n"
                    "قد يكون المحتوى خاصاً أو يتطلب تسجيل دخول، "
                    "أو أن المنصة تمنع التنزيل، أو أن الملف "
                    "تجاوز حد الحجم.\n"
                    "جرّب رابطاً عاماً آخر."
                )
            except Exception:
                await message.reply_text(
                    "تعذر تحميل الرابط. جرّب رابطاً عاماً آخر."
                )


async def video_handler(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    await download_and_send(
        update,
        context,
        audio=False,
    )


async def mp3_handler(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    await download_and_send(
        update,
        context,
        audio=True,
    )


bot_app = Application.builder().token(TOKEN).build()

bot_app.add_handler(CommandHandler("start", start))

bot_app.add_handler(
    CallbackQueryHandler(
        subscription_callback,
        pattern="^check_subscription$",
    )
)

bot_app.add_handler(CommandHandler("help", help_cmd))
bot_app.add_handler(CommandHandler("mp3", mp3_handler))

bot_app.add_handler(
    MessageHandler(
        filters.TEXT & ~filters.COMMAND,
        video_handler,
    )
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await bot_app.initialize()
    await bot_app.start()

    webhook_url = RENDER_EXTERNAL_URL + WEBHOOK_PATH

    await bot_app.bot.set_webhook(
        url=webhook_url,
        secret_token=WEBHOOK_SECRET,
        drop_pending_updates=True,
    )

    log.info("Webhook configured: %s", webhook_url)

    try:
        yield

    finally:
        await bot_app.bot.delete_webhook()
        await bot_app.stop()
        await bot_app.shutdown()


api = FastAPI(
    title="Video Downloader Yemen",
    lifespan=lifespan,
)


@api.get("/")
async def root():
    return {
        "service": "Video Downloader Yemen",
        "status": "running",
    }


@api.get("/health")
async def health():
    return {"ok": True}


@api.post(WEBHOOK_PATH)
async def telegram_webhook(request: Request):
    supplied = request.headers.get(
        "X-Telegram-Bot-Api-Secret-Token",
        "",
    )

    if not hmac.compare_digest(
        supplied,
        WEBHOOK_SECRET,
    ):
        raise HTTPException(
            status_code=403,
            detail="forbidden",
        )

    try:
        payload = await request.json()
        update = Update.de_json(payload, bot_app.bot)
        await bot_app.process_update(update)

    except Exception:
        log.exception("Webhook update failed")
        raise HTTPException(
            status_code=400,
            detail="bad update",
        )

    return {"ok": True}


if __name__ == "__main__":
    port = int(os.getenv("PORT", "10000"))

    uvicorn.run(
        "bot:api",
        host="0.0.0.0",
        port=port,
        log_level="info",
    )
