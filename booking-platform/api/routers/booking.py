"""Public specialist lookup, availability, authenticated customer booking APIs."""
import logging
from datetime import date, datetime, time, timedelta
from uuid import UUID, uuid4

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from bot.main import bot
from core.cache import cache_get, cache_set
from core.config import settings
from core.security import require_role
from core.time import local_now
from core.schedule import parse_working_hours
from db.models import Booking, Customer, Service, Specialist, User, WaitlistEntry, FavoriteSpecialist
from db.session import get_db

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["booking"])
ACTIVE_STATUSES = ("pending", "accepted")


class BookingPayload(BaseModel):
    specialist_id: UUID
    service_id: UUID
    start_time: datetime
    note: str | None = Field(default=None, max_length=1000)


def parse_hours(specialist: Specialist, target_date: date):
    return parse_working_hours(specialist.working_hours, target_date)


@router.get("/specialist/{token}")
async def get_specialist_by_token(token: str, db: AsyncSession = Depends(get_db)):
    cache_key = f"spec:{token}"
    cached = await cache_get(cache_key)
    if cached:
        return cached
    result = await db.execute(select(Specialist).where(
        Specialist.deep_link_token == token,
        Specialist.approval_status == "approved",
        Specialist.subscription_status.not_in(["overdue", "blocked"]),
        or_(Specialist.due_date.is_(None), Specialist.due_date > local_now()),
    ))
    specialist = result.scalar_one_or_none()
    if not specialist or not specialist.is_active or specialist.is_blocked:
        raise HTTPException(404, "Specialist not found")
    services = await db.execute(select(Service).where(Service.specialist_id == specialist.id, Service.is_active.is_(True)).order_by(Service.created_at))
    data = {"id": str(specialist.id), "shop_name": specialist.shop_name, "logo_url": specialist.logo_url,
            "services": [{"id": str(s.id), "name": s.name, "price": float(s.price), "duration": s.duration_minutes} for s in services.scalars().all()]}
    await cache_set(cache_key, data)
    return data


@router.get("/slots/{specialist_id}")
async def get_slots(specialist_id: UUID, date: date, duration: int = 30, db: AsyncSession = Depends(get_db)):
    if not 5 <= duration <= 720:
        raise HTTPException(400, "Invalid duration")
    if date < local_now().date() or date > local_now().date() + timedelta(days=settings.max_booking_days):
        return {"date": date.isoformat(), "slots": []}
    result = await db.execute(select(Specialist).where(
        Specialist.id == specialist_id,
        Specialist.is_active.is_(True),
        Specialist.is_blocked.is_(False),
        Specialist.approval_status == "approved",
        Specialist.subscription_status.not_in(["overdue", "blocked"]),
        or_(Specialist.due_date.is_(None), Specialist.due_date > local_now()),
    ))
    specialist = result.scalar_one_or_none()
    if not specialist:
        raise HTTPException(404, "Specialist not found")
    hours = parse_hours(specialist, date)
    if not hours:
        return {"date": date.isoformat(), "slots": []}
    start_t, end_t = hours
    start = datetime.combine(date, start_t)
    end_limit = datetime.combine(date, end_t)
    now = local_now()
    busy_result = await db.execute(select(Booking.start_time, Booking.end_time).where(
        Booking.specialist_id == specialist_id,
        Booking.status.in_(ACTIVE_STATUSES),
        Booking.start_time < end_limit,
        Booking.end_time > start,
    ))
    busy_intervals = busy_result.all()
    current = start
    slots = []
    step = timedelta(minutes=15)
    while current + timedelta(minutes=duration) <= end_limit and len(slots) < 80:
        slot_end = current + timedelta(minutes=duration)
        if current > now + timedelta(minutes=1) and not any(busy_start < slot_end and busy_end > current for busy_start, busy_end in busy_intervals):
            slots.append(current.strftime("%H:%M"))
        current += step
    return {"date": date.isoformat(), "slots": slots}


@router.post("/book")
async def create_booking(payload: BookingPayload, claims: dict = Depends(require_role("customer", "specialist")), db: AsyncSession = Depends(get_db)):
    try:
        telegram_id = int(claims["sub"])
    except (ValueError, TypeError):
        raise HTTPException(401, "Invalid session")
    start = payload.start_time
    if start.tzinfo is not None:
        # Booking times are interpreted in configured local timezone; API accepts local naive timestamps only.
        raise HTTPException(400, "Send local appointment time without timezone offset")
    now = local_now()
    if start <= now + timedelta(minutes=1):
        raise HTTPException(400, "Appointment must be in the future")
    if start > now + timedelta(days=settings.max_booking_days):
        raise HTTPException(400, "Appointment is beyond booking horizon")

    # Lock the specialist row to serialize booking requests for this specialist.
    spec_result = await db.execute(select(Specialist).where(Specialist.id == payload.specialist_id).with_for_update())
    specialist = spec_result.scalar_one_or_none()
    if (not specialist or specialist.approval_status != "approved" or not specialist.is_active or specialist.is_blocked
            or specialist.subscription_status in {"blocked", "overdue"}
            or (specialist.due_date is not None and specialist.due_date <= local_now())):
        raise HTTPException(404, "Specialist unavailable")
    service = await db.get(Service, payload.service_id)
    if not service or not service.is_active or service.specialist_id != specialist.id:
        raise HTTPException(400, "Service does not belong to this specialist or is inactive")
    hours = parse_hours(specialist, start.date())
    if not hours:
        raise HTTPException(400, "Specialist does not work on this day")
    opening, closing = hours
    if start.time() < opening or (start + timedelta(minutes=service.duration_minutes)).time() > closing:
        raise HTTPException(400, "Appointment is outside working hours")
    if start.minute % 15 != 0 or start.second or start.microsecond:
        raise HTTPException(400, "Choose a 15-minute slot")
    end = start + timedelta(minutes=service.duration_minutes)
    conflict = await db.execute(select(Booking.id).where(
        Booking.specialist_id == specialist.id,
        Booking.status.in_(ACTIVE_STATUSES),
        Booking.start_time < end,
        Booking.end_time > start
    ).limit(1))
    if conflict.scalar_one_or_none():
        raise HTTPException(409, "This time was just booked. Please choose another slot.")

    user_upsert = pg_insert(User).values(id=uuid4(), telegram_id=telegram_id).on_conflict_do_nothing(index_elements=[User.telegram_id]).returning(User.id)
    inserted_user_id = (await db.execute(user_upsert)).scalar_one_or_none()
    if inserted_user_id:
        user = await db.get(User, inserted_user_id)
    else:
        user_result = await db.execute(select(User).where(User.telegram_id == telegram_id).with_for_update())
        user = user_result.scalar_one()
    customer_result = await db.execute(select(Customer).where(Customer.user_id == user.id, Customer.specialist_id == specialist.id))
    customer = customer_result.scalar_one_or_none()
    if not customer:
        customer = Customer(user_id=user.id, specialist_id=specialist.id)
        db.add(customer)
        await db.flush()
    booking = Booking(specialist_id=specialist.id, customer_id=customer.id, service_id=service.id,
                     start_time=start, end_time=end, status="pending", note=payload.note)
    db.add(booking)
    await db.commit()
    await db.refresh(booking)

    try:
        if bot is None:
            raise RuntimeError("Bot token is not configured")
        owner = await db.get(User, specialist.user_id)
        if owner:
            keyboard = InlineKeyboardMarkup(inline_keyboard=[[
                InlineKeyboardButton(text="✅ Qabul", callback_data=f"accept_{booking.id}"),
                InlineKeyboardButton(text="❌ Rad", callback_data=f"decline_{booking.id}")
            ]])
            await bot.send_message(owner.telegram_id, f"Yangi bron!\n{service.name}\n{start:%d.%m %H:%M}", reply_markup=keyboard)
    except Exception:
        logger.exception("Booking notification failed for booking %s", booking.id)
    return {"ok": True, "booking": {"id": str(booking.id), "status": booking.status, "start": booking.start_time.isoformat(), "end": booking.end_time.isoformat()}}


@router.get("/my-bookings")
async def my_bookings(claims: dict = Depends(require_role("customer", "specialist")), db: AsyncSession = Depends(get_db)):
    telegram_id = int(claims["sub"])
    user_result = await db.execute(select(User).where(User.telegram_id == telegram_id))
    user = user_result.scalar_one_or_none()
    if not user:
        return {"bookings": []}
    result = await db.execute(select(Booking, Service, Specialist).join(Customer, Booking.customer_id == Customer.id).join(Service, Booking.service_id == Service.id).join(Specialist, Booking.specialist_id == Specialist.id).where(Customer.user_id == user.id).order_by(Booking.start_time.desc()).limit(50))
    rows = result.all()
    return {"bookings": [{"id": str(b.id), "start": b.start_time.isoformat(), "end": b.end_time.isoformat(), "status": b.status, "note": b.note, "service": service.name, "shop_name": specialist.shop_name} for b, service, specialist in rows]}


@router.post("/my-bookings/{booking_id}/cancel")
async def cancel_my_booking(booking_id: UUID, claims: dict = Depends(require_role("customer", "specialist")), db: AsyncSession = Depends(get_db)):
    telegram_id = int(claims["sub"])
    user_result = await db.execute(select(User).where(User.telegram_id == telegram_id))
    user = user_result.scalar_one_or_none()
    if not user:
        raise HTTPException(404, "Booking not found")
    result = await db.execute(select(Booking).join(Customer).where(Booking.id == booking_id, Customer.user_id == user.id).with_for_update())
    booking = result.scalar_one_or_none()
    if not booking:
        raise HTTPException(404, "Booking not found")
    if booking.status not in ACTIVE_STATUSES:
        raise HTTPException(409, "Booking cannot be cancelled")
    if booking.start_time <= local_now():
        raise HTTPException(409, "Past bookings cannot be cancelled")
    booking.status = "cancelled"
    specialist = await db.get(Specialist, booking.specialist_id)
    owner = await db.get(User, specialist.user_id) if specialist else None
    owner_telegram_id = owner.telegram_id if owner else None
    start_time = booking.start_time
    await db.commit()
    if owner_telegram_id and bot is not None:
        try:
            await bot.send_message(owner_telegram_id, f"Mijoz bronni bekor qildi: {start_time:%d.%m %H:%M}")
        except Exception:
            logger.exception("Specialist cancellation notification failed")
    return {"ok": True, "status": booking.status}


class WaitlistPayload(BaseModel):
    specialist_id: UUID
    service_id: UUID | None = None
    preferred_date: datetime
    preferred_start: datetime | None = None
    preferred_end: datetime | None = None
    note: str | None = None


@router.post("/waitlist")
async def join_waitlist(payload: WaitlistPayload, claims: dict = Depends(require_role("customer", "specialist")), db: AsyncSession = Depends(get_db)):
    telegram_id = int(claims["sub"])
    user_result = await db.execute(select(User).where(User.telegram_id == telegram_id))
    user = user_result.scalar_one_or_none()
    if not user:
        raise HTTPException(401, "User not found")
    # Ensure customer record exists for this specialist
    cust_result = await db.execute(select(Customer).where(Customer.user_id == user.id, Customer.specialist_id == payload.specialist_id))
    customer = cust_result.scalar_one_or_none()
    if not customer:
        customer = Customer(user_id=user.id, specialist_id=payload.specialist_id)
        db.add(customer)
        await db.flush()
    entry = WaitlistEntry(
        specialist_id=payload.specialist_id,
        customer_id=customer.id,
        service_id=payload.service_id,
        preferred_date=payload.preferred_date,
        preferred_start=payload.preferred_start,
        preferred_end=payload.preferred_end,
        note=payload.note,
        status="waiting"
    )
    db.add(entry)
    await db.commit()
    await db.refresh(entry)
    return {"ok": True, "waitlist_id": str(entry.id), "status": entry.status}


@router.get("/my-waitlists")
async def my_waitlists(claims: dict = Depends(require_role("customer", "specialist")), db: AsyncSession = Depends(get_db)):
    telegram_id = int(claims["sub"])
    user_result = await db.execute(select(User).where(User.telegram_id == telegram_id))
    user = user_result.scalar_one_or_none()
    if not user:
        return {"waitlists": []}
    result = await db.execute(
        select(WaitlistEntry, Specialist)
        .join(Customer, WaitlistEntry.customer_id == Customer.id)
        .join(Specialist, WaitlistEntry.specialist_id == Specialist.id)
        .where(Customer.user_id == user.id, WaitlistEntry.status == "waiting")
        .order_by(WaitlistEntry.created_at.desc())
    )
    rows = result.all()
    return {"waitlists": [
        {"id": str(w.id), "specialist": s.shop_name, "preferred_date": w.preferred_date.isoformat(), "status": w.status, "note": w.note}
        for w, s in rows
    ]}


@router.delete("/waitlist/{entry_id}")
async def cancel_waitlist(entry_id: UUID, claims: dict = Depends(require_role("customer", "specialist")), db: AsyncSession = Depends(get_db)):
    telegram_id = int(claims["sub"])
    user_result = await db.execute(select(User).where(User.telegram_id == telegram_id))
    user = user_result.scalar_one_or_none()
    if not user:
        raise HTTPException(404, "Not found")
    result = await db.execute(
        select(WaitlistEntry)
        .join(Customer)
        .where(WaitlistEntry.id == entry_id, Customer.user_id == user.id)
    )
    entry = result.scalar_one_or_none()
    if not entry:
        raise HTTPException(404, "Waitlist entry not found")
    entry.status = "cancelled"
    await db.commit()
    return {"ok": True}


@router.post("/favorites/{specialist_id}")
async def add_favorite(specialist_id: UUID, claims: dict = Depends(require_role("customer", "specialist")), db: AsyncSession = Depends(get_db)):
    telegram_id = int(claims["sub"])
    user_result = await db.execute(select(User).where(User.telegram_id == telegram_id))
    user = user_result.scalar_one_or_none()
    if not user:
        raise HTTPException(401, "User not found")
    # Check if already favorite
    existing = await db.execute(select(FavoriteSpecialist).where(FavoriteSpecialist.user_id == user.id, FavoriteSpecialist.specialist_id == specialist_id))
    if existing.scalar_one_or_none():
        return {"ok": True, "already": True}
    fav = FavoriteSpecialist(user_id=user.id, specialist_id=specialist_id)
    db.add(fav)
    await db.commit()
    return {"ok": True}


@router.get("/favorites")
async def list_favorites(claims: dict = Depends(require_role("customer", "specialist")), db: AsyncSession = Depends(get_db)):
    telegram_id = int(claims["sub"])
    user_result = await db.execute(select(User).where(User.telegram_id == telegram_id))
    user = user_result.scalar_one_or_none()
    if not user:
        return {"favorites": []}
    result = await db.execute(
        select(FavoriteSpecialist, Specialist)
        .join(Specialist, FavoriteSpecialist.specialist_id == Specialist.id)
        .where(FavoriteSpecialist.user_id == user.id)
        .order_by(FavoriteSpecialist.created_at.desc())
    )
    rows = result.all()
    return {"favorites": [{"specialist_id": str(s.id), "shop_name": s.shop_name, "added_at": f.created_at.isoformat()} for f, s in rows]}


@router.delete("/favorites/{specialist_id}")
async def remove_favorite(specialist_id: UUID, claims: dict = Depends(require_role("customer", "specialist")), db: AsyncSession = Depends(get_db)):
    telegram_id = int(claims["sub"])
    user_result = await db.execute(select(User).where(User.telegram_id == telegram_id))
    user = user_result.scalar_one_or_none()
    if not user:
        raise HTTPException(401, "User not found")
    result = await db.execute(select(FavoriteSpecialist).where(FavoriteSpecialist.user_id == user.id, FavoriteSpecialist.specialist_id == specialist_id))
    fav = result.scalar_one_or_none()
    if fav:
        await db.delete(fav)
        await db.commit()
    return {"ok": True}


@router.get("/referral/code")
async def get_or_create_referral_code(claims: dict = Depends(require_role("customer", "specialist")), db: AsyncSession = Depends(get_db)):
    from db.models import Referral
    import secrets
    telegram_id = int(claims["sub"])
    user_result = await db.execute(select(User).where(User.telegram_id == telegram_id))
    user = user_result.scalar_one_or_none()
    if not user:
        raise HTTPException(401, "User not found")
    # Check existing
    existing = await db.execute(select(Referral).where(Referral.referrer_user_id == user.id, Referral.referee_user_id.is_(None)))
    ref = existing.scalar_one_or_none()
    if not ref:
        code = secrets.token_hex(4).upper()  # 8 chars
        ref = Referral(referrer_user_id=user.id, code=code)
        db.add(ref)
        await db.commit()
        await db.refresh(ref)
    return {"code": ref.code, "share_text": f"https://t.me/{settings.bot_username}?start=ref_{ref.code}"}
