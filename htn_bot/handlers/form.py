"""پرسش‌نامه‌ی عضویت (FSM جدول‌محور): نوار پیشرفت، بازگشت، رد کردن و مرور نهایی."""
from __future__ import annotations

from dataclasses import dataclass

from aiogram import Bot, F, Router
from aiogram.enums import ChatType
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State
from aiogram.types import CallbackQuery, Message

from .. import callbacks, keyboards, options, texts
from ..callbacks import ChoiceCb
from ..config import Settings
from ..database import Database
from ..messaging import notify_admins
from ..models import Field
from ..states import Form
from ..menu import main_menu
from .common import TEXT, pick_choice, remember_prompt, remove_prompt_buttons

router = Router(name="form")
router.message.filter(F.chat.type == ChatType.PRIVATE)


@dataclass(frozen=True)
class Step:
    state: State
    key: str
    prompt: str
    choices: tuple[str, ...] = ()   # خالی = پاسخ متنی
    columns: int = 2
    skippable: bool = False
    parent: Step | None = None      # برای زیرمرحله‌ها (تایپ دستی محل فعالیت)


NAME = Step(Form.name, Field.NAME, texts.ASK_NAME)
DEGREE = Step(Form.degree, Field.DEGREE, texts.ASK_DEGREE, options.DEGREES)
FIELD = Step(Form.field, Field.FIELD, texts.ASK_FIELD)
PLACE = Step(Form.place, Field.PLACE, texts.ASK_PLACE, options.PLACES, columns=1)
CUSTOM_PLACE = Step(Form.custom_place, Field.PLACE, texts.ASK_PLACE_CUSTOM, parent=PLACE)
RESIDENT = Step(Form.resident, Field.RESIDENT, texts.ASK_RESIDENT, options.RESIDENCY, columns=1)
SKILLS = Step(Form.skills, Field.SKILLS, texts.ASK_SKILLS)
EXPERIENCE = Step(Form.experience, Field.EXPERIENCE, texts.ASK_EXPERIENCE, options.EXPERIENCE_LEVELS)
LINKS = Step(Form.links, Field.LINKS, texts.ASK_LINKS, skippable=True)
BENEFIT = Step(Form.benefit, Field.BENEFIT, texts.ASK_BENEFIT)

STEPS = (NAME, DEGREE, FIELD, PLACE, RESIDENT, SKILLS, EXPERIENCE, LINKS, BENEFIT)
_ALL_STEPS = (*STEPS, CUSTOM_PLACE)
STEP_BY_STATE = {step.state.state: step for step in _ALL_STEPS}
CHOICE_STATES = tuple(step.state for step in _ALL_STEPS if step.choices)
TEXT_STATES = tuple(step.state for step in _ALL_STEPS if not step.choices)
SKIPPABLE_STATES = tuple(step.state for step in _ALL_STEPS if step.skippable)
NAVIGABLE_STATES = (*(step.state for step in _ALL_STEPS), Form.confirm)


def _base(step: Step) -> Step:
    return step.parent or step


def _next_step(step: Step) -> Step | None:
    index = STEPS.index(_base(step)) + 1
    return STEPS[index] if index < len(STEPS) else None


def _previous_step(step: Step) -> Step | None:
    if step.parent:
        return step.parent
    index = STEPS.index(step) - 1
    return STEPS[index] if index >= 0 else None


async def _current_step(state: FSMContext) -> Step | None:
    return STEP_BY_STATE.get(await state.get_state() or "")


# ---------- نمایش مراحل ----------
async def _show_step(target: Message, state: FSMContext, step: Step) -> None:
    await state.set_state(step.state)
    position = STEPS.index(_base(step)) + 1
    markup = keyboards.step_keyboard(
        step.key, step.choices, step.columns,
        can_go_back=_previous_step(step) is not None, skippable=step.skippable,
    )
    sent = await target.answer(f"{texts.progress(position, len(STEPS))}\n\n{step.prompt}", reply_markup=markup)
    await remember_prompt(state, sent)




async def _show_summary(target: Message, state: FSMContext) -> None:
    answers = (await state.get_data()).get("answers", {})
    await state.set_state(Form.confirm)
    await target.answer(texts.render_summary(answers), reply_markup=keyboards.summary_keyboard())


async def _advance(target: Message, state: FSMContext, step: Step) -> None:
    following = _next_step(step)
    if following:
        await _show_step(target, state, following)
    else:
        await _show_summary(target, state)


async def _save_answer(state: FSMContext, key: str, value: str) -> None:
    data = await state.get_data()
    await state.update_data(answers={**data.get("answers", {}), key: value})


async def _store_text(message: Message, state: FSMContext, key: str) -> bool:
    """پاسخ متنی را اعتبارسنجی و ذخیره می‌کند؛ اگر نامعتبر بود False برمی‌گرداند."""
    text = (message.text or "").strip()
    limit = options.MAX_LENGTH[key]
    if len(text) > limit:
        await message.answer(texts.too_long(limit))
        return False
    await _save_answer(state, key, text)
    return True


# ---------- شروع ----------
@router.callback_query(F.data == callbacks.ACCEPT_TERMS)
async def on_accept_terms(callback: CallbackQuery, state: FSMContext, db: Database,
                          settings: Settings) -> None:
    await callback.answer()
    message = callback.message
    if not isinstance(message, Message):
        return
    await message.edit_reply_markup(reply_markup=None)
    if await db.has_active_application(callback.from_user.id):
        await message.answer(texts.ALREADY_APPLIED, reply_markup=await main_menu(db, settings, callback.from_user.id))
        return
    await state.set_data({"answers": {}})
    await _show_step(message, state, NAME)


# ---------- پاسخ متنی ----------
@router.message(StateFilter(*TEXT_STATES), TEXT)
async def on_text(message: Message, state: FSMContext, bot: Bot) -> None:
    step = await _current_step(state)
    if step and await _store_text(message, state, step.key):
        await remove_prompt_buttons(bot, message.chat.id, state)
        await _advance(message, state, step)


# ---------- پاسخ دکمه‌ای ----------
@router.callback_query(StateFilter(*CHOICE_STATES), ChoiceCb.filter())
async def on_choice(callback: CallbackQuery, callback_data: ChoiceCb, state: FSMContext) -> None:
    step = await _current_step(state)
    if step is None:
        await callback.answer()
        return
    picked = await pick_choice(callback, callback_data, step.choices)
    if picked is None:
        return
    message, choice = picked
    if step is PLACE and choice == options.OTHER_PLACE:
        await _show_step(message, state, CUSTOM_PLACE)
        return
    await _save_answer(state, step.key, choice)
    await _advance(message, state, step)


@router.callback_query(StateFilter(*SKIPPABLE_STATES), F.data == callbacks.SKIP_STEP)
async def on_skip(callback: CallbackQuery, state: FSMContext) -> None:
    await callback.answer()
    step, message = await _current_step(state), callback.message
    if step is None or not isinstance(message, Message):
        return
    await message.edit_text(texts.echo_answer(message.html_text, texts.SKIPPED_ANSWER), reply_markup=None)
    await _save_answer(state, step.key, texts.SKIPPED_ANSWER)
    await _advance(message, state, step)


# ---------- ناوبری ----------
@router.callback_query(StateFilter(*NAVIGABLE_STATES), F.data == callbacks.NAV_BACK)
async def on_back(callback: CallbackQuery, state: FSMContext) -> None:
    await callback.answer()
    message = callback.message
    if not isinstance(message, Message):
        return
    if await state.get_state() == Form.confirm.state:
        previous: Step | None = BENEFIT
    else:
        current = await _current_step(state)
        previous = _previous_step(current) if current else None
    if previous is None:
        return
    await message.edit_reply_markup(reply_markup=None)
    await _show_step(message, state, previous)


@router.callback_query(Form.confirm, F.data == callbacks.RESTART_FORM)
async def on_restart(callback: CallbackQuery, state: FSMContext) -> None:
    await callback.answer()
    message = callback.message
    if not isinstance(message, Message):
        return
    await message.edit_reply_markup(reply_markup=None)
    await state.set_data({"answers": {}})
    await _show_step(message, state, NAME)


@router.callback_query(Form.confirm, F.data == callbacks.CONFIRM_SUBMIT)
async def on_confirm(callback: CallbackQuery, state: FSMContext, db: Database,
                     settings: Settings, bot: Bot) -> None:
    await callback.answer()
    message, user = callback.message, callback.from_user
    if not isinstance(message, Message):
        return
    await message.edit_reply_markup(reply_markup=None)

    answers = (await state.get_data()).get("answers", {})
    await state.clear()
    if await db.has_active_application(user.id):  # جلوگیری از ثبت تکراری (دوبار کلیک)
        await message.answer(texts.ALREADY_APPLIED, reply_markup=await main_menu(db, settings, user.id))
        return

    application = await db.create_application(user.id, user.username, user.full_name, answers)
    await message.answer(texts.submitted(application.id), reply_markup=await main_menu(db, settings, user.id))
    await notify_admins(
        bot, settings.admin_ids, texts.render_application(application),
        reply_markup=keyboards.review_keyboard(application.id),
    )


# ---------- ورودی نامعتبر (باید آخرین هندلرها باشند) ----------
@router.message(StateFilter(*CHOICE_STATES, Form.confirm))
async def on_choice_fallback(message: Message) -> None:
    await message.answer(texts.USE_BUTTONS)


@router.message(StateFilter(*TEXT_STATES))
async def on_text_fallback(message: Message) -> None:
    await message.answer(texts.USE_TEXT)
