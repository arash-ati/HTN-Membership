"""ویرایش پروفایل توسط عضو تأییدشده: مهارت‌ها و لینک‌ها."""
from __future__ import annotations

from aiogram import Bot, F, Router
from aiogram.enums import ChatType
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from .. import callbacks, keyboards, options, texts
from ..database import Database
from ..models import Field
from ..states import ProfileEdit
from .common import TEXT, remember_prompt, remove_prompt_buttons

router = Router(name="member_profile")
router.message.filter(F.chat.type == ChatType.PRIVATE)

_FIELD_BY_STATE = {
    ProfileEdit.skills.state: Field.SKILLS,
    ProfileEdit.links.state: Field.LINKS,
}


async def _show_profile(target: Message, db: Database, user_id: int, *, edit: bool, prefix: str = "") -> None:
    application = await db.latest_approved(user_id)
    if application is None:
        text, markup = texts.NOT_MEMBER, keyboards.home_keyboard()
    else:
        text, markup = f"{prefix}{texts.render_profile(application)}", keyboards.profile_keyboard()
    if edit:
        await target.edit_text(text, reply_markup=markup)
    else:
        await target.answer(text, reply_markup=markup)


@router.callback_query(F.data == callbacks.MENU_PROFILE)
async def on_profile(callback: CallbackQuery, state: FSMContext, db: Database) -> None:
    await callback.answer()
    await state.clear()
    if isinstance(callback.message, Message):
        await _show_profile(callback.message, db, callback.from_user.id, edit=True)


@router.callback_query(F.data.in_({callbacks.EDIT_SKILLS, callbacks.EDIT_LINKS}))
async def on_edit_start(callback: CallbackQuery, state: FSMContext, db: Database) -> None:
    await callback.answer()
    message = callback.message
    if not isinstance(message, Message):
        return
    application = await db.latest_approved(callback.from_user.id)
    if application is None:
        await message.edit_text(texts.NOT_MEMBER, reply_markup=keyboards.home_keyboard())
        return

    editing_skills = callback.data == callbacks.EDIT_SKILLS
    key = Field.SKILLS if editing_skills else Field.LINKS
    current = application.answers.get(key, "")
    await state.clear()
    await state.set_state(ProfileEdit.skills if editing_skills else ProfileEdit.links)
    prompt = texts.ask_edit_skills(current) if editing_skills else texts.ask_edit_links(current)
    sent = await message.edit_text(prompt, reply_markup=keyboards.profile_edit_keyboard(can_clear=not editing_skills))
    if isinstance(sent, Message):
        await remember_prompt(state, sent)


@router.message(StateFilter(ProfileEdit.skills, ProfileEdit.links), TEXT)
async def on_new_value(message: Message, state: FSMContext, bot: Bot, db: Database) -> None:
    if message.from_user is None:
        return
    key = _FIELD_BY_STATE.get(await state.get_state() or "")
    text = (message.text or "").strip()
    if key is None or not text:
        await message.answer(texts.USE_TEXT)
        return
    limit = options.MAX_LENGTH[key]
    if len(text) > limit:
        await message.answer(texts.too_long(limit))
        return

    application = await db.latest_approved(message.from_user.id)
    await remove_prompt_buttons(bot, message.chat.id, state)
    await state.clear()
    if application is None:
        await message.answer(texts.NOT_MEMBER, reply_markup=keyboards.home_keyboard())
        return
    await db.update_answer(application.id, key, text)
    await _show_profile(message, db, message.from_user.id, edit=False, prefix=f"{texts.PROFILE_SAVED}\n\n")


@router.callback_query(StateFilter(ProfileEdit.links), F.data == callbacks.CLEAR_LINKS)
async def on_clear_links(callback: CallbackQuery, state: FSMContext, db: Database) -> None:
    await callback.answer()
    message = callback.message
    application = await db.latest_approved(callback.from_user.id)
    await state.clear()
    if not isinstance(message, Message):
        return
    if application is not None:
        await db.update_answer(application.id, Field.LINKS, texts.SKIPPED_ANSWER)
    await _show_profile(message, db, callback.from_user.id, edit=True, prefix=f"{texts.LINKS_CLEARED}\n\n")


@router.message(StateFilter(ProfileEdit.skills, ProfileEdit.links))
async def on_edit_fallback(message: Message) -> None:
    await message.answer(texts.USE_TEXT)
