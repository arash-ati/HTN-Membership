"""ثبت پیشنهاد، انتقاد و گزارش مشکل توسط همه‌ی کاربران: نوع ← پیام ← ارسال."""
from __future__ import annotations

import time

from aiogram import Bot, F, Router
from aiogram.enums import ChatType
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from .. import callbacks, keyboards, options, texts
from ..callbacks import ChoiceCb
from ..config import Settings
from ..database import Database
from ..menu import main_menu
from ..messaging import notify_admins
from ..models import FeedbackKind
from ..states import FeedbackForm, Form
from .common import TEXT, pick_choice, remember_prompt, remove_prompt_buttons

router = Router(name="feedback")
router.message.filter(F.chat.type == ChatType.PRIVATE)

SECONDS_PER_DAY = 24 * 3600
FEEDBACK_KINDS = tuple(FeedbackKind)


async def _limit_reached(db: Database, user_id: int) -> bool:
    recent = await db.count_recent_feedback(user_id, int(time.time()) - SECONDS_PER_DAY)
    return recent >= options.FEEDBACK_DAILY_LIMIT


async def _begin(target: Message, user_id: int, state: FSMContext, db: Database, settings: Settings) -> None:
    current = await state.get_state()
    if current and current.startswith(f"{Form.__name__}:"):
        await target.answer(texts.FEEDBACK_FINISH_FORM_FIRST)
        return
    if await _limit_reached(db, user_id):
        await target.answer(
            texts.feedback_limit_reached(options.FEEDBACK_DAILY_LIMIT),
            reply_markup=await main_menu(db, settings, user_id),
        )
        return
    await state.clear()
    await state.set_state(FeedbackForm.kind)
    await target.answer(texts.FEEDBACK_INTRO, reply_markup=keyboards.feedback_kind_keyboard())


@router.message(Command("feedback"))
async def on_feedback_command(message: Message, state: FSMContext, db: Database, settings: Settings) -> None:
    if message.from_user:
        await _begin(message, message.from_user.id, state, db, settings)


@router.callback_query(F.data == callbacks.FEEDBACK_START)
async def on_feedback_button(callback: CallbackQuery, state: FSMContext, db: Database,
                             settings: Settings) -> None:
    await callback.answer()
    if isinstance(callback.message, Message):
        await _begin(callback.message, callback.from_user.id, state, db, settings)


@router.callback_query(FeedbackForm.kind, ChoiceCb.filter(F.field == callbacks.CHOICE_FB_KIND))
async def on_kind(callback: CallbackQuery, callback_data: ChoiceCb, state: FSMContext) -> None:
    labels = [texts.FEEDBACK_KIND_LABELS[kind] for kind in FEEDBACK_KINDS]
    picked = await pick_choice(callback, callback_data, FEEDBACK_KINDS, labels)
    if picked is None:
        return
    message, kind = picked
    await state.update_data(feedback_kind=kind.value)
    await state.set_state(FeedbackForm.text)
    sent = await message.answer(
        texts.ask_feedback_text(kind, options.MAX_LENGTH["feedback"]),
        reply_markup=keyboards.cancel_keyboard(),
    )
    await remember_prompt(state, sent)


@router.message(FeedbackForm.text, TEXT)
async def on_text(message: Message, state: FSMContext, db: Database, settings: Settings, bot: Bot) -> None:
    user = message.from_user
    body = (message.text or "").strip()
    limit = options.MAX_LENGTH["feedback"]
    if user is None:
        return
    if len(body) < options.FEEDBACK_MIN_LENGTH:
        await message.answer(texts.feedback_too_short(options.FEEDBACK_MIN_LENGTH))
        return
    if len(body) > limit:
        await message.answer(texts.too_long(limit))
        return

    data = await state.get_data()
    await remove_prompt_buttons(bot, message.chat.id, state)
    await state.clear()
    menu = await main_menu(db, settings, user.id)
    if await _limit_reached(db, user.id):  # بازبینی نهایی (ضد اسپم)
        await message.answer(texts.feedback_limit_reached(options.FEEDBACK_DAILY_LIMIT), reply_markup=menu)
        return

    feedback = await db.create_feedback(
        user.id, user.username, user.full_name, FeedbackKind(data["feedback_kind"]), body
    )
    await message.answer(texts.FEEDBACK_THANKS, reply_markup=menu)
    await notify_admins(
        bot, settings.admin_ids, texts.render_feedback(feedback),
        reply_markup=keyboards.feedback_notification_keyboard(feedback),
    )


# ---------- ورودی نامعتبر (آخرین هندلرها) ----------
@router.message(StateFilter(FeedbackForm.kind))
async def on_choice_fallback(message: Message) -> None:
    await message.answer(texts.USE_BUTTONS)


@router.message(StateFilter(FeedbackForm.text))
async def on_text_fallback(message: Message) -> None:
    await message.answer(texts.USE_TEXT)
