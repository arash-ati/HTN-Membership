"""ساخت Dispatcher و اجرای ربات."""
from __future__ import annotations

import asyncio
import contextlib
import logging
from urllib.parse import urlsplit

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramAPIError, TelegramNetworkError, TelegramUnauthorizedError
from aiogram.fsm.storage.memory import SimpleEventIsolation
from aiogram.types import BotCommand, BotCommandScopeChat, BotCommandScopeDefault

from . import scheduler
from .config import ConfigError, Settings
from .database import Database
from .handlers import get_routers, users

logger = logging.getLogger(__name__)

CONNECTION_TIMEOUT_SECONDS = 20


def _safe_proxy(url: str) -> str:
    """آدرس پروکسی بدون نام‌کاربری و رمز (برای لاگ امن)."""
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.hostname}:{parts.port}"


def build_dispatcher(settings: Settings, db: Database) -> Dispatcher:
    # settings و db به‌صورت خودکار (Dependency Injection) به هندلرها داده می‌شوند
    dp = Dispatcher(settings=settings, db=db, users_searches={}, events_isolation=SimpleEventIsolation())
    dp.message.outer_middleware(users.track_private_user)
    dp.callback_query.outer_middleware(users.track_private_user)
    dp.include_routers(*get_routers())
    return dp


def build_bot(settings: Settings) -> Bot:
    if settings.proxy_url:
        logger.info("استفاده از پروکسی: %s", _safe_proxy(settings.proxy_url))
    else:
        logger.info("پروکسی تنظیم نشده؛ اتصال مستقیم. (اگر به تلگرام وصل نشد، PROXY_URL را در .env بگذار)")
    return Bot(
        token=settings.bot_token,
        session=AiohttpSession(proxy=settings.proxy_url),
        default=DefaultBotProperties(parse_mode=ParseMode.HTML, link_preview_is_disabled=True),
    )


async def _check_connection(bot: Bot) -> None:
    """اتصال و توکن را زودتر و با پیام روشن بررسی می‌کند (به‌جای گیر کردن بی‌صدا)."""
    try:
        me = await asyncio.wait_for(bot.get_me(), timeout=CONNECTION_TIMEOUT_SECONDS)
    except TelegramUnauthorizedError:
        raise SystemExit("❌ توکن ربات اشتباه است (BOT_TOKEN در .env).") from None
    except (TelegramNetworkError, asyncio.TimeoutError):
        raise SystemExit(
            "❌ اتصال به تلگرام برقرار نشد.\n"
            "   اگر VPN یا پروکسی داری، PROXY_URL را در .env تنظیم کن، مثلاً:\n"
            "   PROXY_URL=socks5://127.0.0.1:10808"
        ) from None
    logger.info("متصل شد: @%s", me.username)


START_COMMAND = BotCommand(command="start", description="🏠 منوی اصلی")


async def _setup_commands(bot: Bot, settings: Settings) -> None:
    """در منوی تلگرام فقط /start می‌ماند؛ بقیه‌ی کارها با دکمه‌های شیشه‌ای انجام می‌شود."""
    await bot.set_my_commands([START_COMMAND], scope=BotCommandScopeDefault())
    for admin_id in settings.admin_ids:
        # دستورهای اختصاصی نسخه‌های قبلی را پاک می‌کنیم (اگر ادمین هنوز ربات را شروع نکرده، خطا مهم نیست)
        with contextlib.suppress(TelegramAPIError):
            await bot.delete_my_commands(scope=BotCommandScopeChat(chat_id=admin_id))


async def main(settings: Settings) -> None:
    db = Database(settings.db_path)
    await db.init()

    bot = build_bot(settings)
    dp = build_dispatcher(settings, db)
    background: list[asyncio.Task[None]] = []
    try:
        await _check_connection(bot)
        with contextlib.suppress(TelegramAPIError):
            await _setup_commands(bot, settings)
        await scheduler.recover_interrupted(bot, db)
        background = [
            asyncio.create_task(scheduler.broadcast_loop(bot, db), name="broadcast-scheduler"),
            asyncio.create_task(scheduler.reminder_loop(bot, db, settings), name="pending-reminders"),
        ]
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        for task in background:
            task.cancel()
        await asyncio.gather(*background, return_exceptions=True)
        await bot.session.close()


def run() -> None:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s | %(levelname)s | %(name)s | %(message)s"
    )
    try:
        settings = Settings.from_env()
    except ConfigError as error:
        raise SystemExit(f"❌ {error}") from error
    asyncio.run(main(settings))
