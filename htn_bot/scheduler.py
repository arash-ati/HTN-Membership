"""کارهای پس‌زمینه: یادآوری درخواست‌های معطل و ارسال پیام‌های همگانی زمان‌بندی‌شده."""
from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime

from aiogram import Bot

from . import audience, keyboards, options, texts
from .broadcasting import deliver
from .callbacks import BcCb
from .config import Settings
from .database import Database
from .dates import IRAN_TZ
from .messaging import try_send
from .models import BroadcastStatus, ScheduledBroadcast

logger = logging.getLogger(__name__)

HOUR = 3600


def _filter_of(broadcast: ScheduledBroadcast) -> BcCb:
    known = {key: value for key, value in broadcast.filters.items() if key in BcCb.model_fields}
    return BcCb(**known)


def _in_reminder_window(now: int) -> bool:
    hour = datetime.fromtimestamp(now, IRAN_TZ).hour
    return options.REMINDER_HOUR_FROM <= hour < options.REMINDER_HOUR_TO


# ---------- یادآوری درخواست‌های معطل ----------
async def send_due_reminders(bot: Bot, db: Database, settings: Settings, *, now: int | None = None) -> int:
    """یک پیام خلاصه (نه یک پیام برای هر درخواست) به ادمین‌ها می‌فرستد. خروجی: تعداد درخواست‌های یادآوری‌شده."""
    if settings.reminder_after_hours <= 0:
        return 0
    current = int(time.time()) if now is None else now
    if not _in_reminder_window(current):
        return 0

    repeat = settings.reminder_repeat_hours
    due = await db.due_for_reminder(
        created_before=current - settings.reminder_after_hours * HOUR,
        repeat_before=current - repeat * HOUR if repeat > 0 else None,
    )
    if not due:
        return 0

    text = texts.render_pending_reminder(
        due, now=current, after_hours=settings.reminder_after_hours, max_listed=options.REMINDER_MAX_LISTED)
    markup = keyboards.reminder_keyboard(due[:options.REMINDER_MAX_LISTED])
    delivered = [await try_send(bot, admin_id, text, reply_markup=markup) for admin_id in settings.admin_ids]
    if not any(delivered):  # هیچ ادمینی پیام را نگرفت؛ دور بعد دوباره تلاش می‌شود
        return 0
    await db.mark_reminded([app.id for app in due], current)
    return len(due)


async def reminder_loop(bot: Bot, db: Database, settings: Settings) -> None:
    if settings.reminder_after_hours <= 0:
        logger.info("یادآوری درخواست‌های معطل خاموش است (REMINDER_AFTER_HOURS=0).")
        return
    while True:
        try:
            await send_due_reminders(bot, db, settings)
        except asyncio.CancelledError:
            raise
        except Exception:  # یک خطای موقت نباید حلقه را بکشد
            logger.exception("یادآوری درخواست‌های معطل با خطا روبه‌رو شد")
        await asyncio.sleep(options.REMINDER_CHECK_SECONDS)


# ---------- پیام همگانی زمان‌بندی‌شده ----------
async def _run_broadcast(bot: Bot, db: Database, broadcast: ScheduledBroadcast, now: int) -> None:
    if not await db.transition_broadcast(broadcast.id, BroadcastStatus.PENDING, BroadcastStatus.SENDING):
        return  # همزمان لغو شد یا نمونه‌ی دیگری آن را برداشت

    if now - broadcast.send_at > options.BROADCAST_MAX_LATE_SECONDS:
        if await db.finish_broadcast(broadcast.id, BroadcastStatus.MISSED, actor_id=broadcast.created_by):
            await try_send(bot, broadcast.created_by, texts.broadcast_missed(broadcast))
        return

    flt = _filter_of(broadcast)
    recipients = await db.member_user_ids(audience.build_filter(
        place=flt.place, degree=flt.degree, level=flt.level, resident=flt.resident))
    sent, failed = await deliver(bot, recipients, broadcast.source_chat_id, broadcast.source_message_id)
    if await db.finish_broadcast(broadcast.id, BroadcastStatus.SENT, sent, failed, actor_id=broadcast.created_by):
        logger.info("پیام همگانی زمان‌بندی‌شده #%s: %d موفق، %d ناموفق", broadcast.id, sent, failed)
        await try_send(bot, broadcast.created_by, texts.scheduled_broadcast_report(broadcast.id, sent, failed))


async def run_due_broadcasts(bot: Bot, db: Database, *, now: int | None = None) -> int:
    current = int(time.time()) if now is None else now
    due = await db.due_broadcasts(current)
    for broadcast in due:
        await _run_broadcast(bot, db, broadcast, current)
    return len(due)


async def broadcast_loop(bot: Bot, db: Database) -> None:
    while True:
        try:
            await run_due_broadcasts(bot, db)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("ارسال پیام همگانی زمان‌بندی‌شده با خطا روبه‌رو شد")
        await asyncio.sleep(options.BROADCAST_CHECK_SECONDS)


async def recover_interrupted(bot: Bot, db: Database) -> None:
    """ارسال‌هایی که با خاموش‌شدن ربات نیمه‌کاره ماندند را اعلام می‌کند (برای جلوگیری از ارسال تکراری، دوباره اجرا نمی‌شوند)."""
    for broadcast in await db.fail_interrupted_broadcasts():
        await try_send(bot, broadcast.created_by, texts.broadcast_interrupted(broadcast))
