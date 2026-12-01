"""Specialist booking decision callbacks."""
from uuid import UUID
from aiogram import F, Router
from aiogram.types import CallbackQuery
from sqlalchemy import select
from db.session import AsyncSessionLocal
from db.models import Booking, Specialist, User, Customer, Service

router = Router()

async def decide_booking(callback: CallbackQuery, raw_id: str, target_status: str):
    try:
        booking_id = UUID(raw_id)
    except ValueError:
        await callback.answer("Noto'g'ri bron", show_alert=True)
        return
    async with AsyncSessionLocal() as session:
        result = await session.execute(select(Booking).where(Booking.id == booking_id).with_for_update())
        booking = result.scalar_one_or_none()
        if not booking:
            await callback.answer("Topilmadi", show_alert=True)
            return
        specialist = await session.get(Specialist, booking.specialist_id)
        owner = await session.get(User, specialist.user_id) if specialist else None
        if not owner or owner.telegram_id != callback.from_user.id:
            await callback.answer("Ruxsat yo‘q", show_alert=True)
            return
        if booking.status != "pending":
            await callback.answer("Bu bron allaqachon ko‘rib chiqilgan", show_alert=True)
            return
        booking.status = target_status
        customer = await session.get(Customer, booking.customer_id)
        customer_user = await session.get(User, customer.user_id) if customer else None
        customer_telegram_id = customer_user.telegram_id if customer_user else None
        service_name = (await session.get(Service, booking.service_id)).name
        appointment_time = booking.start_time
        await session.commit()
    text = "✅ Qabul qilindi" if target_status == "accepted" else "❌ Rad etildi"
    try:
        await callback.message.edit_text(text)
    except Exception:
        pass
    if customer_telegram_id:
        try:
            from bot.main import bot
            if bot is not None:
                status_text = "tasdiqlandi" if target_status == "accepted" else "rad etildi"
                await bot.send_message(customer_telegram_id, f"Broningiz {status_text}: {service_name}, {appointment_time:%d.%m %H:%M}")
        except Exception:
            pass
    await callback.answer(text)

@router.callback_query(F.data.startswith("accept_"))
async def accept_booking(callback: CallbackQuery):
    await decide_booking(callback, callback.data.split("_", 1)[1], "accepted")

@router.callback_query(F.data.startswith("decline_"))
async def decline_booking(callback: CallbackQuery):
    await decide_booking(callback, callback.data.split("_", 1)[1], "declined")
