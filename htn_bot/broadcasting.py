"""ارسال پیام همگانی به فهرستی از کاربران (مشترک بین ارسال فوری و زمان‌بندی‌شده)."""
from __future__ import annotations

import asyncio
import logging

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError, TelegramRetryAfter

logger = logging.getLogger(__name__)

SEND_DELAY_SECONDS = 0.05  # حدود ۲۰ پیام در ثانیه؛ زیر سقف ۳۰ پیام در ثانیه‌ی تلگرام


async def _copy(bot: Bot, user_id: int, from_chat_id: int, message_id: int) -> bool:
    for attempt in range(2):
        try:
            await bot.copy_message(chat_id=user_id, from_chat_id=from_chat_id, message_id=message_id)
            return True
        except TelegramRetryAfter as error:
            if attempt == 1:
                return False
            await asyncio.sleep(error.retry_after)
        except TelegramAPIError:  # کاربر ربات را بسته/مسدود کرده یا پیام اصلی حذف شده است
            logger.info("ارسال پیام همگانی به %s ناموفق بود", user_id)
            return False
    return False


async def deliver(bot: Bot, recipients: list[int], from_chat_id: int, message_id: int) -> tuple[int, int]:
    """پیام را با copy_message (بدون برچسب فوروارد، با حفظ قالب و فایل‌ها) می‌فرستد. خروجی: (موفق، ناموفق)."""
    sent = failed = 0
    for user_id in recipients:
        if await _copy(bot, user_id, from_chat_id, message_id):
            sent += 1
        else:
            failed += 1
        await asyncio.sleep(SEND_DELAY_SECONDS)
    return sent, failed
