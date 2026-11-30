"""پنل مدیریت: لیست درخواست‌ها با فیلتر دانشگاه، مقطع و وضعیت (/panel)."""
from __future__ import annotations

import math

from aiogram import F, Router
from aiogram.enums import ChatType
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message

from .. import callbacks, keyboards, options, texts
from ..callbacks import PanelCb
from ..database import Database
from ..models import Status
from .filters import IsAdmin

router = Router(name="panel")
# اطلاعات اعضا فقط در چت خصوصی با ادمین نمایش داده می‌شود
router.message.filter(F.chat.type == ChatType.PRIVATE, IsAdmin())
router.callback_query.filter(IsAdmin())

STATUS_FILTERS = (Status.PENDING, Status.APPROVED, Status.REJECTED)
STATUS_LABELS = tuple(texts.STATUS_TITLES[status] for status in STATUS_FILTERS)
STATUS_PICKER_LABELS = tuple(
    f"{texts.STATUS_ICONS[status]} {texts.STATUS_TITLES[status]}" for status in STATUS_FILTERS
)

Screen = tuple[str, InlineKeyboardMarkup]


def _label(choices: tuple[str, ...], index: int) -> str:
    return choices[index] if 0 <= index < len(choices) else texts.PANEL_ALL


async def _list_screen(db: Database, state: PanelCb) -> Screen:
    status = STATUS_FILTERS[state.status] if 0 <= state.status < len(STATUS_FILTERS) else None
    degree = options.DEGREES[state.degree] if 0 <= state.degree < len(options.DEGREES) else None

    place: str | None = None
    place_not_in: tuple[str, ...] = ()
    if 0 <= state.place < len(options.KNOWN_PLACES):
        place = options.KNOWN_PLACES[state.place]
    elif state.place == len(options.KNOWN_PLACES):  # «سایر محل‌ها»
        place_not_in = options.KNOWN_PLACES

    size = options.PANEL_PAGE_SIZE
    page = max(state.page, 0)
    kwargs = dict(status=status, place=place, place_not_in=place_not_in, degree=degree, limit=size)
    applications, total = await db.search_applications(offset=page * size, **kwargs)

    pages = max(1, math.ceil(total / size))
    if page >= pages:  # مثلاً بعد از پاک‌شدن داده یا فیلتر جدید
        page = pages - 1
        applications, total = await db.search_applications(offset=page * size, **kwargs)

    state = state.model_copy(update={"view": callbacks.VIEW_LIST, "page": page, "arg": 0})
    labels = (
        _label(STATUS_LABELS, state.status),
        _label(options.PLACE_FILTERS, state.place),
        _label(options.DEGREES, state.degree),
    )
    active_filters = [
        f"{icon} {label}"
        for icon, label, index in (("📌", labels[0], state.status), ("🏫", labels[1], state.place),
                                   ("🎓", labels[2], state.degree))
        if index >= 0
    ]
    text = texts.render_panel(
        counts=await db.count_by_status(),
        active_filters=active_filters,
        total=total, page=page, pages=pages, applications=applications,
    )
    return text, keyboards.panel_list_keyboard(state, applications, pages, labels)


def _picker_screen(state: PanelCb) -> Screen:
    if state.view == callbacks.VIEW_PICK_STATUS:
        return texts.PANEL_PICK_STATUS, keyboards.panel_picker_keyboard(
            state, "status", STATUS_PICKER_LABELS, state.status, columns=1)
    if state.view == callbacks.VIEW_PICK_PLACE:
        return texts.PANEL_PICK_PLACE, keyboards.panel_picker_keyboard(
            state, "place", options.PLACE_FILTERS, state.place, columns=1)
    return texts.PANEL_PICK_DEGREE, keyboards.panel_picker_keyboard(
        state, "degree", options.DEGREES, state.degree, columns=2)


async def _detail_screen(db: Database, state: PanelCb) -> Screen | None:
    application = await db.get_application(state.arg)
    if application is None:
        return None
    phone = await db.get_contact(application.user_id)
    return texts.render_detail(application, phone), keyboards.panel_detail_keyboard(state, application)


@router.message(Command("panel"))
async def on_panel(message: Message, db: Database) -> None:
    text, markup = await _list_screen(db, PanelCb())
    await message.answer(text, reply_markup=markup)


@router.callback_query(PanelCb.filter())
async def on_panel_navigation(callback: CallbackQuery, callback_data: PanelCb, db: Database) -> None:
    message = callback.message
    if not isinstance(message, Message) or callback_data.view == callbacks.VIEW_NOOP:
        await callback.answer()
        return

    if callback_data.view == callbacks.VIEW_DETAIL:
        screen = await _detail_screen(db, callback_data)
        if screen is None:
            await callback.answer(texts.PANEL_NOT_FOUND, show_alert=True)
            return
    elif callback_data.view in (
        callbacks.VIEW_PICK_STATUS, callbacks.VIEW_PICK_PLACE, callbacks.VIEW_PICK_DEGREE
    ):
        screen = _picker_screen(callback_data)
    else:
        screen = await _list_screen(db, callback_data)

    text, markup = screen
    try:
        await message.edit_text(text, reply_markup=markup)
    except TelegramBadRequest as error:
        if "message is not modified" not in str(error):  # کلیک روی همان فیلتر قبلی بی‌خطر است
            raise
    await callback.answer()
