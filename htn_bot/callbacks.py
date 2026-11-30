"""داده‌ی callback دکمه‌ها (کوتاه و مستقل از متن فارسی، چون تلگرام حداکثر ۶۴ بایت می‌پذیرد)."""
from aiogram.filters.callback_data import CallbackData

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

CHOICE_FB_KIND = "fbkind"

APPROVE = "approve"
REJECT = "reject"


class ChoiceCb(CallbackData, prefix="choice"):
    field: str
    index: int


class ReviewCb(CallbackData, prefix="review"):
    action: str
    app_id: int


# نمایش‌های پنل مدیریت
VIEW_LIST = "list"
VIEW_DETAIL = "detail"
VIEW_PICK_STATUS = "pick_status"
VIEW_PICK_PLACE = "pick_place"
VIEW_PICK_DEGREE = "pick_degree"
VIEW_PICK_KIND = "pick_kind"
VIEW_NOOP = "noop"


class PanelCb(CallbackData, prefix="panel"):
    """وضعیت کامل پنل در خودِ دکمه است (بدون نیاز به ذخیره در حافظه)؛ -1 یعنی «همه»."""

    view: str = VIEW_LIST
    status: int = -1
    place: int = -1
    degree: int = -1
    page: int = 0
    arg: int = 0  # در نمای جزئیات: شناسه‌ی درخواست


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
