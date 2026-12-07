from aiogram.fsm.state import State, StatesGroup


class Form(StatesGroup):
    name = State()
    degree = State()
    field = State()
    place = State()
    custom_place = State()
    resident = State()
    skills = State()
    experience = State()
    links = State()
    benefit = State()
    confirm = State()


class FeedbackForm(StatesGroup):
    kind = State()
    text = State()


class AdminReply(StatesGroup):
    text = State()


class AdminInput(StatesGroup):
    rejection_reason = State()
    note = State()
    user_message = State()


class UsersSearch(StatesGroup):
    query = State()


class ProfileEdit(StatesGroup):
    skills = State()
    links = State()


class Broadcast(StatesGroup):
    content = State()
    confirm = State()
    when = State()
    schedule_confirm = State()
