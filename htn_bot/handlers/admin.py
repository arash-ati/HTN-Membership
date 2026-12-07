"""بررسی درخواست‌ها و دستورهای ادمین."""
from __future__ import annotations

import logging
import time
from dataclasses import replace

from aiogram import Bot, F, Router
from aiogram.enums import ChatType
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message

from .. import callbacks, keyboards, options, texts
from ..callbacks import ReviewCb
from ..config import Settings
from ..database import Database
from ..menu import main_menu
from ..messaging import try_send
from ..models import Application, Status
from ..states import AdminInput
from .common import NOT_COMMAND, ask_for_text, read_text, remove_prompt_buttons
from .filters import IsAdmin

logger = logging.getLogger(__name__)


router = Router(name="admin")
router.message.filter(F.chat.type == ChatType.PRIVATE, IsAdmin())
router.callback_query.filter(F.message.chat.type == ChatType.PRIVATE, IsAdmin())


async def _show_review_result(message: Message, app: Application, reviewer: str,
                              db: Database, *, delivered: bool) -> None:
    rows = [
        [button for button in row if not (button.callback_data or "").startswith("review:")]
        for row in (message.reply_markup.inline_keyboard if message.reply_markup else [])
    ]
    remaining = [row for row in rows if row]
    markup = InlineKeyboardMarkup(inline_keyboard=remaining) if remaining else None
    card = texts.render_detail(app, await db.get_contact(app.user_id), show_reason=True)
    verdict = texts.verdict(app.status is Status.APPROVED, reviewer)
    warning = "" if delivered else f"\n{texts.ADMIN_DELIVERY_FAILED}"
    try:
        await message.edit_text(f"{card}\n\n{verdict}{warning}", reply_markup=markup)
    except TelegramAPIError:
        logger.info("ویرایش کارت درخواست %s ممکن نشد", app.id)


@router.callback_query(ReviewCb.filter(F.action == callbacks.APPROVE))
async def on_approve(callback: CallbackQuery, callback_data: ReviewCb,
                     bot: Bot, db: Database, settings: Settings) -> None:
    message = callback.message
    if not isinstance(message, Message):
        await callback.answer(texts.STALE_BUTTON)
        return
    application = await db.get_application(callback_data.app_id)
    if application is None:
        await callback.answer(texts.ADMIN_NOT_FOUND, show_alert=True)
        return
    reviewer = callback.from_user
    if not await db.transition(application.id, Status.PENDING, Status.APPROVED, actor_id=reviewer.id):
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
        await db.transition(application.id, Status.APPROVED, Status.PENDING, actor_id=reviewer.id)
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

    await _show_review_result(
        message, replace(application, status=Status.APPROVED), reviewer.full_name, db, delivered=delivered,
    )
    await callback.answer(texts.ADMIN_APPROVED_TOAST)


@router.callback_query(ReviewCb.filter(F.action == callbacks.REJECT))
async def on_reject(callback: CallbackQuery, callback_data: ReviewCb,
                    state: FSMContext, db: Database) -> None:
    message = callback.message
    if not isinstance(message, Message):
        await callback.answer(texts.STALE_BUTTON)
        return
    application = await db.get_application(callback_data.app_id)
    if application is None:
        await callback.answer(texts.ADMIN_NOT_FOUND, show_alert=True)
        return
    if application.status is not Status.PENDING:
        await callback.answer(texts.ADMIN_ALREADY_REVIEWED, show_alert=True)
        return
    await callback.answer()
    await ask_for_text(
        message, state, AdminInput.rejection_reason,
        texts.ask_rejection_reason(application.id, options.MAX_LENGTH["rejection_reason"]),
        app_id=application.id, review_message=message,
    )


@router.message(AdminInput.rejection_reason, NOT_COMMAND)
async def on_rejection_reason(message: Message, state: FSMContext,
                              bot: Bot, db: Database, settings: Settings) -> None:
    reason = await read_text(message, options.MAX_LENGTH["rejection_reason"])
    reviewer = message.from_user
    if reason is None or reviewer is None:
        return
    data = await state.get_data()
    application = await db.get_application(data["app_id"])
    changed = application is not None and await db.transition(
        application.id, Status.PENDING, Status.REJECTED, actor_id=reviewer.id, rejection_reason=reason,
    )
    await remove_prompt_buttons(bot, message.chat.id, state)
    await state.clear()
    if application is None:
        await message.answer(texts.ADMIN_NOT_FOUND)
        return
    if not changed:
        await message.answer(texts.ADMIN_ALREADY_REVIEWED)
        return

    rejected = replace(application, status=Status.REJECTED, rejection_reason=reason)
    delivered = await try_send(
        bot, application.user_id, texts.rejected(rejected),
        reply_markup=await main_menu(db, settings, application.user_id),
    )
    await _show_review_result(data["review_message"], rejected, reviewer.full_name, db, delivered=delivered)
    result = texts.ADMIN_REJECTED_TOAST
    if not delivered:
        result = f"{result}\n{texts.ADMIN_DELIVERY_FAILED}"
    await message.answer(result)


@router.message(Command("contact"))
async def on_contact_lookup(message: Message, command: CommandObject, db: Database) -> None:
    arg = (command.args or "").strip()
    if not arg.isdigit():
        await message.answer(texts.ADMIN_CONTACT_USAGE)
        return
    phone = await db.get_contact(int(arg))
    await message.answer(f"☎️ <code>{phone}</code>" if phone else texts.ADMIN_CONTACT_NOT_FOUND)
