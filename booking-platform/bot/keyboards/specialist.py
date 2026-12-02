from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder
from db.seed_data import PROFESSIONS

def profession_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for i, p in enumerate(PROFESSIONS):
        builder.button(text=p["name_uz"], callback_data=f"prof_{i}")
    builder.button(text="Boshqa kasb", callback_data="prof_other")
    builder.adjust(2)
    return builder.as_markup()

def working_days_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    days = [
        ("Dush", "mon"), ("Sesh", "tue"), ("Chor", "wed"),
        ("Pay", "thu"), ("Jum", "fri"), ("Shan", "sat"), ("Yak", "sun")
    ]
    for name, code in days:
        builder.button(text=name, callback_data=f"day_{code}")
    builder.button(text="✅ Tayyor", callback_data="days_done")
    builder.adjust(3)
    return builder.as_markup()
