from aiogram import Router

from . import admin, contact, fallback, feedback, feedback_admin, feedback_panel, form, panel, start


def get_routers() -> list[Router]:
    """ترتیب مهم است: دستورها و ادمین قبل از مراحل فرم، و شبکه‌ی ایمنی در آخر."""
    return [
        start.router, admin.router, panel.router, feedback_panel.router,
        feedback_admin.router, contact.router, feedback.router, form.router, fallback.router,
    ]
