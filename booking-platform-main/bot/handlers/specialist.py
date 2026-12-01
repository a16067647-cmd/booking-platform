"""Public specialist registration with super-admin approval."""
from datetime import timedelta
import logging
import secrets
from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import BufferedInputFile, CallbackQuery, Message
from sqlalchemy import select

from bot.keyboards.specialist import profession_keyboard, working_days_keyboard
from bot.states.onboarding import OnboardingStates
from core.config import settings
from db.models import Profession, ProfessionRequest, Service, Specialist, User
from db.seed_data import PROFESSIONS
from db.session import AsyncSessionLocal

logger = logging.getLogger(__name__)
router = Router()


@router.message(F.text.in_(["Men mutaxassisman", "Я специалист", "I am a specialist", "/specialist"]))
async def start_specialist_registration(message: Message, state: FSMContext):
    if not message.from_user or message.from_user.is_bot:
        return
    async with AsyncSessionLocal() as session:
        result = await session.execute(select(Specialist).join(User).where(User.telegram_id == message.from_user.id))
        existing = result.scalar_one_or_none()
        if existing:
            status_text = {
                "pending": "Arizangiz administrator ko‘rib chiqishini kutmoqda.",
                "approved": "Siz allaqachon tasdiqlangan mutaxassissiz.",
                "rejected": "Arizangiz rad etilgan. Administrator bilan bog‘laning.",
            }.get(existing.approval_status, "Mutaxassis profilingiz mavjud.")
            await message.answer(status_text)
            return
        user_result = await session.execute(select(User).where(User.telegram_id == message.from_user.id))
        user = user_result.scalar_one_or_none()
        if not user:
            user = User(telegram_id=message.from_user.id, username=message.from_user.username,
                        first_name=message.from_user.first_name, last_name=message.from_user.last_name)
            session.add(user)
            await session.flush()
        user_id = str(user.id)
        await session.commit()
    await state.clear()
    await state.update_data(user_id=user_id)
    await message.answer("Kasbingizni tanlang:", reply_markup=profession_keyboard())
    await state.set_state(OnboardingStates.profession)


@router.callback_query(F.data.startswith("prof_"), OnboardingStates.profession)
async def select_profession(callback: CallbackQuery, state: FSMContext):
    data = callback.data or ""
    if data == "prof_other":
        await state.update_data(custom_profession=True)
        await callback.message.answer("Kasbingizni yozing (1–128 belgi):")
        await callback.answer()
        return
    try:
        idx = int(data.split("_", 1)[1])
        if not 0 <= idx < len(PROFESSIONS):
            raise IndexError
        profession = PROFESSIONS[idx]
    except (ValueError, IndexError):
        await callback.answer("Kasb tanlashda xatolik", show_alert=True)
        return
    await state.update_data(profession_name=profession["name_uz"], custom_profession=False)
    await callback.message.edit_text(f"Kasb: {profession['name_uz']}")
    await callback.message.answer("Do'kon / ismingizni yozing:")
    await state.set_state(OnboardingStates.shop_name)
    await callback.answer()


@router.message(OnboardingStates.profession)
async def process_custom_profession(message: Message, state: FSMContext):
    data = await state.get_data()
    if not data.get("custom_profession"):
        await message.answer("Kasbingizni tugmalardan tanlang yoki 'Boshqa kasb' ni bosing.")
        return
    name = (message.text or "").strip()
    if not 1 <= len(name) <= 128:
        await message.answer("Kasb nomi 1–128 belgi bo'lishi kerak.")
        return
    await state.update_data(profession_name=name, custom_profession=True)
    await message.answer("Do'kon / ismingizni yozing:")
    await state.set_state(OnboardingStates.shop_name)


@router.message(OnboardingStates.shop_name)
async def process_shop_name(message: Message, state: FSMContext):
    shop_name = (message.text or "").strip()
    if not 2 <= len(shop_name) <= 128:
        await message.answer("Nom 2–128 belgi bo'lishi kerak.")
        return
    await state.update_data(shop_name=shop_name)
    await message.answer("Ish kunlarini tanlang (bir nechta bosishingiz mumkin):", reply_markup=working_days_keyboard())
    await state.set_state(OnboardingStates.working_hours)
    await state.update_data(selected_days=[])


@router.callback_query(F.data.startswith("day_"), OnboardingStates.working_hours)
async def toggle_day(callback: CallbackQuery, state: FSMContext):
    day = (callback.data or "").split("_", 1)[1]
    if day not in {"mon", "tue", "wed", "thu", "fri", "sat", "sun"}:
        await callback.answer("Noto'g'ri kun")
        return
    data = await state.get_data()
    days = list(data.get("selected_days", []))
    if day in days:
        days.remove(day)
    else:
        days.append(day)
    await state.update_data(selected_days=days)
    await callback.answer(f"Tanlandi: {', '.join(days) or 'yo‘q'}")


@router.callback_query(F.data == "days_done", OnboardingStates.working_hours)
async def finish_days(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    days = data.get("selected_days", [])
    if not days:
        await callback.answer("Kamida bitta kun tanlang", show_alert=True)
        return
    hours = {d: {"start": "09:00", "end": "18:00"} for d in days}
    await state.update_data(working_hours=hours)
    await callback.message.edit_text("Ish kunlari saqlandi.")
    await callback.message.answer("Birinchi xizmat: Nom Narx [daqiqa]\nMasalan: Soch olish 30000 30")
    await state.set_state(OnboardingStates.first_service)
    await callback.answer()


@router.message(OnboardingStates.first_service)
async def process_first_service(message: Message, state: FSMContext):
    parts = (message.text or "").strip().split()
    if len(parts) < 2:
        await message.answer("Format: Nom Narx [daqiqa]\nMasalan: Soch olish 30000 30")
        return
    try:
        if len(parts) >= 3:
            name = " ".join(parts[:-2])
            price = float(parts[-2])
            duration = int(parts[-1])
        else:
            name, price, duration = parts[0], float(parts[1]), 30
        if not name or not 0 <= price <= 1_000_000_000 or not 5 <= duration <= 720:
            raise ValueError
    except (ValueError, OverflowError):
        await message.answer("Narx musbat yoki 0, davomiylik 5–720 daqiqa bo'lishi kerak. Formatni qayta tekshiring.")
        return

    data = await state.get_data()
    deep_token = secrets.token_urlsafe(32)
    async with AsyncSessionLocal() as session:
        user = await session.get(User, data.get("user_id"))
        if not user:
            await message.answer("Foydalanuvchi topilmadi. Qaytadan boshlang: /specialist")
            await state.clear()
            return
        prof_result = await session.execute(select(Profession).where(Profession.name_uz == data.get("profession_name")))
        profession = prof_result.scalar_one_or_none()
        if not profession and not data.get("custom_profession"):
            row = next((p for p in PROFESSIONS if p["name_uz"] == data.get("profession_name")), None)
            if row:
                profession = Profession(name_uz=row["name_uz"], name_ru=row["name_ru"], name_en=row["name_en"], default_revisit_days=row["default_revisit_days"])
                session.add(profession)
                await session.flush()
        specialist = Specialist(
            user_id=user.id,
            profession_id=profession.id if profession else None,
            shop_name=data["shop_name"],
            deep_link_token=deep_token,
            working_hours=data.get("working_hours", {}),
            is_active=True,
            approval_status="pending",
            subscription_status="active",
            due_date=None
        )
        session.add(specialist)
        await session.flush()
        if data.get("custom_profession"):
            session.add(ProfessionRequest(specialist_id=specialist.id, requested_name=data["profession_name"], status="pending"))
        service = Service(specialist_id=specialist.id, name=name, price=price, duration_minutes=duration, is_active=True)
        session.add(service)
        await session.commit()
    await state.clear()
    await message.answer(
        "✅ Arizangiz muvaffaqiyatli yuborildi!\n\n"
        f"Biznes: {data['shop_name']}\n"
        f"Kasb: {data.get('profession_name')}\n"
        f"Xizmat: {name} — {int(price)} so‘m\n\n"
        "Administrator tekshirganidan so‘ng sizga xabar yuboramiz. Tasdiqlanmaguncha biznesingiz mijozlarga ko‘rinmaydi."
    )
