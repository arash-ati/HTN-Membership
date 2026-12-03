from aiogram.filters import BaseFilter
from aiogram.types import CallbackQuery, Message

from ..config import Settings


class IsAdmin(BaseFilter):
    """دسترسی کامل (ADMIN_IDS): تأیید/رد، پاسخ، پیام همگانی و خروجی."""

    async def __call__(self, event: Message | CallbackQuery, settings: Settings) -> bool:
        return event.from_user is not None and settings.is_admin(event.from_user.id)


class IsStaff(BaseFilter):
    """ادمین یا ناظر (VIEWER_IDS): دیدن پنل‌ها و آمار."""

    async def __call__(self, event: Message | CallbackQuery, settings: Settings) -> bool:
        return event.from_user is not None and settings.is_staff(event.from_user.id)
