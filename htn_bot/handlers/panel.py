"""پنل مدیریت: لیست درخواست‌ها با فیلتر وضعیت، دانشگاه، مقطع و سکونت (/panel)."""
from __future__ import annotations

import math

from aiogram import F, Router
from aiogram.enums import ChatType
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message

from .. import audience, callbacks, keyboards, options, texts
from ..audience import STATUS_FILTERS
from ..callbacks import PanelCb
from ..config import Settings
from ..database import Database
from .filters import IsStaff

router = Router(name="panel")
# اطلاعات اعضا فقط در چت خصوصی با ادمین یا ناظر نمایش داده می‌شود
router.message.filter(F.chat.type == ChatType.PRIVATE, IsStaff())
router.callback_query.filter(IsStaff())

STATUS_LABELS = tuple(texts.STATUS_TITLES[status] for status in STATUS_FILTERS)
STATUS_PICKER_LABELS = tuple(
    f"{texts.STATUS_ICONS[status]} {texts.STATUS_TITLES[status]}" for status in STATUS_FILTERS
)

Screen = tuple[str, InlineKeyboardMarkup]


def _label(choices: tuple[str, ...], index: int) -> str:
    return choices[index] if 0 <= index < len(choices) else texts.PANEL_ALL


def panel_labels(state: PanelCb) -> tuple[str, str, str, str]:
    return (
        _label(STATUS_LABELS, state.status),
        _label(options.PLACE_FILTERS, state.place),
        _label(options.DEGREES, state.degree),
        _label(options.RESIDENCY_CHIPS, state.resident),
    )


def active_filter_names(state: PanelCb) -> list[str]:
    labels = panel_labels(state)
    indexes = (state.status, state.place, state.degree, state.resident)
    icons = ("📌", "🏫", "🎓", "📍")
    return [f"{icon} {label}" for icon, label, index in zip(icons, labels, indexes) if index >= 0]


async def _list_screen(db: Database, state: PanelCb, *, can_export: bool) -> Screen:
    flt = audience.build_filter(status=state.status, place=state.place,
                                degree=state.degree, resident=state.resident)
    size = options.PANEL_PAGE_SIZE
    page = max(state.page, 0)
    applications, total = await db.search_applications(flt, limit=size, offset=page * size)

    pages = max(1, math.ceil(total / size))
    if page >= pages:  # مثلاً بعد از پاک‌شدن داده یا فیلتر جدید
        page = pages - 1
        applications, total = await db.search_applications(flt, limit=size, offset=page * size)

    state = state.model_copy(update={"view": callbacks.VIEW_LIST, "page": page, "arg": 0})
    text = texts.render_panel(
        counts=await db.count_by_status(),
        active_filters=active_filter_names(state),
        total=total, page=page, pages=pages, applications=applications,
    )
    return text, keyboards.panel_list_keyboard(
        state, applications, pages, panel_labels(state), can_export=can_export
    )


def _picker_screen(state: PanelCb) -> Screen:
    if state.view == callbacks.VIEW_PICK_STATUS:
        return texts.PANEL_PICK_STATUS, keyboards.panel_picker_keyboard(
            state, "status", STATUS_PICKER_LABELS, state.status, columns=1)
    if state.view == callbacks.VIEW_PICK_PLACE:
        return texts.PANEL_PICK_PLACE, keyboards.panel_picker_keyboard(
            state, "place", options.PLACE_FILTERS, state.place, columns=1)
    if state.view == callbacks.VIEW_PICK_RESIDENT:
        return texts.PANEL_PICK_RESIDENT, keyboards.panel_picker_keyboard(
            state, "resident", options.RESIDENCY, state.resident, columns=1)
    return texts.PANEL_PICK_DEGREE, keyboards.panel_picker_keyboard(
        state, "degree", options.DEGREES, state.degree, columns=2)


async def _detail_screen(db: Database, state: PanelCb, *, is_admin: bool) -> Screen | None:
    application = await db.get_application(state.arg)
    if application is None:
        return None
    phone = await db.get_contact(application.user_id) if is_admin else None  # شماره فقط برای ادمین
    return (
        texts.render_detail(application, phone),
        keyboards.panel_detail_keyboard(state, application, can_review=is_admin),
    )


_PICKER_VIEWS = (
    callbacks.VIEW_PICK_STATUS, callbacks.VIEW_PICK_PLACE,
    callbacks.VIEW_PICK_DEGREE, callbacks.VIEW_PICK_RESIDENT,
)


@router.message(Command("panel"))
async def on_panel(message: Message, db: Database, settings: Settings) -> None:
    is_admin = message.from_user is not None and settings.is_admin(message.from_user.id)
    text, markup = await _list_screen(db, PanelCb(), can_export=is_admin)
    await message.answer(text, reply_markup=markup)


@router.callback_query(PanelCb.filter())
async def on_panel_navigation(callback: CallbackQuery, callback_data: PanelCb,
                              db: Database, settings: Settings) -> None:
    message = callback.message
    if not isinstance(message, Message) or callback_data.view == callbacks.VIEW_NOOP:
        await callback.answer()
        return
    is_admin = settings.is_admin(callback.from_user.id)

    if callback_data.view == callbacks.VIEW_EXPORT:
        if not is_admin:
            await callback.answer(texts.NO_PERMISSION, show_alert=True)
            return
        await callback.answer()
        await message.answer(texts.EXPORT_PICK, reply_markup=keyboards.export_format_keyboard(callback_data))
        return

    if callback_data.view == callbacks.VIEW_DETAIL:
        screen = await _detail_screen(db, callback_data, is_admin=is_admin)
        if screen is None:
            await callback.answer(texts.PANEL_NOT_FOUND, show_alert=True)
            return
    elif callback_data.view in _PICKER_VIEWS:
        screen = _picker_screen(callback_data)
    else:
        screen = await _list_screen(db, callback_data, can_export=is_admin)

    text, markup = screen
    try:
        await message.edit_text(text, reply_markup=markup)
    except TelegramBadRequest as error:
        if "message is not modified" not in str(error):  # کلیک روی همان فیلتر قبلی بی‌خطر است
            raise
    await callback.answer()
