"""ارسال امن پیام؛ خطای تلگرام هیچ‌وقت جریان اصلی را نمی‌شکند."""
from __future__ import annotations

import asyncio
import logging
from collections.abc import Iterable
from typing import Any

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError

logger = logging.getLogger(__name__)


async def try_send(bot: Bot, chat_id: int, text: str, **kwargs: Any) -> bool:
    """پیام را می‌فرستد و موفقیت را برمی‌گرداند (خطا فقط لاگ می‌شود)."""
    try:
        await bot.send_message(chat_id, text, **kwargs)
    except TelegramAPIError:
        logger.exception("ارسال پیام به %s ناموفق بود", chat_id)
        return False
    return True


async def notify_admins(bot: Bot, admin_ids: Iterable[int], text: str, **kwargs: Any) -> None:
    await asyncio.gather(*(try_send(bot, admin_id, text, **kwargs) for admin_id in admin_ids))
