from aiogram import Router

from . import (
    admin, broadcast, contact, export, fallback, feedback, feedback_admin, feedback_panel,
    form, member_profile, panel, start, stats, users,
)


def get_routers() -> list[Router]:
    """ترتیب مهم است: دستورها و ادمین قبل از مراحل فرم، و شبکه‌ی ایمنی در آخر."""
    return [
        start.router, admin.router, panel.router, users.router, feedback_panel.router, feedback_admin.router,
        stats.router, export.router, broadcast.router, contact.router, feedback.router,
        member_profile.router, form.router, fallback.router,
    ]
