from aiogram import Router, F
from aiogram.types import Message, CallbackQuery
from aiogram.filters import CommandStart, Command
from aiogram.fsm.context import FSMContext
from sqlalchemy import select
from db.session import AsyncSessionLocal
from db.models import User, Specialist
from core.i18n import i18n
from core.config import settings
from bot.keyboards.common import language_keyboard, open_miniapp_keyboard, main_menu_keyboard
from bot.states.onboarding import OnboardingStates
import logging

logger = logging.getLogger(__name__)
router = Router()

async def get_or_create_user(telegram_id: int, username: str, first_name: str, last_name: str, lang: str = "uz"):
    async with AsyncSessionLocal() as session:
        result = await session.execute(select(User).where(User.telegram_id == telegram_id))
        user = result.scalar_one_or_none()
        if not user:
            user = User(
                telegram_id=telegram_id,
                username=username,
                first_name=first_name,
                last_name=last_name,
                language=lang
            )
            session.add(user)
            await session.commit()
            await session.refresh(user)
        return user

@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext):
    # Basic abuse protection
    if not message.from_user or message.from_user.is_bot:
        return
    
    args = message.text.split(maxsplit=1) if message.text else []
    start_payload = args[1][:64] if len(args) > 1 else None  # limit length
    
    user = await get_or_create_user(
        message.from_user.id,
        message.from_user.username,
        message.from_user.first_name,
        message.from_user.last_name
    )
    
    # If language not set properly or first time
    if not user.language or user.language not in ["uz", "ru", "en"]:
        await message.answer(
            i18n.t("choose_language", "uz"),
            reply_markup=language_keyboard()
        )
        await state.set_state(OnboardingStates.language)
        await state.update_data(start_payload=start_payload)
        return
    
    await handle_start_payload(message, user, start_payload, state)

async def handle_start_payload(message: Message, user: User, payload: str, state: FSMContext):
    if payload:
        # Check if it's a specialist deep link token
        async with AsyncSessionLocal() as session:
            result = await session.execute(
                select(Specialist).where(Specialist.deep_link_token == payload)
            )
            specialist = result.scalar_one_or_none()
            if specialist and specialist.approval_status == "approved" and specialist.is_active and not specialist.is_blocked:
                # Customer flow
                webapp_url = f"{settings.base_url}/webapp?start={payload}"
                text = i18n.t("welcome_specialist", user.language, shop=specialist.shop_name)
                await message.answer(
                    text,
                    reply_markup=open_miniapp_keyboard(webapp_url, i18n.t("open_app", user.language))
                )
                return
            else:
                await message.answer(i18n.t("invalid_link", user.language))
                return
    
    # Normal start - show options
    await message.answer(
        i18n.t("main_menu", user.language),
        reply_markup=main_menu_keyboard(user.language)
    )

@router.callback_query(F.data.startswith("lang_"))
async def set_language(callback: CallbackQuery, state: FSMContext):
    lang = callback.data.split("_")[1]
    if lang not in ["uz", "ru", "en"]:
        return
    
    async with AsyncSessionLocal() as session:
        result = await session.execute(select(User).where(User.telegram_id == callback.from_user.id))
        user = result.scalar_one_or_none()
        if user:
            user.language = lang
            await session.commit()
    if not user:
        await callback.answer("Foydalanuvchi topilmadi. /start bosing.", show_alert=True)
        return
    
    data = await state.get_data()
    payload = data.get("start_payload")
    await state.clear()
    
    await callback.message.edit_text(i18n.t("language_set", lang))
    await handle_start_payload(callback.message, user, payload, state)
    await callback.answer()

@router.message(F.text.in_(["📅 Mening bandlarim", "📅 Мои записи", "📅 My bookings"]))
async def show_my_bookings(message: Message):
    if not message.from_user:
        return
    async with AsyncSessionLocal() as session:
        result = await session.execute(select(User).where(User.telegram_id == message.from_user.id))
        user = result.scalar_one_or_none()
        if not user:
            await message.answer("Avval /start bosing.")
            return
        from db.models import Booking, Customer, Service
        bookings_result = await session.execute(
            select(Booking, Service).join(Customer, Booking.customer_id == Customer.id)
            .join(Service, Booking.service_id == Service.id)
            .where(Customer.user_id == user.id)
            .order_by(Booking.start_time.desc()).limit(10)
        )
        rows = bookings_result.all()
    if not rows:
        await message.answer("Hozircha bronlaringiz yo‘q.")
        return
    lines = ["📅 So‘nggi bronlaringiz:"]
    for booking, service in rows:
        lines.append(f"• {booking.start_time:%d.%m.%Y %H:%M} — {service.name} ({booking.status})")
    await message.answer("\n".join(lines))


@router.message(F.text.in_(["⚙️ Sozlamalar", "⚙️ Настройки", "⚙️ Settings"]))
async def show_settings(message: Message, state: FSMContext):
    await message.answer("Tilni tanlang / Выберите язык / Choose language:", reply_markup=language_keyboard())
    await state.set_state(OnboardingStates.language)
