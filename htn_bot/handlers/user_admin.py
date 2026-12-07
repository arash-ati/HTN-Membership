"""پیام خصوصی از طریق ربات و یادداشت‌های داخلی ادمین‌ها."""
from __future__ import annotations

from aiogram import Bot, F, Router
from aiogram.enums import ChatType
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message

from .. import callbacks, keyboards, options, texts
from ..callbacks import NotesCb, UserMessageCb
from ..database import Database
from ..messaging import try_send
from ..models import AuditAction, NoteTarget
from ..states import AdminInput
from .common import NOT_COMMAND, ask_for_text, edit_screen, read_text, remove_prompt_buttons
from .filters import IsAdmin

router = Router(name="user_admin")
router.message.filter(F.chat.type == ChatType.PRIVATE, IsAdmin())
router.callback_query.filter(F.message.chat.type == ChatType.PRIVATE, IsAdmin())


@router.callback_query(UserMessageCb.filter())
async def on_message_user(callback: CallbackQuery, callback_data: UserMessageCb,
                          state: FSMContext, db: Database) -> None:
    message = callback.message
    if not isinstance(message, Message):
        await callback.answer(texts.STALE_BUTTON)
        return
    user = await db.get_bot_user(callback_data.user_id)
    if user is None:
        await callback.answer(texts.USERS_NOT_FOUND, show_alert=True)
        return
    await callback.answer()
    await ask_for_text(
        message, state, AdminInput.user_message, texts.ask_user_message(user, options.MAX_LENGTH["reply"]),
        recipient_id=user.user_id,
    )


@router.message(AdminInput.user_message, NOT_COMMAND)
async def on_user_message_text(message: Message, state: FSMContext, bot: Bot, db: Database) -> None:
    body = await read_text(message, options.MAX_LENGTH["reply"])
    if body is None or message.from_user is None:
        return
    data = await state.get_data()
    await remove_prompt_buttons(bot, message.chat.id, state)
    await state.clear()
    recipient_id = data["recipient_id"]
    delivered = await try_send(bot, recipient_id, texts.message_from_admin(body))
    action = AuditAction.USER_MESSAGED if delivered else AuditAction.USER_MESSAGE_FAILED
    await db.record_admin_action(message.from_user.id, action, recipient_id)
    await message.answer(texts.ADMIN_MESSAGE_SENT if delivered else texts.ADMIN_DELIVERY_FAILED)


async def _notes_screen(db: Database, view: NotesCb) -> tuple[str, InlineKeyboardMarkup]:
    size = options.PANEL_PAGE_SIZE
    notes, total = await db.search_admin_notes(view.target, view.target_id, limit=size, offset=view.page * size)
    pages = max(1, (total + size - 1) // size)
    if view.page >= pages:
        return await _notes_screen(db, view.model_copy(update={"page": pages - 1}))
    view = view.model_copy(update={"view": callbacks.VIEW_LIST})
    return (
        texts.render_admin_notes(view.target, view.target_id, notes, page=view.page, pages=pages),
        keyboards.admin_notes_keyboard(view, pages),
    )


@router.callback_query(NotesCb.filter())
async def on_notes(callback: CallbackQuery, callback_data: NotesCb, state: FSMContext, db: Database) -> None:
    message = callback.message
    if not isinstance(message, Message) or callback_data.view == callbacks.VIEW_NOOP:
        await callback.answer()
        return

    target, target_id = callback_data.target, callback_data.target_id
    if target is NoteTarget.APPLICATION:
        found = await db.get_application(target_id)
        missing = texts.ADMIN_NOT_FOUND
    else:
        found = await db.get_bot_user(target_id)
        missing = texts.USERS_NOT_FOUND
    if found is None:
        await callback.answer(missing, show_alert=True)
        return
    await callback.answer()

    if callback_data.view == callbacks.VIEW_ADD:
        await ask_for_text(
            message, state, AdminInput.note,
            texts.ask_admin_note(target, target_id, options.MAX_LENGTH["admin_note"]),
            note_target=target.value, note_target_id=target_id,
        )
        return
    text, markup = await _notes_screen(db, callback_data)
    if callback_data.view == callbacks.VIEW_OPEN:
        await message.answer(text, reply_markup=markup)
    else:
        await edit_screen(message, text, markup)


@router.message(AdminInput.note, NOT_COMMAND)
async def on_note_text(message: Message, state: FSMContext, bot: Bot, db: Database) -> None:
    body = await read_text(message, options.MAX_LENGTH["admin_note"])
    if body is None or message.from_user is None:
        return
    data = await state.get_data()
    target, target_id = NoteTarget(data["note_target"]), data["note_target_id"]
    await db.add_admin_note(target, target_id, message.from_user.id, body)
    await remove_prompt_buttons(bot, message.chat.id, state)
    await state.clear()
    text, markup = await _notes_screen(db, NotesCb(target=target, target_id=target_id))
    await message.answer(f"{texts.ADMIN_NOTE_SAVED}\n\n{text}", reply_markup=markup)
