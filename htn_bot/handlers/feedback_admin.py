"""اقدام ادمین روی پیشنهادها: «بررسی شد» و «پاسخ به کاربر»."""
from __future__ import annotations

import dataclasses

from aiogram import Bot, F, Router
from aiogram.enums import ChatType
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message

from .. import callbacks, keyboards, options, texts
from ..callbacks import FbActionCb
from ..config import Settings
from ..database import Database
from ..menu import main_menu
from ..messaging import try_send
from ..models import AuditAction, FeedbackStatus
from ..states import AdminReply
from .common import TEXT
from .filters import IsAdmin

router = Router(name="feedback_admin")
router.message.filter(F.chat.type == ChatType.PRIVATE, IsAdmin())
router.callback_query.filter(F.message.chat.type == ChatType.PRIVATE, IsAdmin())


def _without_done_button(markup: InlineKeyboardMarkup | None, feedback_id: int) -> InlineKeyboardMarkup:
    """همان کیبورد قبلی (مثلاً با دکمه‌ی بازگشت) را بدون دکمه‌ی «بررسی شد» برمی‌گرداند."""
    done_data = FbActionCb(action=callbacks.FB_DONE, feedback_id=feedback_id).pack()
    rows = [
        [button for button in row if button.callback_data != done_data]
        for row in (markup.inline_keyboard if markup else [])
    ]
    return InlineKeyboardMarkup(inline_keyboard=[row for row in rows if row])


@router.callback_query(FbActionCb.filter(F.action == callbacks.FB_DONE))
async def on_done(callback: CallbackQuery, callback_data: FbActionCb, db: Database) -> None:
    feedback = await db.get_feedback(callback_data.feedback_id)
    if feedback is None:
        await callback.answer(texts.FB_NOT_FOUND, show_alert=True)
        return
    if not await db.transition_feedback(
        feedback.id, FeedbackStatus.NEW, FeedbackStatus.DONE, actor_id=callback.from_user.id,
    ):
        await callback.answer(texts.FB_ALREADY_DONE, show_alert=True)
        return

    message = callback.message
    if isinstance(message, Message):
        refreshed = dataclasses.replace(feedback, status=FeedbackStatus.DONE)
        await message.edit_text(
            texts.render_feedback(refreshed),
            reply_markup=_without_done_button(message.reply_markup, feedback.id),
        )
    await callback.answer(texts.FB_MARKED_DONE_TOAST)


@router.callback_query(FbActionCb.filter(F.action == callbacks.FB_REPLY))
async def on_reply(callback: CallbackQuery, callback_data: FbActionCb,
                   state: FSMContext, db: Database) -> None:
    feedback = await db.get_feedback(callback_data.feedback_id)
    if feedback is None:
        await callback.answer(texts.FB_NOT_FOUND, show_alert=True)
        return
    await callback.answer()
    if not isinstance(callback.message, Message):
        return
    await state.clear()
    await state.set_state(AdminReply.text)
    await state.update_data(reply_feedback_id=feedback.id)
    await callback.message.answer(texts.FB_REPLY_PROMPT, reply_markup=keyboards.cancel_keyboard())


@router.message(AdminReply.text, TEXT)
async def on_reply_text(message: Message, state: FSMContext, db: Database, settings: Settings,
                        bot: Bot) -> None:
    reply = (message.text or "").strip()
    limit = options.MAX_LENGTH["reply"]
    if len(reply) > limit:
        await message.answer(texts.too_long(limit))
        return

    data = await state.get_data()
    await state.clear()
    feedback = await db.get_feedback(data.get("reply_feedback_id", 0))
    if feedback is None:
        await message.answer(texts.FB_NOT_FOUND)
        return

    delivered = await try_send(
        bot, feedback.user_id, texts.feedback_reply_to_user(feedback.kind, feedback.body, reply)
    )
    admin_menu = await main_menu(db, settings, message.from_user.id) if message.from_user else None
    if not delivered:
        await message.answer(texts.FB_REPLY_FAILED, reply_markup=admin_menu)
        return
    if message.from_user:
        await db.record_admin_action(message.from_user.id, AuditAction.FEEDBACK_REPLIED, feedback.id)
    await db.transition_feedback(feedback.id, FeedbackStatus.NEW, FeedbackStatus.DONE)
    await message.answer(texts.FB_REPLY_SENT, reply_markup=admin_menu)


@router.message(StateFilter(AdminReply.text))
async def on_reply_fallback(message: Message) -> None:
    await message.answer(texts.USE_TEXT)
