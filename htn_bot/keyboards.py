"""ساخت کیبوردها."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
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
from .callbacks import (
    AuditCb, BcCb, BcSchedCb, ExportCb, FbActionCb, FbPanelCb, NotesCb, PanelCb, StatsCb,
    UserMessageCb, UsersCb,
)
from .dates import to_persian_digits
from .models import Application, BotUser, Feedback, FeedbackKind, FeedbackStatus, NoteTarget, Status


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


def main_menu_keyboard(*, can_register: bool, has_application: bool, is_member: bool = False,
                       is_staff: bool = False, is_admin: bool = False) -> InlineKeyboardMarkup:
    """منوی اصلی؛ دکمه‌ها بر اساس وضعیت و نقش کاربر تغییر می‌کنند."""
    rows: list[list[InlineKeyboardButton]] = []
    if can_register:
        rows.append([_button(texts.BTN_MENU_REGISTER, style=GREEN, callback_data=callbacks.MENU_REGISTER)])
    if has_application:
        rows.append([_button(texts.BTN_MENU_STATUS, callback_data=callbacks.MENU_STATUS)])
    if is_member:
        rows.append([_button(texts.BTN_PROFILE, callback_data=callbacks.MENU_PROFILE)])
    rows.append([
        _button(texts.BTN_FEEDBACK, callback_data=callbacks.FEEDBACK_START),
        _button(texts.BTN_SHOW_RULES, callback_data=callbacks.SHOW_RULES),
    ])
    if is_staff:
        rows.append([
            _button(texts.BTN_ADMIN_PANEL, callback_data=PanelCb().pack()),
            _button(texts.BTN_FB_PANEL, callback_data=FbPanelCb().pack()),
        ])
        rows.append([_button(texts.BTN_USERS, callback_data=UsersCb().pack())])
        tools = [_button(texts.BTN_STATS, callback_data=callbacks.MENU_STATS)]
        if is_admin:
            tools.append(_button(texts.BTN_BROADCAST, callback_data=callbacks.MENU_BROADCAST))
        rows.append(tools)
        if is_admin:
            rows.append([
                _button(texts.BTN_EXPORT, callback_data=callbacks.MENU_EXPORT),
                _button(texts.BTN_ADMIN_AUDIT, callback_data=AuditCb().pack()),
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


def _pagination_row(state: PanelCb | FbPanelCb | UsersCb | NotesCb | AuditCb,
                    pages: int) -> list[InlineKeyboardButton]:
    # در چینش راست‌به‌چپ، «بعدی» سمت چپ و «قبلی» سمت راست است.
    row = []
    if state.page < pages - 1:
        row.append(_panel_button(texts.BTN_PANEL_NEXT, state, page=state.page + 1))
    row.append(_panel_button(
        f"{to_persian_digits(state.page + 1)} / {to_persian_digits(pages)}",
        state, view=callbacks.VIEW_NOOP,
    ))
    if state.page > 0:
        row.append(_panel_button(texts.BTN_PANEL_PREV, state, page=state.page - 1))
    return row


def _filter_chip(icon: str, name: str, value: str, active: bool,
                 state: CallbackData, view: str) -> InlineKeyboardButton:
    """دکمه‌ی فیلتر: بدون انتخاب «🏫 محل»، با انتخاب سبز و «🏫 ● بوعلی…»."""
    text = f"{icon} ● {_short(value)}" if active else f"{icon} {name}"
    return _panel_button(text, state, style=GREEN if active else None, view=view)


def panel_list_keyboard(
    state: PanelCb,
    applications: Sequence[Application],
    pages: int,
    labels: tuple[str, str, str, str],
    *,
    can_export: bool = False,
) -> InlineKeyboardMarkup:
    status_label, place_label, degree_label, resident_label = labels
    has_filter = state.status >= 0 or state.place >= 0 or state.degree >= 0 or state.resident >= 0

    rows: list[list[InlineKeyboardButton]] = [
        [
            _filter_chip("📌", "وضعیت", status_label, state.status >= 0, state, callbacks.VIEW_PICK_STATUS),
            _filter_chip("🏫", "محل", place_label, state.place >= 0, state, callbacks.VIEW_PICK_PLACE),
        ],
        [
            _filter_chip("🎓", "مقطع", degree_label, state.degree >= 0, state, callbacks.VIEW_PICK_DEGREE),
            _filter_chip("📍", "سکونت", resident_label, state.resident >= 0, state,
                         callbacks.VIEW_PICK_RESIDENT),
        ],
    ]
    if applications:
        rows.append([
            _panel_button(texts.number_badge(position), state, view=callbacks.VIEW_DETAIL, arg=app.id)
            for position, app in enumerate(applications, start=1)
        ])
    if pages > 1:
        rows.append(_pagination_row(state, pages))

    footer = [_panel_button(texts.BTN_PANEL_REFRESH, state)]
    if has_filter:
        footer.append(_button(texts.BTN_PANEL_RESET, callback_data=PanelCb().pack()))
    if can_export:
        footer.append(_panel_button(texts.BTN_PANEL_EXPORT, state, view=callbacks.VIEW_EXPORT))
    rows.append(footer)
    rows.append([_button(texts.BTN_FB_PANEL, callback_data=FbPanelCb().pack())])
    rows.append([_button(texts.BTN_HOME, callback_data=callbacks.MENU_HOME)])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def panel_picker_keyboard(
    state: CallbackData, field: str, choices: Sequence[str], selected: int, columns: int = 1,
    *, reset: Mapping[str, int | str] | None = None,
) -> InlineKeyboardMarkup:
    """field نام یکی از فیلدهای state است؛ انتخاب، فیلتر را عوض می‌کند و به لیست برمی‌گردد.

    reset: فیلدهایی که با هر انتخاب به مقدار پیش‌فرض برمی‌گردند (پیش‌فرض: نمای لیست و صفحه‌ی اول).
    """
    back_to_list = {"view": callbacks.VIEW_LIST, "page": 0} if reset is None else dict(reset)

    def pick(label: str, index: int) -> InlineKeyboardButton:
        chosen = index == selected
        return _panel_button(f"● {label}" if chosen else label, state,
                             style=GREEN if chosen else None, **{**back_to_list, field: index})

    rows = [[pick(f"🌐 {texts.PANEL_ALL}", -1)]]
    buttons = [pick(label, index) for index, label in enumerate(choices)]
    rows += [buttons[i:i + columns] for i in range(0, len(buttons), columns)]
    rows.append([_panel_button(texts.BTN_PANEL_BACK, state, view=callbacks.VIEW_LIST)])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _user_link(user_id: int, username: str | None) -> str:
    if username:
        return f"https://t.me/{username}"
    return f"tg://user?id={user_id}"


def _admin_user_tools(user_id: int, target: NoteTarget, target_id: int) -> list[InlineKeyboardButton]:
    return [
        _button(texts.BTN_MESSAGE_VIA_BOT, callback_data=UserMessageCb(user_id=user_id).pack()),
        _button(texts.BTN_ADMIN_NOTES,
                callback_data=NotesCb(target=target, target_id=target_id, view=callbacks.VIEW_OPEN).pack()),
    ]


def panel_detail_keyboard(state: PanelCb, application: Application, *,
                          can_review: bool = True) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    if can_review and application.status is Status.PENDING:
        rows.append([
            _button(texts.BTN_APPROVE, style=GREEN,
                    callback_data=callbacks.ReviewCb(action=callbacks.APPROVE, app_id=application.id).pack()),
            _button(texts.BTN_REJECT, style=RED,
                    callback_data=callbacks.ReviewCb(action=callbacks.REJECT, app_id=application.id).pack()),
        ])
    if can_review:
        rows.append(_admin_user_tools(application.user_id, NoteTarget.APPLICATION, application.id))
    rows.append([_button(texts.BTN_USER_PRIVATE_CHAT, url=_user_link(application.user_id, application.username))])
    rows.append([_panel_button(texts.BTN_PANEL_BACK_TO_LIST, state, view=callbacks.VIEW_LIST)])
    return InlineKeyboardMarkup(inline_keyboard=rows)


# ---------- فهرست کاربران ----------
def users_list_keyboard(state: UsersCb, users: Sequence[BotUser], pages: int, *,
                        status_label: str = "") -> InlineKeyboardMarkup:
    rows = [[
        _filter_chip("📌", "وضعیت", status_label, state.status >= 0, state, callbacks.VIEW_PICK_STATUS),
        _panel_button(texts.BTN_USERS_SEARCH, state, view=callbacks.VIEW_SEARCH),
    ]]
    if state.search:
        rows.append([_panel_button(texts.BTN_USERS_CLEAR_SEARCH, state, search=0, page=0)])
    rows += [
        [_panel_button(texts.user_button_label(user), state, view=callbacks.VIEW_DETAIL, user_id=user.user_id)]
        for user in users
    ]
    if pages > 1:
        rows.append(_pagination_row(state, pages))
    rows.append([_panel_button(texts.BTN_PANEL_REFRESH, state)])
    rows.append([_button(texts.BTN_HOME, callback_data=callbacks.MENU_HOME)])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def user_detail_keyboard(state: UsersCb, user: BotUser, *, is_admin: bool = False) -> InlineKeyboardMarkup:
    rows = [_admin_user_tools(user.user_id, NoteTarget.USER, user.user_id)] if is_admin else []
    rows += [
        [_button(texts.BTN_USER_PRIVATE_CHAT, url=_user_link(user.user_id, user.username))],
        [_panel_button(texts.BTN_PANEL_BACK_TO_LIST, state, view=callbacks.VIEW_LIST, user_id=0)],
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


# ---------- یادداشت‌ها و گزارش فعالیت ----------
def admin_notes_keyboard(state: NotesCb, pages: int) -> InlineKeyboardMarkup:
    rows = [[_panel_button(texts.BTN_ADMIN_ADD_NOTE, state, style=GREEN, view=callbacks.VIEW_ADD)]]
    if pages > 1:
        rows.append(_pagination_row(state, pages))
    rows.append([_panel_button(texts.BTN_PANEL_REFRESH, state)])
    rows.append([_button(texts.BTN_HOME, callback_data=callbacks.MENU_HOME)])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def audit_keyboard(state: AuditCb, pages: int) -> InlineKeyboardMarkup:
    rows = [_pagination_row(state, pages)] if pages > 1 else []
    rows.append([_panel_button(texts.BTN_PANEL_REFRESH, state)])
    rows.append([_button(texts.BTN_HOME, callback_data=callbacks.MENU_HOME)])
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


def feedback_detail_keyboard(state: FbPanelCb, feedback: Feedback, *,
                             can_act: bool = True) -> InlineKeyboardMarkup:
    rows = [_feedback_actions(feedback)] if can_act else []
    rows.append([_panel_button(texts.BTN_PANEL_BACK_TO_LIST, state, view=callbacks.VIEW_LIST)])
    return InlineKeyboardMarkup(inline_keyboard=rows)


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
        rows.append(_pagination_row(state, pages))
    footer = [_panel_button(texts.BTN_PANEL_REFRESH, state)]
    if has_filter:
        footer.append(_button(texts.BTN_PANEL_RESET, callback_data=FbPanelCb().pack()))
    rows.append(footer)
    rows.append([_button(texts.BTN_APPLICATIONS_PANEL, callback_data=PanelCb().pack())])
    rows.append([_button(texts.BTN_HOME, callback_data=callbacks.MENU_HOME)])
    return InlineKeyboardMarkup(inline_keyboard=rows)


# ---------- ویرایش پروفایل ----------
def profile_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [_button(texts.BTN_EDIT_SKILLS, callback_data=callbacks.EDIT_SKILLS)],
        [_button(texts.BTN_EDIT_LINKS, callback_data=callbacks.EDIT_LINKS)],
        [_button(texts.BTN_HOME, callback_data=callbacks.MENU_HOME)],
    ])


def profile_edit_keyboard(*, can_clear: bool) -> InlineKeyboardMarkup:
    rows = []
    if can_clear:
        rows.append([_button(texts.BTN_CLEAR_LINKS, callback_data=callbacks.CLEAR_LINKS)])
    rows.append(_nav_row(can_go_back=False))
    return InlineKeyboardMarkup(inline_keyboard=rows)


# ---------- آمار ----------
_STATS_STATUS_LABELS = ("🌐 همه", "🟣 در انتظار", "🟢 تأییدشده", "🔴 ردشده")
_STATS_PERIOD_LABELS = ("📅 هفتگی", "🗓 ماهانه")


def stats_keyboard(state: StatsCb) -> InlineKeyboardMarkup:
    def chip(label: str, selected: bool, **changes: int) -> InlineKeyboardButton:
        return _panel_button(label, state, style=GREEN if selected else None, **changes)

    status_row = [
        chip(label, state.status == index - 1, status=index - 1)
        for index, label in enumerate(_STATS_STATUS_LABELS)
    ]
    period_row = [
        chip(label, state.period == index, period=index) for index, label in enumerate(_STATS_PERIOD_LABELS)
    ]
    return InlineKeyboardMarkup(inline_keyboard=[
        status_row[:2], status_row[2:], period_row,
        [_panel_button(texts.BTN_PANEL_REFRESH, state)],
        [_button(texts.BTN_ADMIN_PANEL, callback_data=PanelCb().pack()),
         _button(texts.BTN_HOME, callback_data=callbacks.MENU_HOME)],
    ])


# ---------- خروجی ----------
def export_format_keyboard(state: PanelCb | None = None) -> InlineKeyboardMarkup:
    """فرمت خروجی؛ فیلترهای پنل (اگر باشد) داخل خودِ دکمه‌ها نگه داشته می‌شود."""
    filters = {} if state is None else {
        "status": state.status, "place": state.place, "degree": state.degree, "resident": state.resident,
    }
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            _button(texts.BTN_EXPORT_XLSX, style=GREEN,
                    callback_data=ExportCb(fmt=callbacks.EXPORT_XLSX, **filters).pack()),
            _button(texts.BTN_EXPORT_CSV,
                    callback_data=ExportCb(fmt=callbacks.EXPORT_CSV, **filters).pack()),
        ],
        [_button(texts.BTN_HOME, callback_data=callbacks.MENU_HOME)],
    ])


# ---------- پیام همگانی ----------
def broadcast_audience_keyboard(state: BcCb, labels: tuple[str, str, str, str], *,
                                can_compose: bool, scheduled_count: int = 0) -> InlineKeyboardMarkup:
    place_label, degree_label, level_label, resident_label = labels
    has_filter = state.place >= 0 or state.degree >= 0 or state.level >= 0 or state.resident >= 0
    rows: list[list[InlineKeyboardButton]] = [
        [
            _filter_chip("🏫", "محل", place_label, state.place >= 0, state, callbacks.VIEW_PICK_PLACE),
            _filter_chip("🎓", "مقطع", degree_label, state.degree >= 0, state, callbacks.VIEW_PICK_DEGREE),
        ],
        [
            _filter_chip("🎯", "سطح", level_label, state.level >= 0, state, callbacks.VIEW_PICK_LEVEL),
            _filter_chip("📍", "سکونت", resident_label, state.resident >= 0, state,
                         callbacks.VIEW_PICK_RESIDENT),
        ],
    ]
    if can_compose:
        rows.append([_panel_button(texts.BTN_BC_COMPOSE, state, style=GREEN, view=callbacks.VIEW_COMPOSE)])
    if has_filter:
        rows.append([_button(texts.BTN_PANEL_RESET, callback_data=BcCb().pack())])
    if scheduled_count > 0:
        label = f"{texts.BTN_BC_SCHEDULED} ({to_persian_digits(scheduled_count)})"
        rows.append([_button(label, callback_data=BcSchedCb().pack())])
    rows.append([_button(texts.BTN_HOME, callback_data=callbacks.MENU_HOME)])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def broadcast_confirm_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [_button(texts.BTN_BC_CONFIRM, style=GREEN, callback_data=callbacks.BC_CONFIRM)],
        [_button(texts.BTN_BC_SCHEDULE, callback_data=callbacks.BC_SCHEDULE)],
        _nav_row(can_go_back=False),
    ])


def schedule_time_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [_button(texts.BTN_BC_TOMORROW_MORNING, callback_data=callbacks.BC_TOMORROW_MORNING),
         _button(texts.BTN_BC_TOMORROW_EVENING, callback_data=callbacks.BC_TOMORROW_EVENING)],
        _nav_row(can_go_back=False),
    ])


def schedule_confirm_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [_button(texts.BTN_BC_SCHEDULE_OK, style=GREEN, callback_data=callbacks.BC_SCHEDULE_OK)],
        _nav_row(can_go_back=False),
    ])


def scheduled_list_keyboard(items: Sequence[Any]) -> InlineKeyboardMarkup:
    """هر آیتم یک دکمه‌ی لغو دارد (items: ScheduledBroadcast)."""
    rows = [
        [_button(f"🗑 لغو {texts.number_badge(position)}", style=RED,
                 callback_data=BcSchedCb(action=callbacks.BCS_CANCEL, arg=item.id).pack())]
        for position, item in enumerate(items, start=1)
    ]
    rows.append([_button(texts.BTN_PANEL_BACK, callback_data=BcCb().pack())])
    rows.append([_button(texts.BTN_HOME, callback_data=callbacks.MENU_HOME)])
    return InlineKeyboardMarkup(inline_keyboard=rows)


# ---------- یادآوری درخواست‌های معطل ----------
def reminder_keyboard(apps: Sequence[Application]) -> InlineKeyboardMarkup:
    """شماره‌ی هر درخواست را باز می‌کند (حداکثر ۵ دکمه در هر ردیف)."""
    badges = [
        _button(texts.number_badge(position),
                callback_data=PanelCb(view=callbacks.VIEW_DETAIL, status=0, arg=app.id).pack())
        for position, app in enumerate(apps, start=1)
    ]
    rows = [badges[i:i + 5] for i in range(0, len(badges), 5)]
    rows.append([_button(texts.BTN_REMINDER_ALL, style=GREEN, callback_data=PanelCb(status=0).pack())])
    return InlineKeyboardMarkup(inline_keyboard=rows)
