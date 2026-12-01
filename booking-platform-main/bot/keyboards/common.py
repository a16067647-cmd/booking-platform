from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, ReplyKeyboardMarkup, KeyboardButton
from aiogram.utils.keyboard import InlineKeyboardBuilder

def language_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="🇺🇿 O'zbek", callback_data="lang_uz")
    builder.button(text="🇷🇺 Русский", callback_data="lang_ru")
    builder.button(text="🇬🇧 English", callback_data="lang_en")
    builder.adjust(1)
    return builder.as_markup()

def main_menu_keyboard(lang: str = "uz") -> ReplyKeyboardMarkup:
    texts = {
        "uz": ["📅 Mening bandlarim", "👤 Men mutaxassisman", "⚙️ Sozlamalar"],
        "ru": ["📅 Мои записи", "👤 Я специалист", "⚙️ Настройки"],
        "en": ["📅 My bookings", "👤 I am a specialist", "⚙️ Settings"],
    }
    buttons = [KeyboardButton(text=t) for t in texts.get(lang, texts["uz"])]
    return ReplyKeyboardMarkup(keyboard=[buttons], resize_keyboard=True)

def open_miniapp_keyboard(webapp_url: str, text: str = "Ochish") -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text=text, web_app={"url": webapp_url})
    return builder.as_markup()
