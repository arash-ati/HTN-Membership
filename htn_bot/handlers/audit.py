"""گزارش صفحه‌بندی‌شده‌ی فعالیت ادمین‌ها (/audit)."""
from __future__ import annotations

from aiogram import F, Router
from aiogram.enums import ChatType
from aiogram.filters import Command
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message

from .. import callbacks, keyboards, options, texts
from ..callbacks import AuditCb
from ..database import Database
from .common import edit_screen
from .filters import IsAdmin

router = Router(name="audit")
router.message.filter(F.chat.type == ChatType.PRIVATE, IsAdmin())
router.callback_query.filter(F.message.chat.type == ChatType.PRIVATE, IsAdmin())


async def _audit_screen(db: Database, view: AuditCb) -> tuple[str, InlineKeyboardMarkup]:
    size = options.PANEL_PAGE_SIZE
    entries, total = await db.search_admin_audit(limit=size, offset=view.page * size)
    pages = max(1, (total + size - 1) // size)
    if view.page >= pages:
        return await _audit_screen(db, view.model_copy(update={"page": pages - 1}))
    view = view.model_copy(update={"view": callbacks.VIEW_LIST})
    return (
        texts.render_audit_log(entries, page=view.page, pages=pages, total=total),
        keyboards.audit_keyboard(view, pages),
    )


@router.message(Command("audit"))
async def on_audit_command(message: Message, db: Database) -> None:
    text, markup = await _audit_screen(db, AuditCb())
    await message.answer(text, reply_markup=markup)


@router.callback_query(AuditCb.filter())
async def on_audit_navigation(callback: CallbackQuery, callback_data: AuditCb, db: Database) -> None:
    await callback.answer()
    if isinstance(callback.message, Message) and callback_data.view != callbacks.VIEW_NOOP:
        text, markup = await _audit_screen(db, callback_data)
        await edit_screen(callback.message, text, markup)
