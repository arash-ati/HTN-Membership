"""بررسی درخواست‌ها و دستورهای ادمین."""
from __future__ import annotations

import logging
import time

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command, CommandObject
from aiogram.types import CallbackQuery, Message

from .. import callbacks, keyboards, texts
from ..callbacks import ReviewCb
from ..config import Settings
from ..database import Database
from ..menu import main_menu
from ..messaging import try_send
from ..models import Status
from .filters import IsAdmin

logger = logging.getLogger(__name__)


router = Router(name="admin")
router.message.filter(IsAdmin())
router.callback_query.filter(IsAdmin())


async def _append_verdict(callback: CallbackQuery, approved: bool, note: str = "") -> None:
    """نتیجه را به پیام درخواست اضافه می‌کند و دکمه‌ها را برمی‌دارد."""
    message = callback.message
    if not isinstance(message, Message):
        return
    verdict = texts.verdict(approved, callback.from_user.full_name)
    await message.edit_text(f"{message.html_text}\n\n{verdict}{note}", reply_markup=None)


@router.callback_query(ReviewCb.filter(F.action == callbacks.APPROVE))
async def on_approve(callback: CallbackQuery, callback_data: ReviewCb,
                     bot: Bot, db: Database, settings: Settings) -> None:
    application = await db.get_application(callback_data.app_id)
    if application is None:
        await callback.answer(texts.ADMIN_NOT_FOUND, show_alert=True)
        return
    if not await db.transition(application.id, Status.PENDING, Status.APPROVED):
        await callback.answer(texts.ADMIN_ALREADY_REVIEWED, show_alert=True)
        return

    try:
        invite = await bot.create_chat_invite_link(
            chat_id=settings.group_id,
            member_limit=1,
            expire_date=int(time.time()) + settings.invite_expire_seconds,
            name=f"membership-{application.id}",
        )
    except TelegramAPIError:
        logger.exception("ساخت لینک دعوت برای درخواست %s ناموفق بود", application.id)
        await db.transition(application.id, Status.APPROVED, Status.PENDING)  # برگشت برای تلاش مجدد
        await callback.answer(texts.ADMIN_INVITE_FAILED, show_alert=True)
        return

    delivered = await try_send(
        bot, application.user_id, texts.approved(invite.invite_link, settings.invite_expire_days),
        reply_markup=await main_menu(db, settings, application.user_id),
    )
    if delivered:
        await try_send(
            bot, application.user_id, texts.CONTACT_REQUEST,
            reply_markup=keyboards.contact_request_keyboard(),
        )

    note = "" if delivered else f"\n{texts.ADMIN_DELIVERY_FAILED}"
    await _append_verdict(callback, approved=True, note=note)
    await callback.answer(texts.ADMIN_APPROVED_TOAST)


@router.callback_query(ReviewCb.filter(F.action == callbacks.REJECT))
async def on_reject(callback: CallbackQuery, callback_data: ReviewCb,
                    bot: Bot, db: Database, settings: Settings) -> None:
    application = await db.get_application(callback_data.app_id)
    if application is None:
        await callback.answer(texts.ADMIN_NOT_FOUND, show_alert=True)
        return
    if not await db.transition(application.id, Status.PENDING, Status.REJECTED):
        await callback.answer(texts.ADMIN_ALREADY_REVIEWED, show_alert=True)
        return

    delivered = await try_send(
        bot, application.user_id, texts.REJECTED,
        reply_markup=await main_menu(db, settings, application.user_id),
    )
    note = "" if delivered else f"\n{texts.ADMIN_DELIVERY_FAILED}"
    await _append_verdict(callback, approved=False, note=note)
    await callback.answer(texts.ADMIN_REJECTED_TOAST)


@router.message(Command("contact"))
async def on_contact_lookup(message: Message, command: CommandObject, db: Database) -> None:
    arg = (command.args or "").strip()
    if not arg.isdigit():
        await message.answer(texts.ADMIN_CONTACT_USAGE)
        return
    phone = await db.get_contact(int(arg))
    await message.answer(f"☎️ <code>{phone}</code>" if phone else texts.ADMIN_CONTACT_NOT_FOUND)
