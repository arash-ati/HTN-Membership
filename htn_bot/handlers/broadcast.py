"""پیام همگانی: ارسال فوری یا زمان‌بندی‌شده‌ی اطلاعیه به همه‌ی اعضا یا گروه فیلترشده (فقط ادمین)."""
from __future__ import annotations

import logging
import time

from aiogram import Bot, F, Router
from aiogram.enums import ChatType
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message

from .. import audience, callbacks, keyboards, options, texts
from ..broadcasting import deliver
from ..callbacks import BcCb, BcSchedCb
from ..config import Settings
from ..database import Database
from ..dates import parse_schedule_time, tomorrow_at
from ..menu import main_menu
from ..models import AppFilter, BroadcastStatus
from ..states import Broadcast
from .common import remember_prompt, remove_prompt_buttons
from .filters import IsAdmin

logger = logging.getLogger(__name__)

router = Router(name="broadcast")
router.message.filter(F.chat.type == ChatType.PRIVATE, IsAdmin())
router.callback_query.filter(IsAdmin())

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
    return audience.broadcast_names(place=state.place, degree=state.degree,
                                    level=state.level, resident=state.resident)


def _filter(state: BcCb) -> AppFilter:
    return audience.build_filter(place=state.place, degree=state.degree,
                                 level=state.level, resident=state.resident)


async def _audience_screen(db: Database, state: BcCb) -> Screen:
    state = state.model_copy(update={"view": callbacks.VIEW_LIST})
    count = len(await db.member_user_ids(_filter(state)))
    scheduled = len(await db.list_scheduled_broadcasts())
    return (
        texts.render_broadcast_audience(count, _filter_names(state)),
        keyboards.broadcast_audience_keyboard(
            state, _labels(state), can_compose=count > 0, scheduled_count=scheduled),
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


async def _edit(message: Message, text: str, markup: InlineKeyboardMarkup | None) -> None:
    try:
        await message.edit_text(text, reply_markup=markup)
    except TelegramBadRequest as error:
        if "message is not modified" not in str(error):  # کلیک روی همان گزینه‌ی قبلی بی‌خطر است
            raise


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
    await _edit(message, text, markup)


# ---------- فهرست پیام‌های زمان‌بندی‌شده ----------
async def _scheduled_screen(db: Database) -> Screen:
    items = await db.list_scheduled_broadcasts()
    return texts.render_scheduled_list(items), keyboards.scheduled_list_keyboard(items)


@router.message(Command("scheduled"))
async def on_scheduled_command(message: Message, db: Database) -> None:
    text, markup = await _scheduled_screen(db)
    await message.answer(text, reply_markup=markup)


@router.callback_query(BcSchedCb.filter())
async def on_scheduled_action(callback: CallbackQuery, callback_data: BcSchedCb, db: Database) -> None:
    message = callback.message
    if not isinstance(message, Message):
        await callback.answer()
        return
    if callback_data.action == callbacks.BCS_CANCEL:
        cancelled = await db.transition_broadcast(
            callback_data.arg, BroadcastStatus.PENDING, BroadcastStatus.CANCELLED)
        await callback.answer(texts.BC_CANCELLED_TOAST if cancelled else texts.BC_NOT_FOUND_OR_DONE,
                              show_alert=not cancelled)
    else:
        await callback.answer()
    text, markup = await _scheduled_screen(db)
    await _edit(message, text, markup)


# ---------- نوشتن پیام ----------
@router.message(Broadcast.content, ~F.text.startswith("/"))
async def on_content(message: Message, state: FSMContext, db: Database) -> None:
    data = await state.get_data()
    flt = BcCb(**data.get("filters", {}))
    count = len(await db.member_user_ids(_filter(flt)))
    await state.update_data(source_chat_id=message.chat.id, source_message_id=message.message_id)
    await state.set_state(Broadcast.confirm)
    await message.reply(texts.broadcast_confirm(count), reply_markup=keyboards.broadcast_confirm_keyboard())


# ---------- ارسال فوری ----------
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
    sent, failed = await deliver(bot, recipients, data["source_chat_id"], data["source_message_id"])
    logger.info("پیام همگانی توسط %s: %d موفق، %d ناموفق", callback.from_user.id, sent, failed)

    await message.edit_text(texts.broadcast_report(sent, failed))
    await message.answer(texts.MENU_HINT, reply_markup=await main_menu(db, settings, callback.from_user.id))


# ---------- زمان‌بندی ----------
@router.callback_query(Broadcast.confirm, F.data == callbacks.BC_SCHEDULE)
async def on_schedule(callback: CallbackQuery, state: FSMContext) -> None:
    await callback.answer()
    message = callback.message
    if not isinstance(message, Message):
        return
    await state.set_state(Broadcast.when)
    sent = await message.edit_text(texts.BC_SCHEDULE_ASK, reply_markup=keyboards.schedule_time_keyboard())
    if isinstance(sent, Message):
        await remember_prompt(state, sent)


async def _validate_time(send_at: int | None, now: int) -> str | None:
    """متن خطا یا None (معتبر)."""
    if send_at is None:
        return texts.BC_TIME_INVALID
    if send_at < now + options.BROADCAST_MIN_AHEAD_SECONDS:
        return texts.BC_TIME_TOO_SOON
    if send_at > now + options.BROADCAST_MAX_AHEAD_SECONDS:
        return texts.BC_TIME_TOO_FAR
    return None


async def _ask_schedule_confirmation(target: Message, state: FSMContext, db: Database,
                                     send_at: int, *, edit: bool) -> None:
    data = await state.get_data()
    count = len(await db.member_user_ids(_filter(BcCb(**data.get("filters", {})))))
    await state.update_data(send_at=send_at)
    await state.set_state(Broadcast.schedule_confirm)
    text, markup = texts.broadcast_schedule_confirm(count, send_at), keyboards.schedule_confirm_keyboard()
    if edit:
        await target.edit_text(text, reply_markup=markup)
    else:
        sent = await target.answer(text, reply_markup=markup)
        await remember_prompt(state, sent)


@router.callback_query(Broadcast.when, F.data.in_({callbacks.BC_TOMORROW_MORNING, callbacks.BC_TOMORROW_EVENING}))
async def on_quick_time(callback: CallbackQuery, state: FSMContext, db: Database) -> None:
    await callback.answer()
    if not isinstance(callback.message, Message):
        return
    hour = 9 if callback.data == callbacks.BC_TOMORROW_MORNING else 18
    await _ask_schedule_confirmation(callback.message, state, db, tomorrow_at(hour, int(time.time())), edit=True)


@router.message(Broadcast.when, F.text, ~F.text.startswith("/"))
async def on_typed_time(message: Message, state: FSMContext, bot: Bot, db: Database) -> None:
    now = int(time.time())
    send_at = parse_schedule_time(message.text or "", now)
    error = await _validate_time(send_at, now)
    if error is not None or send_at is None:
        await message.answer(error or texts.BC_TIME_INVALID)
        return
    await remove_prompt_buttons(bot, message.chat.id, state)
    await _ask_schedule_confirmation(message, state, db, send_at, edit=False)


@router.callback_query(Broadcast.schedule_confirm, F.data == callbacks.BC_SCHEDULE_OK)
async def on_schedule_confirm(callback: CallbackQuery, state: FSMContext,
                              db: Database, settings: Settings) -> None:
    data = await state.get_data()
    await state.clear()
    message = callback.message
    if not isinstance(message, Message) or "source_message_id" not in data or "send_at" not in data:
        await callback.answer()
        return
    now = int(time.time())
    error = await _validate_time(data["send_at"], now)
    if error is not None:  # بین انتخاب زمان و تأیید، زمان گذشته است
        await callback.answer(error, show_alert=True)
        await message.edit_text(error, reply_markup=None)
        return
    await callback.answer()
    broadcast_id = await db.create_scheduled_broadcast(
        callback.from_user.id, data["source_chat_id"], data["source_message_id"],
        data.get("filters", {}), data["send_at"],
    )
    logger.info("پیام همگانی #%s برای %s توسط %s زمان‌بندی شد", broadcast_id, data["send_at"], callback.from_user.id)
    await message.edit_text(texts.broadcast_scheduled(broadcast_id, data["send_at"]), reply_markup=None)
    await message.answer(texts.MENU_HINT, reply_markup=await main_menu(db, settings, callback.from_user.id))


@router.message(StateFilter(Broadcast.content, Broadcast.confirm, Broadcast.when, Broadcast.schedule_confirm))
async def on_broadcast_fallback(message: Message, state: FSMContext) -> None:
    current = await state.get_state()
    if current == Broadcast.content.state:
        await message.answer(texts.BC_ASK_CONTENT)
    elif current == Broadcast.when.state:
        await message.answer(texts.BC_TIME_INVALID)
    else:
        await message.answer(texts.USE_BUTTONS)
