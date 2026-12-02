from aiogram.fsm.state import State, StatesGroup

class OnboardingStates(StatesGroup):
    language = State()
    profession = State()
    shop_name = State()
    logo = State()
    phone = State()
    working_hours = State()
    first_service = State()

class SpecialistStates(StatesGroup):
    waiting_key = State()
