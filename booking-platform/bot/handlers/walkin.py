"""Specialist walk-in visit recording."""
import logging
from uuid import UUID

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from sqlalchemy import select

from core.time import local_now
from db.models import Service, Specialist, User, VisitRecord
from db.session import AsyncSessionLocal

logger = logging.getLogger(__name__)
router = Router()


class WalkInStates(StatesGroup):
    name = State()
    service = State()


@router.message(F.text.in_(["/walkin", "Walk-in", "Ofis mijoz"]))
async def start_walkin(message: Message, state: FSMContext):
    if not message.from_user:
        return
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Specialist).join(User).where(
                User.telegram_id == message.from_user.id,
                Specialist.is_active.is_(True),
                Specialist.is_blocked.is_(False),
                Specialist.approval_status == "approved",
            )
        )
        specialist = result.scalar_one_or_none()
    if not specialist:
        await message.answer("Faqat faol mutaxassislar uchun.")
        return
    await state.clear()
    await state.update_data(specialist_id=str(specialist.id))
    await message.answer("Mijoz ismini yozing (1–128 belgi):")
    await state.set_state(WalkInStates.name)


@router.message(WalkInStates.name)
async def walkin_name(message: Message, state: FSMContext):
    name = (message.text or "").strip()
    if not 1 <= len(name) <= 128:
        await message.answer("Ism 1–128 belgi bo‘lishi kerak.")
        return
    data = await state.get_data()
    try:
        specialist_id = UUID(data["specialist_id"])
    except (KeyError, ValueError):
        await state.clear()
        await message.answer("Sessiya tugadi. /walkin orqali qaytadan boshlang.")
        return

    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Service).where(
                Service.specialist_id == specialist_id,
                Service.is_active.is_(True),
            ).order_by(Service.created_at)
        )
        services = result.scalars().all()
    if not services:
        await state.clear()
        await message.answer("Faol xizmatlar topilmadi. Avval xizmat qo‘shing.")
        return

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text=f"{service.name} · {int(service.price)} so‘m",
            callback_data=f"walkin_service:{service.id}",
        )]
        for service in services
    ])
    await state.update_data(customer_name=name)
    await message.answer("Qaysi xizmat ko‘rsatildi?", reply_markup=keyboard)
    await state.set_state(WalkInStates.service)


@router.callback_query(F.data.startswith("walkin_service:"), WalkInStates.service)
async def walkin_service(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    try:
        specialist_id = UUID(data["specialist_id"])
        service_id = UUID((callback.data or "").split(":", 1)[1])
    except (KeyError, ValueError, IndexError):
        await callback.answer("Ma’lumot noto‘g‘ri", show_alert=True)
        return

    async with AsyncSessionLocal() as session:
        service_result = await session.execute(
            select(Service).where(
                Service.id == service_id,
                Service.specialist_id == specialist_id,
                Service.is_active.is_(True),
            )
        )
        service = service_result.scalar_one_or_none()
        if not service:
            await callback.answer("Xizmat topilmadi", show_alert=True)
            return
        visit = VisitRecord(
            specialist_id=specialist_id,
            customer_id=None,
            booking_id=None,
            amount=service.price,
            expenses=0,
            note=f"Walk-in: {data.get('customer_name', 'Mijoz')} · {service.name}",
            recorded_at=local_now(),
        )
        session.add(visit)
        await session.commit()

    await state.clear()
    if callback.message:
        await callback.message.edit_text(
            f"✅ Ofis mijozining tashrifi yozildi.\n\n"
            f"Mijoz: {data.get('customer_name', 'Mijoz')}\n"
            f"Xizmat: {service.name}\n"
            f"Summa: {int(service.price)} so‘m"
        )
    await callback.answer("Tashrif saqlandi")
