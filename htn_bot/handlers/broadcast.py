"""پیام همگانی: ارسال اطلاعیه به همه‌ی اعضا یا گروه فیلترشده (فقط ادمین)."""
from __future__ import annotations

import asyncio
import logging

from aiogram import Bot, F, Router
from aiogram.enums import ChatType
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest, TelegramRetryAfter
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message

from .. import audience, callbacks, keyboards, options, texts
from ..callbacks import BcCb
from ..config import Settings
from ..database import Database
from ..menu import main_menu
from ..states import Broadcast
from .filters import IsAdmin

logger = logging.getLogger(__name__)

router = Router(name="broadcast")
router.message.filter(F.chat.type == ChatType.PRIVATE, IsAdmin())
router.callback_query.filter(IsAdmin())

SEND_DELAY_SECONDS = 0.05  # حدود ۲۰ پیام در ثانیه؛ زیر سقف ۳۰ پیام در ثانیه‌ی تلگرام
Screen = tuple[str, InlineKeyboardMarkup]


def _labels(state: BcCb) -> tuple[str, str, str, str]:
    def label(choices: tuple[str, ...], index: int) -> str:
        return audience.pick(choices, index) or texts.PANEL_ALL

    return (
        label(options.PLACE_FILTERS, state.place),
        label(options.DEGREES, state.degree),
        label(options.LEVEL_CHIPS, state.level),
        label(options.RESIDENCY_CHIPS, state.resident),
    )


def _filter_names(state: BcCb) -> list[str]:
    icons = ("🏫", "🎓", "🎯", "📍")
    indexes = (state.place, state.degree, state.level, state.resident)
    return [f"{icon} {label}" for icon, label, index in zip(icons, _labels(state), indexes) if index >= 0]


def _filter(state: BcCb):
    return audience.build_filter(place=state.place, degree=state.degree,
                                 level=state.level, resident=state.resident)


async def _audience_screen(db: Database, state: BcCb) -> Screen:
    state = state.model_copy(update={"view": callbacks.VIEW_LIST})
    count = len(await db.member_user_ids(_filter(state)))
    return (
        texts.render_broadcast_audience(count, _filter_names(state)),
        keyboards.broadcast_audience_keyboard(state, _labels(state), can_compose=count > 0),
    )


def _picker_screen(state: BcCb) -> Screen:
    keep_view = {"view": callbacks.VIEW_LIST}
    if state.view == callbacks.VIEW_PICK_PLACE:
        return texts.PANEL_PICK_PLACE, keyboards.panel_picker_keyboard(
            state, "place", options.PLACE_FILTERS, state.place, reset=keep_view)
    if state.view == callbacks.VIEW_PICK_DEGREE:
        return texts.PANEL_PICK_DEGREE, keyboards.panel_picker_keyboard(
            state, "degree", options.DEGREES, state.degree, columns=2, reset=keep_view)
    if state.view == callbacks.VIEW_PICK_LEVEL:
        return texts.BC_PICK_LEVEL, keyboards.panel_picker_keyboard(
            state, "level", options.EXPERIENCE_LEVELS, state.level, reset=keep_view)
    return texts.BC_PICK_RESIDENT, keyboards.panel_picker_keyboard(
        state, "resident", options.RESIDENCY, state.resident, reset=keep_view)


_PICKER_VIEWS = (
    callbacks.VIEW_PICK_PLACE, callbacks.VIEW_PICK_DEGREE,
    callbacks.VIEW_PICK_LEVEL, callbacks.VIEW_PICK_RESIDENT,
)


# ---------- انتخاب مخاطبان ----------
@router.message(Command("broadcast"))
async def on_broadcast_command(message: Message, state: FSMContext, db: Database) -> None:
    await state.clear()
    text, markup = await _audience_screen(db, BcCb())
    await message.answer(text, reply_markup=markup)


@router.callback_query(F.data == callbacks.MENU_BROADCAST)
async def on_broadcast_menu(callback: CallbackQuery, state: FSMContext, db: Database) -> None:
    await callback.answer()
    await state.clear()
    if isinstance(callback.message, Message):
        text, markup = await _audience_screen(db, BcCb())
        await callback.message.edit_text(text, reply_markup=markup)


@router.callback_query(BcCb.filter(F.view == callbacks.VIEW_COMPOSE))
async def on_compose(callback: CallbackQuery, callback_data: BcCb,
                     state: FSMContext, db: Database) -> None:
    message = callback.message
    if not isinstance(message, Message):
        await callback.answer()
        return
    count = len(await db.member_user_ids(_filter(callback_data)))
    if count == 0:
        await callback.answer(texts.BC_NO_RECIPIENTS, show_alert=True)
        return
    await callback.answer()
    await state.set_state(Broadcast.content)
    await state.set_data({"filters": callback_data.model_dump(exclude={"view"})})
    audience_text = texts.render_broadcast_audience(count, _filter_names(callback_data))
    await message.edit_text(f"{audience_text}\n\n{texts.BC_ASK_CONTENT}", reply_markup=keyboards.cancel_keyboard())


@router.callback_query(BcCb.filter())
async def on_audience_navigation(callback: CallbackQuery, callback_data: BcCb, db: Database) -> None:
    message = callback.message
    if not isinstance(message, Message):
        await callback.answer()
        return
    if callback_data.view in _PICKER_VIEWS:
        text, markup = _picker_screen(callback_data)
    else:
        text, markup = await _audience_screen(db, callback_data)
    await callback.answer()
    try:
        await message.edit_text(text, reply_markup=markup)
    except TelegramBadRequest as error:
        if "message is not modified" not in str(error):
            raise


# ---------- نوشتن و تأیید پیام ----------
@router.message(Broadcast.content, ~F.text.startswith("/"))
async def on_content(message: Message, state: FSMContext, db: Database) -> None:
    data = await state.get_data()
    flt = BcCb(**data.get("filters", {}))
    count = len(await db.member_user_ids(_filter(flt)))
    await state.update_data(source_chat_id=message.chat.id, source_message_id=message.message_id)
    await state.set_state(Broadcast.confirm)
    await message.reply(texts.broadcast_confirm(count), reply_markup=keyboards.broadcast_confirm_keyboard())


@router.callback_query(Broadcast.confirm, F.data == callbacks.BC_CONFIRM)
async def on_confirm(callback: CallbackQuery, state: FSMContext, bot: Bot,
                     db: Database, settings: Settings) -> None:
    data = await state.get_data()
    await state.clear()  # کلیک دوباره‌ی دکمه نباید ارسال دوباره بسازد
    message = callback.message
    if not isinstance(message, Message) or "source_message_id" not in data:
        await callback.answer()
        return
    await callback.answer()
    await message.edit_text(texts.BC_SENDING, reply_markup=None)

    flt = BcCb(**data.get("filters", {}))
    recipients = await db.member_user_ids(_filter(flt))
    sent, failed = await _deliver(bot, recipients, data["source_chat_id"], data["source_message_id"])
    logger.info("پیام همگانی توسط %s: %d موفق، %d ناموفق", callback.from_user.id, sent, failed)

    await message.edit_text(texts.broadcast_report(sent, failed))
    await message.answer(texts.MENU_HINT, reply_markup=await main_menu(db, settings, callback.from_user.id))


async def _copy(bot: Bot, user_id: int, from_chat_id: int, message_id: int) -> bool:
    for attempt in range(2):
        try:
            await bot.copy_message(chat_id=user_id, from_chat_id=from_chat_id, message_id=message_id)
            return True
        except TelegramRetryAfter as error:
            if attempt == 1:
                return False
            await asyncio.sleep(error.retry_after)
        except TelegramAPIError:  # کاربر ربات را بسته یا مسدود کرده است
            logger.info("ارسال پیام همگانی به %s ناموفق بود", user_id)
            return False
    return False


async def _deliver(bot: Bot, recipients: list[int], from_chat_id: int, message_id: int) -> tuple[int, int]:
    sent = failed = 0
    for user_id in recipients:
        if await _copy(bot, user_id, from_chat_id, message_id):
            sent += 1
        else:
            failed += 1
        await asyncio.sleep(SEND_DELAY_SECONDS)
    return sent, failed


@router.message(StateFilter(Broadcast.content, Broadcast.confirm))
async def on_broadcast_fallback(message: Message, state: FSMContext) -> None:
    if await state.get_state() == Broadcast.confirm.state:
        await message.answer(texts.USE_BUTTONS)
    else:
        await message.answer(texts.BC_ASK_CONTENT)
