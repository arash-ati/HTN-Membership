"""پنل پیشنهادها و انتقادها: لیست با فیلتر نوع و وضعیت (/feedbacks)."""
from __future__ import annotations

import math

from aiogram import F, Router
from aiogram.enums import ChatType
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message

from .. import callbacks, keyboards, options, texts
from ..callbacks import FbPanelCb
from ..config import Settings
from ..database import Database
from ..models import FeedbackKind, FeedbackStatus
from .filters import IsStaff

router = Router(name="feedback_panel")
# محتوای پیام‌ها فقط در چت خصوصی با ادمین نمایش داده می‌شود
router.message.filter(F.chat.type == ChatType.PRIVATE, IsStaff())
router.callback_query.filter(IsStaff())

KIND_FILTERS = tuple(FeedbackKind)
STATUS_FILTERS = tuple(FeedbackStatus)
KIND_PICKER_LABELS = tuple(texts.FEEDBACK_KIND_LABELS[kind] for kind in KIND_FILTERS)
KIND_CHIP_LABELS = tuple(label.split(" ", 1)[-1] for label in KIND_PICKER_LABELS)  # بدون ایموجی
STATUS_CHIP_LABELS = tuple(texts.FB_STATUS_TITLES[status] for status in STATUS_FILTERS)
STATUS_PICKER_LABELS = tuple(
    f"{texts.FB_STATUS_ICONS[status]} {texts.FB_STATUS_TITLES[status]}" for status in STATUS_FILTERS
)

Screen = tuple[str, InlineKeyboardMarkup]


def _label(choices: tuple[str, ...], index: int) -> str:
    return choices[index] if 0 <= index < len(choices) else texts.PANEL_ALL


async def _list_screen(db: Database, state: FbPanelCb) -> Screen:
    kind = KIND_FILTERS[state.kind] if 0 <= state.kind < len(KIND_FILTERS) else None
    status = STATUS_FILTERS[state.status] if 0 <= state.status < len(STATUS_FILTERS) else None

    size = options.PANEL_PAGE_SIZE
    page = max(state.page, 0)
    items, total = await db.search_feedback(kind=kind, status=status, limit=size, offset=page * size)
    pages = max(1, math.ceil(total / size))
    if page >= pages:
        page = pages - 1
        items, total = await db.search_feedback(kind=kind, status=status, limit=size, offset=page * size)

    state = state.model_copy(update={"view": callbacks.VIEW_LIST, "page": page, "arg": 0})
    labels = (_label(KIND_CHIP_LABELS, state.kind), _label(STATUS_CHIP_LABELS, state.status))
    active_filters = [
        f"{icon} {label}"
        for icon, label, index in (("🏷", labels[0], state.kind), ("📌", labels[1], state.status))
        if index >= 0
    ]
    text = texts.render_feedback_panel(
        counts=await db.count_feedback_by_status(),
        active_filters=active_filters, total=total, page=page, pages=pages, items=items,
    )
    return text, keyboards.feedback_list_keyboard(state, items, pages, labels)


def _picker_screen(state: FbPanelCb) -> Screen:
    if state.view == callbacks.VIEW_PICK_KIND:
        return texts.FB_PICK_KIND, keyboards.panel_picker_keyboard(
            state, "kind", KIND_PICKER_LABELS, state.kind, columns=1)
    return texts.FB_PICK_STATUS, keyboards.panel_picker_keyboard(
        state, "status", STATUS_PICKER_LABELS, state.status, columns=1)


async def _detail_screen(db: Database, state: FbPanelCb, *, is_admin: bool) -> Screen | None:
    feedback = await db.get_feedback(state.arg)
    if feedback is None:
        return None
    return texts.render_feedback(feedback), keyboards.feedback_detail_keyboard(
        state, feedback, can_act=is_admin)


@router.message(Command("feedbacks"))
async def on_feedbacks(message: Message, db: Database) -> None:
    text, markup = await _list_screen(db, FbPanelCb())
    await message.answer(text, reply_markup=markup)


@router.callback_query(FbPanelCb.filter())
async def on_navigation(callback: CallbackQuery, callback_data: FbPanelCb,
                        db: Database, settings: Settings) -> None:
    message = callback.message
    if not isinstance(message, Message) or callback_data.view == callbacks.VIEW_NOOP:
        await callback.answer()
        return

    if callback_data.view == callbacks.VIEW_DETAIL:
        screen = await _detail_screen(db, callback_data, is_admin=settings.is_admin(callback.from_user.id))
        if screen is None:
            await callback.answer(texts.FB_NOT_FOUND, show_alert=True)
            return
    elif callback_data.view in (callbacks.VIEW_PICK_KIND, callbacks.VIEW_PICK_STATUS):
        screen = _picker_screen(callback_data)
    else:
        screen = await _list_screen(db, callback_data)

    text, markup = screen
    try:
        await message.edit_text(text, reply_markup=markup)
    except TelegramBadRequest as error:
        if "message is not modified" not in str(error):
            raise
    await callback.answer()
