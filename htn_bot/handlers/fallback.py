"""شبکه‌ی ایمنی: هر پیام یا دکمه‌ی بی‌صاحب، کاربر را به منوی اصلی برمی‌گرداند."""
from aiogram import F, Router
from aiogram.enums import ChatType
from aiogram.filters import StateFilter
from aiogram.types import CallbackQuery, Message

from .. import callbacks, texts
from ..config import Settings
from ..database import Database
from ..menu import main_menu

router = Router(name="fallback")
router.message.filter(F.chat.type == ChatType.PRIVATE)


@router.message(StateFilter(None))
async def on_unknown_message(message: Message, db: Database, settings: Settings) -> None:
    """بعد از پایان هر فرآیند، هر پیامی منو را نشان می‌دهد؛ دیگر لازم نیست /start زده شود."""
    if message.from_user:
        await message.answer(texts.MENU_HINT, reply_markup=await main_menu(db, settings, message.from_user.id))


# دکمه‌های بخش‌های مدیریتی؛ اگر کاربرِ بدون دسترسی (یا ناظر) روی آن‌ها بزند
_STAFF_ONLY_PREFIXES = (
    "panel:", "users:", "fbpanel:", "stats:", "review:", "fbact:", "bc:", "bcs:", "bc_", "export:",
    "usermsg:", "notes:", "audit:",
    callbacks.MENU_STATS, callbacks.MENU_BROADCAST, callbacks.MENU_EXPORT,
)


@router.callback_query(F.data.startswith(_STAFF_ONLY_PREFIXES))
async def on_no_permission(callback: CallbackQuery) -> None:
    await callback.answer(texts.NO_PERMISSION, show_alert=True)


@router.callback_query()
async def on_stale_button(callback: CallbackQuery) -> None:
    """دکمه‌ی پیام‌های قدیمی که دیگر معنایی ندارند."""
    await callback.answer(texts.STALE_BUTTON)
