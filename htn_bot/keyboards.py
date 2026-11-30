"""ساخت کیبوردها."""
from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from aiogram.filters.callback_data import CallbackData
from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder

from . import callbacks, texts
from .callbacks import FbActionCb, FbPanelCb, PanelCb
from .dates import to_persian_digits
from .models import Application, Feedback, FeedbackKind, FeedbackStatus, Status


GREEN = "success"
RED = "danger"


def _button(text: str, *, style: str | None = None, **kwargs: Any) -> InlineKeyboardButton:
    """style اختیاری است؛ کلاینت‌های قدیمی فقط آن را نادیده می‌گیرند."""
    if style:
        kwargs["style"] = style
    return InlineKeyboardButton(text=text, **kwargs)


def single_button(text: str, callback_data: str, style: str | None = GREEN) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[_button(text, style=style, callback_data=callback_data)]])


def _nav_row(*, can_go_back: bool) -> list[InlineKeyboardButton]:
    """ردیف ناوبری فرم: بازگشت به مرحله‌ی قبل و انصراف (راحتی کاربر)."""
    row = []
    if can_go_back:
        row.append(_button(texts.BTN_BACK, callback_data=callbacks.NAV_BACK))
    row.append(_button(texts.BTN_CANCEL, callback_data=callbacks.NAV_CANCEL))
    return row


def choice_keyboard(field: str, options: Sequence[str], columns: int = 2, *,
                    can_go_back: bool | None = None, skippable: bool = False) -> InlineKeyboardMarkup:
    """گزینه‌ها + (اختیاری) رد کردن + ناوبری. can_go_back=None یعنی فقط «انصراف»."""
    buttons = [
        _button(label, callback_data=callbacks.ChoiceCb(field=field, index=index).pack())
        for index, label in enumerate(options)
    ]
    rows = [buttons[i:i + columns] for i in range(0, len(buttons), columns)]
    if skippable:
        rows.append([_button(texts.BTN_SKIP, callback_data=callbacks.SKIP_STEP)])
    rows.append(_nav_row(can_go_back=bool(can_go_back)))
    return InlineKeyboardMarkup(inline_keyboard=rows)


def step_keyboard(field: str, choices: Sequence[str], columns: int, *,
                  can_go_back: bool, skippable: bool) -> InlineKeyboardMarkup:
    return choice_keyboard(field, choices, columns, can_go_back=can_go_back, skippable=skippable)


def cancel_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[_nav_row(can_go_back=False)])


def summary_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [_button(texts.BTN_CONFIRM_SUBMIT, style=GREEN, callback_data=callbacks.CONFIRM_SUBMIT)],
        [_button(texts.BTN_BACK, callback_data=callbacks.NAV_BACK),
         _button(texts.BTN_RESTART, callback_data=callbacks.RESTART_FORM)],
        [_button(texts.BTN_CANCEL, callback_data=callbacks.NAV_CANCEL)],
    ])


def review_keyboard(app_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text=texts.BTN_APPROVE, style=GREEN,
                   callback_data=callbacks.ReviewCb(action=callbacks.APPROVE, app_id=app_id))
    builder.button(text=texts.BTN_REJECT, style=RED,
                   callback_data=callbacks.ReviewCb(action=callbacks.REJECT, app_id=app_id))
    builder.adjust(2)
    return builder.as_markup()


def main_menu_keyboard(*, can_register: bool, has_application: bool, is_admin: bool) -> InlineKeyboardMarkup:
    """منوی اصلی؛ دکمه‌ها بر اساس وضعیت کاربر تغییر می‌کنند."""
    rows: list[list[InlineKeyboardButton]] = []
    if can_register:
        rows.append([_button(texts.BTN_MENU_REGISTER, style=GREEN, callback_data=callbacks.MENU_REGISTER)])
    if has_application:
        rows.append([_button(texts.BTN_MENU_STATUS, callback_data=callbacks.MENU_STATUS)])
    rows.append([
        _button(texts.BTN_FEEDBACK, callback_data=callbacks.FEEDBACK_START),
        _button(texts.BTN_SHOW_RULES, callback_data=callbacks.SHOW_RULES),
    ])
    if is_admin:
        rows.append([
            _button(texts.BTN_ADMIN_PANEL, callback_data=PanelCb().pack()),
            _button(texts.BTN_FB_PANEL, callback_data=FbPanelCb().pack()),
        ])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def rules_keyboard(*, can_apply: bool) -> InlineKeyboardMarkup:
    rows = []
    if can_apply:
        rows.append([_button(texts.BTN_ACCEPT_TERMS, style=GREEN, callback_data=callbacks.ACCEPT_TERMS)])
    rows.append([_button(texts.BTN_HOME, callback_data=callbacks.MENU_HOME)])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def home_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[_button(texts.BTN_HOME, callback_data=callbacks.MENU_HOME)]])


def contact_request_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=texts.BTN_CONTACT, request_contact=True, style=GREEN)],
            [KeyboardButton(text=texts.BTN_CONTACT_SKIP)],
        ],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


# ---------- پنل مدیریت (دکمه‌های شیشه‌ای) ----------
_MAX_CHIP_LENGTH = 10


def _short(text: str) -> str:
    return text if len(text) <= _MAX_CHIP_LENGTH else f"{text[:_MAX_CHIP_LENGTH - 1]}…"


def _panel_button(text: str, state: CallbackData, *, style: str | None = None,
                  **changes: int | str) -> InlineKeyboardButton:
    return _button(text, style=style, callback_data=state.model_copy(update=changes).pack())


def _filter_chip(icon: str, name: str, value: str, active: bool,
                 state: PanelCb, view: str) -> InlineKeyboardButton:
    """دکمه‌ی فیلتر: بدون انتخاب «🏫 محل»، با انتخاب سبز و «🏫 ● بوعلی…»."""
    text = f"{icon} ● {_short(value)}" if active else f"{icon} {name}"
    return _panel_button(text, state, style=GREEN if active else None, view=view)


def panel_list_keyboard(
    state: PanelCb,
    applications: Sequence[Application],
    pages: int,
    labels: tuple[str, str, str],
) -> InlineKeyboardMarkup:
    status_label, place_label, degree_label = labels
    has_filter = state.status >= 0 or state.place >= 0 or state.degree >= 0

    rows: list[list[InlineKeyboardButton]] = [[
        _filter_chip("📌", "وضعیت", status_label, state.status >= 0, state, callbacks.VIEW_PICK_STATUS),
        _filter_chip("🏫", "محل", place_label, state.place >= 0, state, callbacks.VIEW_PICK_PLACE),
        _filter_chip("🎓", "مقطع", degree_label, state.degree >= 0, state, callbacks.VIEW_PICK_DEGREE),
    ]]
    if applications:
        rows.append([
            _panel_button(texts.number_badge(position), state, view=callbacks.VIEW_DETAIL, arg=app.id)
            for position, app in enumerate(applications, start=1)
        ])
    if pages > 1:
        # در چینش راست‌به‌چپ، «بعدی» سمت چپ و «قبلی» سمت راست است
        nav: list[InlineKeyboardButton] = []
        if state.page < pages - 1:
            nav.append(_panel_button(texts.BTN_PANEL_NEXT, state, page=state.page + 1))
        nav.append(_panel_button(
            f"{to_persian_digits(state.page + 1)} / {to_persian_digits(pages)}",
            state, view=callbacks.VIEW_NOOP,
        ))
        if state.page > 0:
            nav.append(_panel_button(texts.BTN_PANEL_PREV, state, page=state.page - 1))
        rows.append(nav)

    footer = [_panel_button(texts.BTN_PANEL_REFRESH, state)]
    if has_filter:
        footer.append(_button(texts.BTN_PANEL_RESET, callback_data=PanelCb().pack()))
    rows.append(footer)
    rows.append([_button(texts.BTN_FB_PANEL, callback_data=FbPanelCb().pack())])
    rows.append([_button(texts.BTN_HOME, callback_data=callbacks.MENU_HOME)])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def panel_picker_keyboard(
    state: CallbackData, field: str, choices: Sequence[str], selected: int, columns: int = 1
) -> InlineKeyboardMarkup:
    """field یکی از status / place / degree است؛ انتخاب، فیلتر را عوض می‌کند و به لیست برمی‌گردد."""

    def pick(label: str, index: int) -> InlineKeyboardButton:
        chosen = index == selected
        return _panel_button(f"● {label}" if chosen else label, state,
                             style=GREEN if chosen else None,
                             view=callbacks.VIEW_LIST, page=0, **{field: index})

    rows = [[pick(f"🌐 {texts.PANEL_ALL}", -1)]]
    buttons = [pick(label, index) for index, label in enumerate(choices)]
    rows += [buttons[i:i + columns] for i in range(0, len(buttons), columns)]
    rows.append([_panel_button(texts.BTN_PANEL_BACK, state, view=callbacks.VIEW_LIST)])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _user_link(application: Application) -> str:
    if application.username:
        return f"https://t.me/{application.username}"
    return f"tg://user?id={application.user_id}"


def panel_detail_keyboard(state: PanelCb, application: Application) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    if application.status is Status.PENDING:
        rows.append([
            _button(texts.BTN_APPROVE, style=GREEN,
                    callback_data=callbacks.ReviewCb(action=callbacks.APPROVE, app_id=application.id).pack()),
            _button(texts.BTN_REJECT, style=RED,
                    callback_data=callbacks.ReviewCb(action=callbacks.REJECT, app_id=application.id).pack()),
        ])
    rows.append([_button(texts.BTN_PANEL_MESSAGE_USER, url=_user_link(application))])
    rows.append([_panel_button(texts.BTN_PANEL_BACK_TO_LIST, state, view=callbacks.VIEW_LIST)])
    return InlineKeyboardMarkup(inline_keyboard=rows)


# ---------- پیشنهاد و انتقاد ----------
def feedback_kind_keyboard() -> InlineKeyboardMarkup:
    labels = [texts.FEEDBACK_KIND_LABELS[kind] for kind in FeedbackKind]
    return choice_keyboard(callbacks.CHOICE_FB_KIND, labels, columns=1)  # فقط «انصراف» به‌عنوان ناوبری


def _feedback_actions(feedback: Feedback) -> list[InlineKeyboardButton]:
    actions = []
    if feedback.status is FeedbackStatus.NEW:
        actions.append(_button(texts.BTN_FB_DONE, style=GREEN,
                               callback_data=FbActionCb(action=callbacks.FB_DONE, feedback_id=feedback.id).pack()))
    actions.append(_button(texts.BTN_FB_REPLY,
                           callback_data=FbActionCb(action=callbacks.FB_REPLY, feedback_id=feedback.id).pack()))
    return actions


def feedback_notification_keyboard(feedback: Feedback) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[_feedback_actions(feedback)])


def feedback_detail_keyboard(state: FbPanelCb, feedback: Feedback) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        _feedback_actions(feedback),
        [_panel_button(texts.BTN_PANEL_BACK_TO_LIST, state, view=callbacks.VIEW_LIST)],
    ])


def feedback_list_keyboard(
    state: FbPanelCb, items: Sequence[Feedback], pages: int, labels: tuple[str, str],
) -> InlineKeyboardMarkup:
    kind_label, status_label = labels
    has_filter = state.kind >= 0 or state.status >= 0
    rows: list[list[InlineKeyboardButton]] = [[
        _filter_chip("🏷", "نوع", kind_label, state.kind >= 0, state, callbacks.VIEW_PICK_KIND),
        _filter_chip("📌", "وضعیت", status_label, state.status >= 0, state, callbacks.VIEW_PICK_STATUS),
    ]]
    if items:
        rows.append([
            _panel_button(texts.number_badge(position), state, view=callbacks.VIEW_DETAIL, arg=item.id)
            for position, item in enumerate(items, start=1)
        ])
    if pages > 1:
        nav: list[InlineKeyboardButton] = []
        if state.page < pages - 1:
            nav.append(_panel_button(texts.BTN_PANEL_NEXT, state, page=state.page + 1))
        nav.append(_panel_button(
            f"{to_persian_digits(state.page + 1)} / {to_persian_digits(pages)}",
            state, view=callbacks.VIEW_NOOP,
        ))
        if state.page > 0:
            nav.append(_panel_button(texts.BTN_PANEL_PREV, state, page=state.page - 1))
        rows.append(nav)
    footer = [_panel_button(texts.BTN_PANEL_REFRESH, state)]
    if has_filter:
        footer.append(_button(texts.BTN_PANEL_RESET, callback_data=FbPanelCb().pack()))
    rows.append(footer)
    rows.append([_button(texts.BTN_APPLICATIONS_PANEL, callback_data=PanelCb().pack())])
    rows.append([_button(texts.BTN_HOME, callback_data=callbacks.MENU_HOME)])
    return InlineKeyboardMarkup(inline_keyboard=rows)
