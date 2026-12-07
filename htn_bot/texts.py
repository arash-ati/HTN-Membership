"""همه‌ی متن‌های ربات در یک جا (لحن: رسمی، کوتاه و صمیمی)."""
from __future__ import annotations

import html
from collections.abc import Sequence

from . import audience
from .callbacks import BcCb
from .dates import format_datetime, to_persian_digits
from .models import (
    AdminNote, Application, AuditAction, AuditEntry, BotUser, Feedback, FeedbackKind, FeedbackStatus,
    Field, NoteTarget, Status,
)

_RULE = "┄┄┄┄┄┄┄┄┄┄┄┄┄┄"

# ---------- دکمه‌ها ----------
BTN_MENU_REGISTER = "📝 ثبت درخواست عضویت"
BTN_MENU_STATUS = "📋 وضعیت درخواست من"
BTN_FEEDBACK = "💬 پیشنهاد و انتقاد"
BTN_SHOW_RULES = "📜 قوانین"
BTN_HOME = "🏠 منوی اصلی"
BTN_ADMIN_PANEL = "🗂 پنل مدیریت"
BTN_ACCEPT_TERMS = "✅ می‌پذیرم و ادامه می‌دهم"
BTN_BACK = "🔙 قبلی"
BTN_CANCEL = "✖️ انصراف"
BTN_SKIP = "⏭ ندارم"
BTN_CONFIRM_SUBMIT = "✅ تأیید و ارسال"
BTN_RESTART = "🔄 از نو"
BTN_APPROVE = "✅ تأیید"
BTN_REJECT = "❌ رد"
BTN_CONTACT = "📱 ارسال شماره‌ی من"
BTN_CONTACT_SKIP = "⏭ فعلاً نه"

# ---------- منوی اصلی ----------
WELCOME = (
    "سلام و خوش آمدید 🌿\n"
    "<b>Hamadan Tech Network</b>\n"
    "<i>Learn · Build · Connect · Grow</i>\n\n"
    "لطفاً از منوی زیر ادامه دهید."
)
MENU_HINT = "🏠 <b>منوی اصلی</b>\nلطفاً از گزینه‌های زیر استفاده کنید."
STALE_BUTTON = "این دکمه دیگر فعال نیست. از منوی اصلی ادامه دهید."
CANCELLED = "فرآیند لغو شد."
NOTHING_TO_CANCEL = "فرآیند فعالی وجود ندارد."
ALREADY_APPLIED = "درخواست شما پیش‌تر ثبت شده است. وضعیت آن را از منوی اصلی ببینید."
NO_APPLICATION = "هنوز درخواستی ثبت نکرده‌اید."

RULES = """📜 <b>قوانین HTN</b>

🎯 <b>هدف</b>
کامیونیتی تخصصی مهندسی کامپیوتر و نرم‌افزار همدان؛ با هدف یادگیری، تبادل تجربه، اجرای پروژه‌های مشترک، برگزاری ایونت و کارگاه‌های تخصصی، معرفی منابع آموزشی و ایجاد فرصت‌های شغلی و همکاری.

⚖️ <b>شرایط عضویت</b>
• عضویت رایگان است.
• ویژه افراد بومی یا ساکن همدان؛ محصلان، دانشجویان و فارغ‌التحصیلان رشته کامپیوتر و مهندسی نرم‌افزار.
• درخواست‌ها از طریق پرسش‌نامه بررسی و توسط مدیریت تأیید می‌شوند.
• فضای کامیونیتی تخصصی است و با نظارت مدیران اداره می‌شود.
• اشتراک‌گذاری کتاب، منابع آموزشی، ابزارها، مهارت‌ها و سورس‌کدهای مفید آزاد است.

💙 خوشحال می‌شویم عضوی از این شبکه تخصصی باشید!

<b>Learn · Build · Connect · Grow</b>"""

def my_status(app: Application) -> str:
    number, when = to_persian_digits(app.id), format_datetime(app.created_at)
    if app.status is Status.APPROVED:
        body = "تأیید شده است. به HTN خوش آمدید! 🎉"
    elif app.status is Status.REJECTED:
        body = "این بار تأیید نشد. می‌توانید دوباره درخواست دهید."
    else:
        body = "در حال بررسی است. ⏳"
    return f"{STATUS_ICONS[app.status]} <b>درخواست #{number}</b>\n{body}\n📅 {when}{_rejection_details(app)}"


# ---------- مراحل پرسش‌نامه ----------
ASK_NAME = "👤 <b>نام و نام خانوادگی</b> خود را بنویسید:"
ASK_DEGREE = "🎓 <b>مقطع تحصیلی</b> شما؟"
ASK_FIELD = "💼 <b>رشته یا حوزه‌ی فعالیت</b> شما؟\n<i>مثلاً: مهندسی نرم‌افزار، گرافیک</i>"
ASK_PLACE = "🏫 در کدام <b>دانشگاه یا مجموعه</b> تحصیل یا فعالیت می‌کنید؟"
ASK_PLACE_CUSTOM = "🏫 نام <b>دانشگاه یا محل فعالیت</b> را بنویسید:"
ASK_RESIDENT = "📍 آیا <b>ساکن همدان</b> هستید؟"
ASK_SKILLS = "🛠 با چه <b>مهارت‌ها و ابزارهایی</b> کار می‌کنید؟\n<i>مثلاً: React، Python، Figma</i>"
ASK_EXPERIENCE = "🎯 <b>سطح تجربه</b> شما؟"
ASK_LINKS = "🔗 لینک <b>گیت‌هاب، لینکدین یا نمونه‌کار</b> (اختیاری)"
ASK_BENEFIT = "💡 چگونه می‌توانید به <b>رشد HTN</b> کمک کنید؟"
SKIPPED_ANSWER = "ندارم"

USE_BUTTONS = "⚠️ لطفاً از دکمه‌های پیام قبل استفاده کنید."
USE_TEXT = "⚠️ لطفاً پاسخ را به‌صورت متن ارسال کنید."


def too_long(limit: int) -> str:
    return f"⚠️ متن طولانی است؛ حداکثر {to_persian_digits(limit)} کاراکتر."


def progress(step: int, total: int) -> str:
    """نوار پیشرفت بنفش؛ مثلاً «مرحله‌ی ۳ از ۹»."""
    bar = "🟣" * step + "▫️" * (total - step)
    return f"{bar}\n<b>مرحله‌ی {to_persian_digits(step)} از {to_persian_digits(total)}</b>"


def echo_answer(question_html: str, answer: str) -> str:
    """پرسش همراه با پاسخ انتخاب‌شده (پس از زدن دکمه)."""
    return f"{question_html}\n\n✔️ <b>{html.escape(answer)}</b>"


SUMMARY_HINT = "اگر همه‌چیز درست است، تأیید و ارسال کنید."
_SUMMARY_LABELS = (
    (Field.NAME, "نام", False),
    (Field.DEGREE, "مقطع", False),
    (Field.FIELD, "رشته", False),
    (Field.PLACE, "محل", False),
    (Field.RESIDENT, "سکونت", False),
    (Field.SKILLS, "مهارت‌ها", True),
    (Field.EXPERIENCE, "سطح", False),
    (Field.LINKS, "لینک‌ها", True),
    (Field.BENEFIT, "زمینه‌ی همکاری", True),
)


def render_summary(answers: dict[str, str]) -> str:
    lines = ["📋 <b>مرور نهایی</b>", _RULE]
    for key, label, own_line in _SUMMARY_LABELS:
        value = html.escape(answers.get(key) or "-")
        lines.append(f"<b>{label}:</b>\n{value}" if own_line else f"<b>{label}:</b> {value}")
    lines += [_RULE, SUMMARY_HINT]
    return "\n".join(lines)


def submitted(application_id: int) -> str:
    return (
        "✅ <b>درخواست شما ثبت شد.</b>\n"
        f"شماره‌ی پیگیری: <b>{to_persian_digits(application_id)}</b>\n"
        "نتیجه را از همین‌جا به شما اطلاع می‌دهیم. 🌱"
    )


# ---------- نتیجه‌ی بررسی (برای کاربر) ----------
def approved(invite_link: str, expire_days: int) -> str:
    return (
        "🎉 <b>خوش آمدید!</b> درخواست شما تأیید شد.\n\n"
        f"🔗 لینک ورود (یک‌بارمصرف، {to_persian_digits(expire_days)} روز اعتبار):\n{invite_link}"
    )


REJECTED = (
    "درخواست شما در این مرحله تأیید نشد. 🙏\n"
    "برای راهنمایی می‌توانید با مدیران در ارتباط باشید."
)


def _rejection_details(app: Application) -> str:
    if app.status is Status.REJECTED and app.rejection_reason:
        return f"\n\n📝 <b>دلیل رد:</b>\n{html.escape(app.rejection_reason)}"
    return ""


def rejected(app: Application) -> str:
    return f"{REJECTED}{_rejection_details(app)}"


# ---------- شماره‌ی تماس ----------
CONTACT_REQUEST = (
    "📱 <b>شماره‌ی تماس</b> (اختیاری)\n"
    "برای هماهنگی رویدادها؛ فقط مدیران آن را می‌بینند."
)
CONTACT_SAVED = "✅ ثبت شد. سپاسگزاریم."
CONTACT_SKIPPED = "بسیار خوب. 🌱"
CONTACT_NOT_OWN = "⚠️ لطفاً فقط شماره‌ی خودتان را با دکمه‌ی زیر ارسال کنید."
CONTACT_MEMBERS_ONLY = "این بخش ویژه‌ی اعضای تأییدشده است."


def contact_notification(full_name: str, username: str | None, user_id: int, phone: str) -> str:
    return (
        "📱 <b>شماره‌ی تماس جدید</b>\n"
        f"👤 {html.escape(full_name)} | {_mention(username)}\n"
        f"🆔 <code>{user_id}</code>\n"
        f"☎️ <code>{html.escape(phone)}</code>"
    )


# ---------- ادمین ----------
ADMIN_NOT_FOUND = "درخواست یافت نشد."
ADMIN_ALREADY_REVIEWED = "این درخواست پیش‌تر بررسی شده است."
ADMIN_INVITE_FAILED = "ساخت لینک دعوت ممکن نشد. دسترسی ادمین بودن ربات در گروه را بررسی کنید."
ADMIN_APPROVED_TOAST = "تأیید شد."
ADMIN_REJECTED_TOAST = "رد شد."
ADMIN_DELIVERY_FAILED = "⚠️ ارسال پیام به کاربر ممکن نشد (احتمالاً ربات را مسدود کرده است)."
ADMIN_CONTACT_USAGE = "نحوه‌ی استفاده: <code>/contact USER_ID</code>"
ADMIN_CONTACT_NOT_FOUND = "شماره‌ای برای این کاربر ثبت نشده است."
BTN_MESSAGE_VIA_BOT = "✉️ ارسال پیام با ربات"
ADMIN_MESSAGE_SENT = "✅ پیام برای کاربر ارسال شد."


def ask_rejection_reason(app_id: int, limit: int) -> str:
    return (
        f"✍️ <b>دلیل رد درخواست #{app_id}</b> را بنویسید.\n"
        f"با ارسال متن، درخواست رد می‌شود و دلیل برای متقاضی فرستاده می‌شود. "
        f"حداکثر {to_persian_digits(limit)} کاراکتر."
    )


def ask_user_message(user: BotUser, limit: int) -> str:
    return (
        "✍️ <b>پیام از طرف تیم مدیریت</b>\n"
        f"گیرنده: {html.escape(user.full_name or '-')} · <code>{user.user_id}</code>\n\n"
        f"متن را بنویسید تا ربات آن را برای کاربر بفرستد (حداکثر {to_persian_digits(limit)} کاراکتر)."
    )


def message_from_admin(body: str) -> str:
    return f"✉️ <b>پیام تیم مدیریت HTN</b>\n\n{html.escape(body)}"


def verdict(approved_: bool, reviewer: str) -> str:
    mark = "✅ تأیید شد" if approved_ else "❌ رد شد"
    return f"{mark} توسط {html.escape(reviewer)}"


# ---------- کارت درخواست (برای ادمین) ----------
# رنگ بلاک‌های نقل‌قول (blockquote) را تلگرام از «رنگ نام ربات» برمی‌دارد و از کد قابل تغییر نیست؛
# برای همین پالت بنفش/سبز با ایموجی و دکمه‌های رنگی ساخته شده است.
_NUMBER_BADGES = ("1️⃣", "2️⃣", "3️⃣", "4️⃣", "5️⃣", "6️⃣", "7️⃣", "8️⃣", "9️⃣")

STATUS_ICONS = {Status.PENDING: "🟣", Status.APPROVED: "🟢", Status.REJECTED: "🔴"}
STATUS_TITLES = {Status.PENDING: "در انتظار", Status.APPROVED: "تأییدشده", Status.REJECTED: "ردشده"}


def _mention(username: str | None) -> str:
    return f"@{html.escape(username)}" if username else "-"


def _answer(app: Application, key: str) -> str:
    return html.escape(app.answers.get(key) or "-")


def _display_name(app: Application) -> str:
    return html.escape(app.answers.get(Field.NAME) or app.full_name or "-")


def _when(app: Application) -> str:
    return format_datetime(app.created_at) if app.created_at else "-"


def number_badge(position: int) -> str:
    """۱ تا ۹ → ایموجی عددی؛ بالاتر → رقم فارسی."""
    if 1 <= position <= len(_NUMBER_BADGES):
        return _NUMBER_BADGES[position - 1]
    return to_persian_digits(position)


def _application_profile_sections(app: Application) -> list[list[str]]:
    return [
        [
            f"🎓 <b>مقطع:</b> {_answer(app, Field.DEGREE)}",
            f"💼 <b>رشته:</b> {_answer(app, Field.FIELD)}",
            f"🏫 <b>محل:</b> {_answer(app, Field.PLACE)}",
            f"📍 <b>سکونت:</b> {_answer(app, Field.RESIDENT)}",
            f"🎯 <b>سطح:</b> {_answer(app, Field.EXPERIENCE)}",
            f"🔗 <b>لینک‌ها:</b> {_answer(app, Field.LINKS)}",
        ],
        ["🛠 <b>مهارت‌ها</b>", _answer(app, Field.SKILLS)],
        ["💡 <b>زمینه‌ی همکاری</b>", _answer(app, Field.BENEFIT)],
    ]


def render_application(app: Application, *, show_status: bool = False, phone: str | None = None) -> str:
    """کارت کامل یک درخواست؛ برای اعلان ادمین‌ها و نمای جزئیات پنل."""
    status = f"   {STATUS_ICONS[app.status]} <b>{STATUS_TITLES[app.status]}</b>" if show_status else ""
    identity = [
        f"👤 <b>{_display_name(app)}</b>{status}",
        f"💬 {_mention(app.username)}  ·  🆔 <code>{app.user_id}</code>",
        f"📅 {_when(app)}",
    ]
    if phone:
        identity.append(f"📱 <code>{html.escape(phone)}</code>")

    sections = [
        [f"🟣 <b>درخواست عضویت #{app.id}</b>"],
        identity,
        *_application_profile_sections(app),
    ]
    return f"\n{_RULE}\n".join("\n".join(section) for section in sections)


# ---------- پنل مدیریت ----------
PANEL_ALL = "همه"
PANEL_EMPTY = "📭 موردی با این فیلتر یافت نشد."
PANEL_NOT_FOUND = "درخواست یافت نشد."
PANEL_PICK_STATUS = "🟣 <b>وضعیت درخواست‌ها</b>؟"
PANEL_PICK_PLACE = "🟣 <b>دانشگاه یا محل فعالیت</b>؟"
PANEL_PICK_DEGREE = "🟣 <b>مقطع تحصیلی</b>؟"
PANEL_PICK_LEVEL = "🟣 <b>سطح تجربه</b>؟"
PANEL_PICK_RESIDENT = "🟣 <b>وضعیت سکونت</b>؟"
BTN_PANEL_RESET = "♻️ پاک‌کردن فیلترها"
BTN_PANEL_REFRESH = "🔄 بروزرسانی"
BTN_PANEL_BACK = "🔙 بازگشت"
BTN_PANEL_BACK_TO_LIST = "🔙 بازگشت به فهرست"
BTN_PANEL_PREV = "▶️ قبلی"
BTN_PANEL_NEXT = "بعدی ◀️"


def render_panel_item(position: int, app: Application) -> str:
    return "\n".join([
        f"{number_badge(position)} <b>{_display_name(app)}</b>  {STATUS_ICONS[app.status]}",
        f"🎓 {_answer(app, Field.DEGREE)}  ·  🏫 {_answer(app, Field.PLACE)}",
        f"📅 {_when(app)}  ·  💬 {_mention(app.username)}",
    ])


def render_panel(
    *,
    counts: dict[Status, int],
    active_filters: Sequence[str],
    total: int,
    page: int,
    pages: int,
    applications: Sequence[Application],
) -> str:
    def stat(status: Status) -> str:
        title = STATUS_TITLES[status]
        return f"{STATUS_ICONS[status]} {title}: <b>{to_persian_digits(counts.get(status, 0))}</b>"

    filters = "  ·  ".join(active_filters) if active_filters else "بدون فیلتر"
    header = "\n".join([
        "🟣 <b>پنل مدیریت HTN</b>",
        _RULE,
        "   ".join(stat(status) for status in STATUS_ICONS),
        f"🔎 <b>فیلتر:</b> {html.escape(filters)}",
        f"📄 {to_persian_digits(total)} مورد  ·  صفحه {to_persian_digits(page + 1)} از {to_persian_digits(pages)}",
        _RULE,
    ])
    if not applications:
        return f"{header}\n{PANEL_EMPTY}"
    items = [render_panel_item(position, app) for position, app in enumerate(applications, start=1)]
    return f"{header}\n" + f"\n{_RULE}\n".join(items)


def render_detail(app: Application, phone: str | None = None, *, show_reason: bool = False) -> str:
    card = render_application(app, show_status=True, phone=phone)
    return f"{card}{_rejection_details(app)}" if show_reason else card


# ---------- فهرست کاربران ----------
BTN_USERS = "👥 فهرست کاربران"
BTN_USER_PRIVATE_CHAT = "💬 باز کردن گفت‌وگوی خصوصی"
BTN_USERS_SEARCH = "🔎 جستجو"
BTN_USERS_CLEAR_SEARCH = "✖️ پاک‌کردن جستجو"
USERS_EMPTY = "📭 هنوز کاربری برای نمایش وجود ندارد."
USERS_NOT_FOUND = "کاربر یافت نشد."
USERS_NO_APPLICATION = "این کاربر هنوز درخواست عضویت ثبت نکرده است."
USERS_PICK_STATUS = "📌 <b>وضعیت آخرین درخواست عضویت</b>؟"
USERS_SEARCH_PROMPT = "🔎 نام، نام کاربری یا آیدی عددی کاربر را بنویسید:"
USERS_SEARCH_EXPIRED = "این جستجو دیگر فعال نیست. دوباره جستجو کنید."
USERS_STATUS_LABELS = (
    *(STATUS_TITLES[status] for status in audience.STATUS_FILTERS),
    "بدون درخواست",
)


def render_users_list(*, total: int, page: int, pages: int, status: str | None = None, query: str = "") -> str:
    lines = [
        "👥 <b>فهرست کاربران</b>",
        _RULE,
    ]
    if status:
        lines.append(f"📌 <b>وضعیت:</b> {status}")
    if query:
        lines.append(f"🔎 <b>جستجو:</b> {html.escape(query)}")
    empty = PANEL_EMPTY if status or query else USERS_EMPTY
    lines += [
        f"📄 {to_persian_digits(total)} کاربر  ·  صفحه {to_persian_digits(page + 1)} از {to_persian_digits(pages)}",
        "برای مشاهده‌ی جزئیات، کاربر را انتخاب کنید." if total else empty,
    ]
    return "\n".join(lines)


def user_button_label(user: BotUser) -> str:
    name = " ".join(user.full_name.split()) or "-"
    identifier = f"@{user.username}" if user.username else str(user.user_id)
    return f"{name} · {identifier}"


def render_user_detail(user: BotUser, app: Application | None, phone: str | None = None,
                       *, show_reason: bool = False) -> str:
    identity = [
        f"👤 <b>نام تلگرام:</b> {html.escape(user.full_name or '-')}",
        f"💬 <b>نام کاربری:</b> {_mention(user.username)}",
        f"🆔 <b>آیدی تلگرام:</b> <code>{user.user_id}</code>",
    ]
    if phone:
        identity.append(f"📱 <code>{html.escape(phone)}</code>")

    sections = [["👤 <b>جزئیات کاربر</b>"], identity]
    if app is None:
        sections.append([USERS_NO_APPLICATION])
    else:
        sections += [
            [
                f"{STATUS_ICONS[app.status]} <b>درخواست عضویت #{app.id}</b>  ·  {STATUS_TITLES[app.status]}",
                f"📝 <b>نام در فرم:</b> {_display_name(app)}",
                f"📅 {_when(app)}",
            ],
            *_application_profile_sections(app),
        ]
    card = f"\n{_RULE}\n".join("\n".join(section) for section in sections)
    return f"{card}{_rejection_details(app)}" if show_reason and app else card


# ---------- یادداشت‌های داخلی ----------
BTN_ADMIN_NOTES = "🗒 یادداشت‌های داخلی"
BTN_ADMIN_ADD_NOTE = "➕ افزودن یادداشت"
ADMIN_NOTES_EMPTY = "📭 هنوز یادداشتی ثبت نشده است."
ADMIN_NOTE_SAVED = "✅ یادداشت داخلی ثبت شد."


def _note_target(target: NoteTarget, target_id: int) -> str:
    if target is NoteTarget.APPLICATION:
        return f"درخواست #{target_id}"
    return f"کاربر <code>{target_id}</code>"


def ask_admin_note(target: NoteTarget, target_id: int, limit: int) -> str:
    return (
        f"✍️ یادداشت برای {_note_target(target, target_id)} را بنویسید.\n"
        f"فقط ادمین‌ها آن را می‌بینند (حداکثر {to_persian_digits(limit)} کاراکتر)."
    )


def render_admin_notes(target: NoteTarget, target_id: int, notes: Sequence[AdminNote],
                       *, page: int, pages: int) -> str:
    header = (
        f"🗒 <b>یادداشت‌های داخلی</b> · {_note_target(target, target_id)}\n"
        f"صفحه {to_persian_digits(page + 1)} از {to_persian_digits(pages)}"
    )
    items = [
        f"👤 <code>{note.author_id}</code>  ·  📅 {format_datetime(note.created_at)}\n{html.escape(note.body)}"
        for note in notes
    ]
    return f"\n{_RULE}\n".join([header, *(items or [ADMIN_NOTES_EMPTY])])


# ---------- گزارش فعالیت ادمین‌ها ----------
BTN_ADMIN_AUDIT = "🧾 گزارش فعالیت ادمین‌ها"
AUDIT_EMPTY = "📭 هنوز فعالیتی ثبت نشده است."
_AUDIT_TITLES = {
    AuditAction.APPLICATION_APPROVED: "✅ تأیید درخواست",
    AuditAction.APPLICATION_REJECTED: "❌ رد درخواست",
    AuditAction.APPROVAL_REVERTED: "↩️ بازگشت درخواست به «در انتظار» (خطای ساخت لینک)",
    AuditAction.APPLICATION_NOTE_ADDED: "🗒 افزودن یادداشت به درخواست",
    AuditAction.USER_NOTE_ADDED: "🗒 افزودن یادداشت به کاربر",
    AuditAction.USER_MESSAGED: "✉️ ارسال پیام به کاربر",
    AuditAction.USER_MESSAGE_FAILED: "⚠️ ارسال ناموفق پیام به کاربر",
    AuditAction.FEEDBACK_REVIEWED: "✅ بررسی پیشنهاد یا انتقاد",
    AuditAction.FEEDBACK_REPLIED: "💬 پاسخ به پیشنهاد یا انتقاد",
    AuditAction.BROADCAST_NOW: "📢 شروع ارسال پیام همگانی فوری",
    AuditAction.BROADCAST_SCHEDULED: "⏰ ثبت پیام همگانی زمان‌بندی‌شده",
    AuditAction.BROADCAST_CANCELLED: "🗑 لغو پیام همگانی زمان‌بندی‌شده",
    AuditAction.BROADCAST_SENT: "📢 پایان ارسال پیام همگانی زمان‌بندی‌شده",
    AuditAction.BROADCAST_MISSED: "⌛ زمان ارسال پیام همگانی گذشت",
    AuditAction.BROADCAST_INTERRUPTED: "⚠️ ارسال پیام همگانی قطع شد",
}


def render_audit_log(entries: Sequence[AuditEntry], *, page: int, pages: int, total: int) -> str:
    header = (
        f"<b>{BTN_ADMIN_AUDIT}</b>\n"
        f"{to_persian_digits(total)} رویداد  ·  صفحه {to_persian_digits(page + 1)} از {to_persian_digits(pages)}"
    )
    items = []
    for entry in entries:
        target = f" · <code>{entry.target_id}</code>" if entry.target_id is not None else ""
        items.append(
            f"<b>{_AUDIT_TITLES[entry.action]}</b>{target}\n"
            f"ادمین: <code>{entry.actor_id}</code>  ·  📅 {format_datetime(entry.created_at)}"
        )
    return f"\n{_RULE}\n".join([header, *(items or [AUDIT_EMPTY])])


# ---------- پیشنهاد و انتقاد (کاربران) ----------
FEEDBACK_KIND_LABELS = {
    FeedbackKind.SUGGESTION: "💡 پیشنهاد",
    FeedbackKind.CRITICISM: "📣 انتقاد",
    FeedbackKind.PROBLEM: "🐞 گزارش مشکل",
}
FEEDBACK_INTRO = "💬 <b>پیشنهاد و انتقاد</b>\nنوع پیام را انتخاب کنید:"
FEEDBACK_FINISH_FORM_FIRST = "ابتدا فرم عضویت را کامل کنید یا انصراف دهید."
FEEDBACK_THANKS = "🙏 <b>سپاسگزاریم!</b> پیام شما برای مدیران ارسال شد."


def feedback_limit_reached(limit: int) -> str:
    return (
        f"⚠️ در ۲۴ ساعت گذشته به سقف مجاز ({to_persian_digits(limit)} پیام) رسیده‌اید. "
        "لطفاً بعداً تلاش کنید."
    )


def ask_feedback_text(kind: FeedbackKind, limit: int) -> str:
    return (
        f"✍️ <b>{FEEDBACK_KIND_LABELS[kind]}</b>\n"
        f"پیام خود را بنویسید:\n<i>حداکثر {to_persian_digits(limit)} کاراکتر</i>"
    )


def feedback_too_short(minimum: int) -> str:
    return f"⚠️ پیام کوتاه است؛ حداقل {to_persian_digits(minimum)} کاراکتر بنویسید."


def feedback_reply_to_user(kind: FeedbackKind, original: str, reply: str) -> str:
    snippet = html.escape(original if len(original) <= 150 else f"{original[:149]}…")
    return (
        f"💬 <b>پاسخ تیم مدیریت به {FEEDBACK_KIND_LABELS[kind]} شما</b>\n"
        f"{_RULE}\n{html.escape(reply)}\n{_RULE}\n"
        f"📝 پیام شما: {snippet}"
    )


# ---------- پیشنهاد و انتقاد (ادمین) ----------
FB_STATUS_ICONS = {FeedbackStatus.NEW: "🟣", FeedbackStatus.DONE: "🟢"}
FB_STATUS_TITLES = {FeedbackStatus.NEW: "جدید", FeedbackStatus.DONE: "بررسی‌شده"}
BTN_FB_DONE = "✅ بررسی شد"
BTN_FB_REPLY = "💬 پاسخ"
BTN_FB_PANEL = "💬 پیشنهادها و انتقادها"
BTN_APPLICATIONS_PANEL = "🗂 درخواست‌های عضویت"
FB_EMPTY = "📭 موردی با این فیلتر یافت نشد."
FB_NOT_FOUND = "پیام یافت نشد."
FB_ALREADY_DONE = "این پیام پیش‌تر بررسی شده است."
FB_MARKED_DONE_TOAST = "به‌عنوان «بررسی‌شده» علامت‌گذاری شد."
FB_PICK_KIND = "🟣 <b>نوع پیام</b>؟"
FB_PICK_STATUS = "🟣 <b>وضعیت پیام‌ها</b>؟"
FB_REPLY_PROMPT = "✍️ پاسخ خود را بنویسید تا برای کاربر ارسال شود:"
FB_REPLY_SENT = "✅ پاسخ ارسال شد."
FB_REPLY_FAILED = "⚠️ ارسال پاسخ ممکن نشد (احتمالاً کاربر ربات را مسدود کرده است)."


def _fb_author(fb: Feedback) -> list[str]:
    if fb.anonymous:
        return ["🕶 <b>ناشناس</b>"]
    return [
        f"👤 <b>{html.escape(fb.full_name or '-')}</b>",
        f"💬 {_mention(fb.username)}  ·  🆔 <code>{fb.user_id}</code>",
    ]


def render_feedback(fb: Feedback) -> str:
    """کارت کامل یک پیام؛ برای اعلان ادمین‌ها و نمای جزئیات پنل."""
    status = f"{FB_STATUS_ICONS[fb.status]} <b>{FB_STATUS_TITLES[fb.status]}</b>"
    sections = [
        [f"{FB_STATUS_ICONS[fb.status]} <b>{FEEDBACK_KIND_LABELS[fb.kind]} #{fb.id}</b>"],
        [*_fb_author(fb), f"📅 {format_datetime(fb.created_at)}", f"📌 {status}"],
        [html.escape(fb.body)],
    ]
    return f"\n{_RULE}\n".join("\n".join(section) for section in sections)


def render_feedback_item(position: int, fb: Feedback) -> str:
    flat = " ".join(fb.body.split())
    snippet = html.escape(flat if len(flat) <= 120 else f"{flat[:119]}…")
    author = (
        "🕶 ناشناس" if fb.anonymous
        else f"👤 {html.escape(fb.full_name or '-')}  ·  💬 {_mention(fb.username)}  ·  🆔 <code>{fb.user_id}</code>"
    )
    return "\n".join([
        f"{number_badge(position)} <b>{FEEDBACK_KIND_LABELS[fb.kind]}</b>  {FB_STATUS_ICONS[fb.status]}",
        snippet,
        author,
        f"📅 {format_datetime(fb.created_at)}",
    ])


def render_feedback_panel(
    *,
    counts: dict[FeedbackStatus, int],
    active_filters: Sequence[str],
    total: int,
    page: int,
    pages: int,
    items: Sequence[Feedback],
) -> str:
    def stat(status: FeedbackStatus) -> str:
        count = to_persian_digits(counts.get(status, 0))
        return f"{FB_STATUS_ICONS[status]} {FB_STATUS_TITLES[status]}: <b>{count}</b>"

    filters = "  ·  ".join(active_filters) if active_filters else "بدون فیلتر"
    header = "\n".join([
        "🟣 <b>پیشنهادها و انتقادها</b>",
        _RULE,
        "   ".join(stat(status) for status in FB_STATUS_ICONS),
        f"🔎 <b>فیلتر:</b> {html.escape(filters)}",
        f"📄 {to_persian_digits(total)} مورد  ·  صفحه {to_persian_digits(page + 1)} از {to_persian_digits(pages)}",
        _RULE,
    ])
    if not items:
        return f"{header}\n{FB_EMPTY}"
    cards = [render_feedback_item(position, fb) for position, fb in enumerate(items, start=1)]
    return f"{header}\n" + f"\n{_RULE}\n".join(cards)


# ---------- نقش‌ها ----------
NO_PERMISSION = "این بخش فقط برای ادمین‌هاست."
BTN_STATS = "📊 آمار"
BTN_BROADCAST = "📢 پیام همگانی"
BTN_EXPORT = "📤 خروجی اعضا"
BTN_PANEL_EXPORT = "📤 خروجی"
BTN_PROFILE = "✏️ ویرایش پروفایل"


# ---------- ویرایش پروفایل (عضو) ----------
NOT_MEMBER = "این بخش ویژه‌ی اعضای تأییدشده است."
BTN_EDIT_SKILLS = "🛠 ویرایش مهارت‌ها"
BTN_EDIT_LINKS = "🔗 ویرایش لینک‌ها"
BTN_CLEAR_LINKS = "🗑 حذف لینک‌ها"
PROFILE_SAVED = "✅ ذخیره شد."
LINKS_CLEARED = "✅ لینک‌ها حذف شد."


def render_profile(app: Application) -> str:
    return "\n".join([
        "👤 <b>پروفایل شما در HTN</b>",
        _RULE,
        f"🛠 <b>مهارت‌ها</b>\n{_answer(app, Field.SKILLS)}",
        _RULE,
        f"🔗 <b>لینک‌ها</b>\n{_answer(app, Field.LINKS)}",
    ])


def ask_edit_skills(current: str) -> str:
    return (
        "🛠 <b>مهارت‌ها و ابزارهای جدید</b> را بنویسید:\n"
        "<i>متن جدید جایگزین قبلی می‌شود. مثلاً: React، Python، Figma</i>\n\n"
        f"فعلی: {html.escape(current or '-')}"
    )


def ask_edit_links(current: str) -> str:
    return (
        "🔗 لینک‌های جدید <b>(گیت‌هاب، لینکدین یا نمونه‌کار)</b> را بنویسید:\n"
        "<i>متن جدید جایگزین قبلی می‌شود.</i>\n\n"
        f"فعلی: {html.escape(current or '-')}"
    )


# ---------- آمار ----------
_BAR_WIDTH = 8


def _bar(value: int, peak: int) -> str:
    filled = 0 if value <= 0 or peak <= 0 else max(1, round(value / peak * _BAR_WIDTH))
    return "█" * filled + "░" * (_BAR_WIDTH - filled)


def _percent(value: int, total: int) -> str:
    return to_persian_digits(round(value * 100 / total)) if total else to_persian_digits(0)


def render_stats(stats, *, scope: str, updated_at: int) -> str:
    """stats: خروجی stats.compute؛ scope: عنوان فیلتر وضعیت (مثلاً «همه»)."""
    lines = [
        "📊 <b>آمار HTN</b>",
        _RULE,
        f"🔎 <b>وضعیت:</b> {html.escape(scope)}",
        f"👥 <b>کل:</b> {to_persian_digits(stats.total)}   "
        f"📅 ۷ روز اخیر: <b>{to_persian_digits(stats.last_7_days)}</b>   "
        f"🗓 ۳۰ روز اخیر: <b>{to_persian_digits(stats.last_30_days)}</b>",
    ]
    if stats.total == 0:
        lines += [_RULE, "📭 هنوز داده‌ای برای نمایش نیست."]
    for dist in stats.distributions if stats.total else ():
        peak = max((count for _, count in dist.rows), default=0)
        lines.append(_RULE)
        lines.append(f"<b>{dist.title}</b>")
        for label, count in dist.rows:
            lines.append(
                f"{html.escape(label)}: {_bar(count, peak)} "
                f"<b>{to_persian_digits(count)}</b> ({_percent(count, stats.total)}٪)"
            )
    peak = max((count for _, count in stats.trend), default=0)
    lines += [_RULE, f"📈 <b>{stats.trend_title}</b>"]
    for label, count in stats.trend:
        lines.append(f"{label}: {_bar(count, peak)} <b>{to_persian_digits(count)}</b>")
    lines += [_RULE, f"🕒 {format_datetime(updated_at)}"]
    return "\n".join(lines)


# ---------- خروجی ----------
EXPORT_PICK = "📤 <b>خروجی اعضا</b>\nفرمت فایل را انتخاب کنید:"
BTN_EXPORT_XLSX = "📊 Excel (xlsx)"
BTN_EXPORT_CSV = "📄 CSV"
EXPORT_EMPTY = "📭 موردی برای خروجی گرفتن وجود ندارد."


def export_caption(count: int, filters: Sequence[str]) -> str:
    scope = "  ·  ".join(filters) if filters else "همه‌ی درخواست‌ها"
    return f"📤 {to_persian_digits(count)} ردیف  ·  {html.escape(scope)}"


# ---------- پیام همگانی ----------
BC_TITLE = "📢 <b>پیام همگانی</b>"
BC_PICK_LEVEL = "🟣 <b>سطح تجربه‌ی مخاطبان</b>؟"
BC_PICK_RESIDENT = "🟣 <b>سکونت مخاطبان</b>؟"
BTN_BC_COMPOSE = "✍️ نوشتن پیام"
BC_NO_RECIPIENTS = "با این فیلتر عضوی وجود ندارد."
BC_SENDING = "⏳ در حال ارسال..."
BC_ASK_CONTENT = (
    "✍️ پیام را بفرستید.\n"
    "<i>متن، عکس، فایل و ... پذیرفته می‌شود و عیناً برای مخاطبان ارسال می‌شود.</i>"
)
BTN_BC_CONFIRM = "✅ ارسال همین حالا"


def render_broadcast_audience(count: int, filters: Sequence[str]) -> str:
    scope = "  ·  ".join(filters) if filters else "همه‌ی اعضا"
    return "\n".join([
        BC_TITLE,
        _RULE,
        "فقط <b>اعضای تأییدشده</b> پیام را دریافت می‌کنند.",
        f"🔎 <b>مخاطبان:</b> {html.escape(scope)}",
        f"👥 <b>تعداد:</b> {to_persian_digits(count)} نفر",
    ])


def broadcast_confirm(count: int) -> str:
    return (
        f"آیا پیام بالا برای <b>{to_persian_digits(count)} نفر</b> ارسال شود؟\n"
        "<i>ارسال فوری قابل بازگشت نیست؛ برای ارسال در ساعت دیگر «زمان‌بندی» را بزنید.</i>"
    )


def broadcast_report(sent: int, failed: int) -> str:
    lines = [f"✅ <b>ارسال شد:</b> {to_persian_digits(sent)} نفر"]
    if failed:
        lines.append(f"⚠️ ناموفق: {to_persian_digits(failed)} نفر (احتمالاً ربات را مسدود کرده‌اند)")
    return "\n".join(lines)


# ---------- پیام همگانی زمان‌بندی‌شده ----------
BTN_BC_SCHEDULE = "⏰ زمان‌بندی ارسال"
BTN_BC_TOMORROW_MORNING = "🌅 فردا ۰۹:۰۰"
BTN_BC_TOMORROW_EVENING = "🌇 فردا ۱۸:۰۰"
BTN_BC_SCHEDULE_OK = "✅ تأیید زمان‌بندی"
BTN_BC_SCHEDULED = "📅 زمان‌بندی‌شده‌ها"
BC_SCHEDULE_ASK = (
    "⏰ <b>زمان ارسال</b> را مشخص کنید.\n"
    "یکی از دکمه‌ها را بزنید یا زمان را تایپ کنید (به وقت تهران):\n"
    "• فقط ساعت، مثلاً <code>09:00</code> (نزدیک‌ترین زمان آینده)\n"
    "• تاریخ شمسی و ساعت، مثلاً <code>1405/09/20 09:00</code>"
)
BC_TIME_INVALID = "⚠️ زمان معتبر نیست. نمونه: <code>09:00</code> یا <code>1405/09/20 09:00</code>"
BC_TIME_TOO_SOON = "⚠️ زمان باید حداقل یک دقیقه‌ی دیگر باشد."
BC_TIME_TOO_FAR = "⚠️ حداکثر تا ۶۰ روز آینده را می‌توان زمان‌بندی کرد."
BC_NOT_FOUND_OR_DONE = "این پیام پیش‌تر ارسال یا لغو شده است."
BC_CANCELLED_TOAST = "لغو شد."
BC_SCHEDULED_EMPTY = "📭 پیام زمان‌بندی‌شده‌ای وجود ندارد."


def broadcast_schedule_confirm(count: int, send_at: int) -> str:
    return (
        f"⏰ ارسال در <b>{format_datetime(send_at)}</b>\n"
        f"👥 مخاطبان فعلی: <b>{to_persian_digits(count)} نفر</b> "
        "<i>(لیست دقیق هنگام ارسال دوباره محاسبه می‌شود)</i>\n\n"
        "⚠️ پیام اصلی را از چت با ربات <b>پاک نکنید</b>؛ ارسال از روی همان انجام می‌شود."
    )


def broadcast_scheduled(broadcast_id: int, send_at: int) -> str:
    return (
        f"✅ <b>زمان‌بندی شد</b> (#{to_persian_digits(broadcast_id)})\n"
        f"⏰ {format_datetime(send_at)}\n"
        "برای دیدن یا لغو، از «زمان‌بندی‌شده‌ها» در بخش پیام همگانی استفاده کنید."
    )


def render_scheduled_list(items) -> str:
    """items: فهرست ScheduledBroadcast؛ از نزدیک‌ترین زمان."""
    lines = ["📅 <b>پیام‌های زمان‌بندی‌شده</b>", _RULE]
    if not items:
        return "\n".join([*lines, BC_SCHEDULED_EMPTY])
    cards = []
    for position, item in enumerate(items, start=1):
        names = audience.broadcast_names(**{k: v for k, v in item.filters.items() if k in BcCb.model_fields})
        scope = "  ·  ".join(names) if names else "همه‌ی اعضا"
        cards.append(
            f"{number_badge(position)} <b>#{to_persian_digits(item.id)}</b>  ⏰ {format_datetime(item.send_at)}\n"
            f"🔎 {html.escape(scope)}"
        )
    return "\n".join(lines) + "\n" + f"\n{_RULE}\n".join(cards)


def scheduled_broadcast_report(broadcast_id: int, sent: int, failed: int) -> str:
    return f"📢 پیام زمان‌بندی‌شده #{to_persian_digits(broadcast_id)}\n{broadcast_report(sent, failed)}"


def broadcast_missed(broadcast) -> str:
    return (
        f"⚠️ پیام زمان‌بندی‌شده #{to_persian_digits(broadcast.id)} ارسال نشد.\n"
        f"ربات در زمان مقرر ({format_datetime(broadcast.send_at)}) خاموش بود و بیش از دو ساعت دیر شد. "
        "در صورت نیاز دوباره زمان‌بندی کنید."
    )


def broadcast_interrupted(broadcast) -> str:
    return (
        f"⚠️ ارسال پیام زمان‌بندی‌شده #{to_persian_digits(broadcast.id)} وسط کار قطع شد (ربات خاموش شد).\n"
        "برای جلوگیری از ارسال تکراری دوباره اجرا نشد؛ در صورت نیاز دوباره زمان‌بندی کنید."
    )


# ---------- یادآوری درخواست‌های معطل ----------
BTN_REMINDER_ALL = "🗂 همه‌ی درخواست‌های در انتظار"


def age_text(seconds: int) -> str:
    hours = max(0, seconds // 3600)
    if hours < 48:
        return f"{to_persian_digits(hours)} ساعت"
    days, rest = divmod(hours, 24)
    suffix = f" و {to_persian_digits(rest)} ساعت" if rest else ""
    return f"{to_persian_digits(days)} روز{suffix}"


def render_pending_reminder(apps: Sequence[Application], *, now: int, after_hours: int,
                            max_listed: int = 9) -> str:
    lines = [
        "⏰ <b>درخواست‌های معطل</b>",
        _RULE,
        f"<b>{to_persian_digits(len(apps))}</b> درخواست بیش از "
        f"{to_persian_digits(after_hours)} ساعت است بدون بررسی مانده:",
    ]
    for position, app in enumerate(apps[:max_listed], start=1):
        lines.append(
            f"{number_badge(position)} <b>{_display_name(app)}</b>  ·  ⏳ {age_text(now - app.created_at)}\n"
            f"🎓 {_answer(app, Field.DEGREE)}  ·  🏫 {_answer(app, Field.PLACE)}"
        )
    if len(apps) > max_listed:
        lines.append(f"و {to_persian_digits(len(apps) - max_listed)} مورد دیگر…")
    return "\n".join(lines)
