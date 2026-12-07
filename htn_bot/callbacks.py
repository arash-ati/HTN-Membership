"""داده‌ی callback دکمه‌ها (کوتاه و مستقل از متن فارسی، چون تلگرام حداکثر ۶۴ بایت می‌پذیرد)."""
from aiogram.filters.callback_data import CallbackData
from pydantic import Field

from .models import NoteTarget
from .options import PANEL_PAGE_SIZE

SHOW_RULES = "show_rules"
MENU_HOME = "menu_home"
MENU_REGISTER = "menu_register"
MENU_STATUS = "menu_status"
ACCEPT_TERMS = "accept_terms"
SKIP_STEP = "skip_step"
NAV_BACK = "nav_back"
NAV_CANCEL = "nav_cancel"
CONFIRM_SUBMIT = "confirm_submit"
RESTART_FORM = "restart_form"
FEEDBACK_START = "feedback_start"
MENU_PROFILE = "menu_profile"
MENU_STATS = "menu_stats"
MENU_BROADCAST = "menu_broadcast"
MENU_EXPORT = "menu_export"
EDIT_SKILLS = "edit_skills"
EDIT_LINKS = "edit_links"
CLEAR_LINKS = "clear_links"
BC_CONFIRM = "bc_confirm"
BC_SCHEDULE = "bc_schedule"
BC_TOMORROW_MORNING = "bc_t_09"
BC_TOMORROW_EVENING = "bc_t_18"
BC_SCHEDULE_OK = "bc_schedule_ok"

CHOICE_FB_KIND = "fbkind"

APPROVE = "approve"
REJECT = "reject"


class ChoiceCb(CallbackData, prefix="choice"):
    field: str
    index: int


class ReviewCb(CallbackData, prefix="review"):
    action: str
    app_id: int = Field(gt=0, lt=2**63)


# نمایش‌های پنل مدیریت
_MAX_PAGE = (2**63 - 1) // PANEL_PAGE_SIZE  # سقف OFFSET در SQLite
_MAX_TELEGRAM_ID = 2**52 - 1
VIEW_LIST = "list"
VIEW_DETAIL = "detail"
VIEW_PICK_STATUS = "pick_status"
VIEW_PICK_PLACE = "pick_place"
VIEW_PICK_DEGREE = "pick_degree"
VIEW_PICK_KIND = "pick_kind"
VIEW_PICK_LEVEL = "pick_level"
VIEW_PICK_RESIDENT = "pick_resident"
VIEW_EXPORT = "export"
VIEW_COMPOSE = "compose"
VIEW_NOOP = "noop"
VIEW_SEARCH = "search"
VIEW_ADD = "add"
VIEW_OPEN = "open"


class PanelCb(CallbackData, prefix="panel"):
    """وضعیت کامل پنل در خودِ دکمه است (بدون نیاز به ذخیره در حافظه)؛ -1 یعنی «همه»."""

    view: str = VIEW_LIST
    status: int = -1
    place: int = -1
    degree: int = -1
    resident: int = -1
    page: int = 0
    arg: int = 0  # در نمای جزئیات: شناسه‌ی درخواست


class UsersCb(CallbackData, prefix="users"):
    view: str = VIEW_LIST
    page: int = Field(default=0, ge=0, le=_MAX_PAGE)
    user_id: int = Field(default=0, ge=0, le=_MAX_TELEGRAM_ID)
    status: int = Field(default=-1, ge=-1, le=3)  # ۳ یعنی بدون درخواست
    search: int = Field(default=0, ge=0, lt=2**31)  # شناسه‌ی پیام حاوی عبارت جستجو

    @classmethod
    def unpack(cls, value: str) -> "UsersCb":
        if value.count(":") == 3:  # دکمه‌های فهرست کاربران قبل از اضافه‌شدن جستجو و فیلتر
            value += ":-1:0"
        return super().unpack(value)


class UserMessageCb(CallbackData, prefix="usermsg"):
    user_id: int = Field(gt=0, le=_MAX_TELEGRAM_ID)


class NotesCb(CallbackData, prefix="notes"):
    target: NoteTarget
    target_id: int = Field(gt=0, lt=2**63)
    view: str = VIEW_LIST
    page: int = Field(default=0, ge=0, le=_MAX_PAGE)


class AuditCb(CallbackData, prefix="audit"):
    view: str = VIEW_LIST
    page: int = Field(default=0, ge=0, le=_MAX_PAGE)


FB_DONE = "done"
FB_REPLY = "reply"


class FbActionCb(CallbackData, prefix="fbact"):
    action: str
    feedback_id: int


class FbPanelCb(CallbackData, prefix="fbpanel"):
    """وضعیت پنل پیشنهادها؛ -1 یعنی «همه»."""

    view: str = VIEW_LIST
    kind: int = -1
    status: int = -1
    page: int = 0
    arg: int = 0


class BcCb(CallbackData, prefix="bc"):
    """مخاطبان پیام همگانی؛ -1 یعنی «همه»."""

    view: str = VIEW_LIST
    place: int = -1
    degree: int = -1
    level: int = -1
    resident: int = -1


STATS_WEEKLY = 0
STATS_MONTHLY = 1


class StatsCb(CallbackData, prefix="stats"):
    status: int = -1  # -1 یعنی همه‌ی وضعیت‌ها
    period: int = STATS_WEEKLY


EXPORT_XLSX = "xlsx"
EXPORT_CSV = "csv"


class ExportCb(CallbackData, prefix="export"):
    fmt: str
    status: int = -1
    place: int = -1
    degree: int = -1
    resident: int = -1


BCS_LIST = "list"
BCS_CANCEL = "cancel"


class BcSchedCb(CallbackData, prefix="bcs"):
    """فهرست پیام‌های همگانی زمان‌بندی‌شده و لغو آن‌ها."""

    action: str = BCS_LIST
    arg: int = 0  # شناسه‌ی پیام زمان‌بندی‌شده
