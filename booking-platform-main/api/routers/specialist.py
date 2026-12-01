"""Authenticated specialist management endpoints; public gallery is read-only."""
import logging
import uuid
from datetime import datetime, time, timezone, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo
from io import BytesIO
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from core.config import settings
from core.security import require_role
from core.time import local_now
from bot.main import bot
from db.models import Booking, Customer, GalleryPhoto, Service, Specialist, User, VisitRecord
from db.session import get_db

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/specialist", tags=["specialist"])
UPLOAD_DIR = Path(__file__).resolve().parents[2] / "webapp" / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


async def owned_specialist(claims: dict, specialist_id: uuid.UUID, db: AsyncSession) -> Specialist:
    if claims.get("role") != "specialist" or claims.get("sid") != str(specialist_id):
        raise HTTPException(403, "Specialist access required")
    try:
        telegram_id = int(claims["sub"])
    except (ValueError, TypeError):
        raise HTTPException(401, "Invalid session")
    result = await db.execute(select(Specialist).join(User, Specialist.user_id == User.id).where(Specialist.id == specialist_id, User.telegram_id == telegram_id))
    specialist = result.scalar_one_or_none()
    if not specialist or not specialist.is_active or specialist.is_blocked:
        raise HTTPException(404, "Specialist not found")
    return specialist


@router.get("/dashboard/{specialist_id}")
async def specialist_dashboard(specialist_id: uuid.UUID, claims: dict = Depends(require_role("specialist")), db: AsyncSession = Depends(get_db)):
    specialist = await owned_specialist(claims, specialist_id, db)
    today = local_now().date()
    pending_result = await db.execute(select(Booking).where(Booking.specialist_id == specialist.id, Booking.status == "pending").order_by(Booking.start_time).limit(100))
    pending = pending_result.scalars().all()
    upcoming_result = await db.execute(select(Booking).where(Booking.specialist_id == specialist.id, Booking.status == "accepted").order_by(Booking.start_time).limit(100))
    upcoming = upcoming_result.scalars().all()
    day_start = datetime.combine(today, time.min, tzinfo=ZoneInfo(settings.timezone)).astimezone(timezone.utc).replace(tzinfo=None)
    day_end = datetime.combine(today + timedelta(days=1), time.min, tzinfo=ZoneInfo(settings.timezone)).astimezone(timezone.utc).replace(tzinfo=None)
    earnings_result = await db.execute(select(func.coalesce(func.sum(VisitRecord.amount - VisitRecord.expenses), 0)).where(
        VisitRecord.specialist_id == specialist.id, VisitRecord.recorded_at >= day_start, VisitRecord.recorded_at < day_end))
    return {"approval_status": specialist.approval_status, "pending_count": len(pending), "today_earnings": float(earnings_result.scalar() or 0),
            "pending": [{"id": str(b.id), "start": b.start_time.isoformat(), "service_id": str(b.service_id), "note": b.note or "", "status": b.status} for b in pending],
            "upcoming": [{"id": str(b.id), "start": b.start_time.isoformat(), "service_id": str(b.service_id), "note": b.note or "", "status": b.status} for b in upcoming]}


@router.get("/gallery/{specialist_id}")
async def get_gallery(specialist_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    specialist_result = await db.execute(select(Specialist.id).where(Specialist.id == specialist_id, Specialist.is_active.is_(True), Specialist.is_blocked.is_(False), Specialist.approval_status == "approved"))
    if not specialist_result.scalar_one_or_none():
        raise HTTPException(404, "Specialist not found")
    result = await db.execute(select(GalleryPhoto).where(GalleryPhoto.specialist_id == specialist_id).order_by(GalleryPhoto.uploaded_at.desc()).limit(30))
    return {"photos": [{"id": str(p.id), "url": f"/webapp/uploads/{Path(p.file_path).name}"} for p in result.scalars().all()]}


@router.post("/gallery/upload/{specialist_id}")
async def upload_gallery(specialist_id: uuid.UUID, file: UploadFile = File(...), claims: dict = Depends(require_role("specialist")), db: AsyncSession = Depends(get_db)):
    specialist = await owned_specialist(claims, specialist_id, db)
    content = await file.read(settings.max_upload_bytes + 1)
    await file.close()
    if not content or len(content) > settings.max_upload_bytes:
        raise HTTPException(413, "Image must be smaller than 5 MB")
    try:
        from PIL import Image, ImageOps
        image = Image.open(BytesIO(content))
        if image.width * image.height > 40_000_000:
            raise ValueError("Image dimensions too large")
        image.verify()
        image = Image.open(BytesIO(content))
        image = ImageOps.exif_transpose(image).convert("RGB")
        image.thumbnail((1800, 1800))
        output = BytesIO()
        image.save(output, format="JPEG", quality=88, optimize=True)
        safe_bytes = output.getvalue()
    except Exception:
        raise HTTPException(400, "Invalid image file")
    filename = f"{uuid.uuid4().hex}.jpg"
    filepath = UPLOAD_DIR / filename
    filepath.write_bytes(safe_bytes)
    photo = GalleryPhoto(specialist_id=specialist.id, file_path=str(filepath))
    db.add(photo)
    await db.commit()
    return {"ok": True, "url": f"/webapp/uploads/{filename}"}


@router.get("/qr/{specialist_id}")
async def generate_qr(specialist_id: uuid.UUID, claims: dict = Depends(require_role("specialist")), db: AsyncSession = Depends(get_db)):
    specialist = await owned_specialist(claims, specialist_id, db)
    if specialist.approval_status != "approved":
        raise HTTPException(403, "QR code is available after admin approval")
    if not settings.bot_username:
        raise HTTPException(503, "Bot username is not configured")
    link = f"https://t.me/{settings.bot_username}?start={specialist.deep_link_token}"
    import qrcode
    qr = qrcode.QRCode(version=None, box_size=10, border=3)
    qr.add_data(link)
    qr.make(fit=True)
    image = qr.make_image(fill_color="black", back_color="white")
    buf = BytesIO()
    image.save(buf, format="PNG")
    buf.seek(0)
    return StreamingResponse(buf, media_type="image/png", headers={"Content-Disposition": "attachment; filename=specialist-qr.png"})


@router.get("/profile/{specialist_id}")
async def specialist_profile(specialist_id: uuid.UUID, claims: dict = Depends(require_role("specialist")), db: AsyncSession = Depends(get_db)):
    specialist = await owned_specialist(claims, specialist_id, db)
    result = await db.execute(select(Service).where(Service.specialist_id == specialist.id).order_by(Service.created_at))
    return {"id": str(specialist.id), "shop_name": specialist.shop_name, "approval_status": specialist.approval_status, "working_hours": specialist.working_hours or {},
            "services": [{"id": str(s.id), "name": s.name, "price": float(s.price), "duration_minutes": s.duration_minutes, "description": s.description, "is_active": s.is_active} for s in result.scalars().all()]}


class ServicePayload(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    price: Decimal = Field(ge=Decimal("0"), le=Decimal("1000000000"))
    duration_minutes: int = Field(ge=5, le=720, strict=True)
    description: str | None = Field(default=None, max_length=2000)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Service name cannot be blank")
        return value

    @field_validator("price")
    @classmethod
    def validate_price(cls, value: Decimal) -> Decimal:
        if not value.is_finite() or value < 0 or value > Decimal("1000000000"):
            raise ValueError("Price must be a finite non-negative amount")
        return value


@router.post("/{specialist_id}/services")
async def add_service(specialist_id: uuid.UUID, payload: ServicePayload, claims: dict = Depends(require_role("specialist")), db: AsyncSession = Depends(get_db)):
    specialist = await owned_specialist(claims, specialist_id, db)
    await db.execute(select(Specialist.id).where(Specialist.id == specialist.id).with_for_update())
    service = Service(specialist_id=specialist.id, name=payload.name, price=payload.price, duration_minutes=payload.duration_minutes, description=payload.description, is_active=True)
    db.add(service)
    await db.commit()
    await db.refresh(service)
    return {"id": str(service.id), "name": service.name, "price": float(service.price), "duration": service.duration_minutes}


@router.put("/{specialist_id}/services/{service_id}")
async def update_service(specialist_id: uuid.UUID, service_id: uuid.UUID, payload: ServicePayload, claims: dict = Depends(require_role("specialist")), db: AsyncSession = Depends(get_db)):
    specialist = await owned_specialist(claims, specialist_id, db)
    await db.execute(select(Specialist.id).where(Specialist.id == specialist.id).with_for_update())
    result = await db.execute(select(Service).where(Service.id == service_id, Service.specialist_id == specialist.id).with_for_update())
    service = result.scalar_one_or_none()
    if not service:
        raise HTTPException(404, "Service not found")
    service.name = payload.name.strip()
    service.price = payload.price
    service.duration_minutes = payload.duration_minutes
    service.description = payload.description
    await db.commit()
    return {"ok": True, "id": str(service.id)}


@router.delete("/{specialist_id}/services/{service_id}")
async def deactivate_service(specialist_id: uuid.UUID, service_id: uuid.UUID, claims: dict = Depends(require_role("specialist")), db: AsyncSession = Depends(get_db)):
    specialist = await owned_specialist(claims, specialist_id, db)
    await db.execute(select(Specialist.id).where(Specialist.id == specialist.id).with_for_update())
    result = await db.execute(select(Service).where(Service.id == service_id, Service.specialist_id == specialist.id).with_for_update())
    service = result.scalar_one_or_none()
    if not service:
        raise HTTPException(404, "Service not found")
    service.is_active = False
    await db.commit()
    return {"ok": True}


class SchedulePayload(BaseModel):
    working_hours: dict = Field(description="Map weekday keys mon..sun to start/end HH:MM, omit non-working days")


@router.put("/{specialist_id}/schedule")
async def update_schedule(specialist_id: uuid.UUID, payload: SchedulePayload, claims: dict = Depends(require_role("specialist")), db: AsyncSession = Depends(get_db)):
    specialist = await owned_specialist(claims, specialist_id, db)
    await db.execute(select(Specialist.id).where(Specialist.id == specialist.id).with_for_update())
    allowed = {"mon", "tue", "wed", "thu", "fri", "sat", "sun"}
    if not payload.working_hours or set(payload.working_hours) - allowed:
        raise HTTPException(400, "Provide at least one valid weekday")
    clean = {}
    for day, hours in payload.working_hours.items():
        try:
            start = datetime.strptime(hours["start"], "%H:%M").time()
            end = datetime.strptime(hours["end"], "%H:%M").time()
            if start >= end or start.minute % 15 != 0:
                raise ValueError
            clean[day] = {"start": start.strftime("%H:%M"), "end": end.strftime("%H:%M")}
        except (KeyError, TypeError, ValueError):
            raise HTTPException(400, f"Invalid working hours for {day}")
    specialist.working_hours = clean
    await db.commit()
    return {"ok": True, "working_hours": clean}


@router.post("/{specialist_id}/bookings/{booking_id}/status")
async def update_booking_status(specialist_id: uuid.UUID, booking_id: uuid.UUID, status: str, claims: dict = Depends(require_role("specialist")), db: AsyncSession = Depends(get_db)):
    specialist = await owned_specialist(claims, specialist_id, db)
    if status not in {"accepted", "declined", "completed", "cancelled"}:
        raise HTTPException(400, "Invalid status")
    result = await db.execute(select(Booking).where(Booking.id == booking_id, Booking.specialist_id == specialist.id).with_for_update())
    booking = result.scalar_one_or_none()
    if not booking:
        raise HTTPException(404, "Booking not found")
    allowed_transitions = {"pending": {"accepted", "declined", "cancelled"}, "accepted": {"completed", "cancelled"}}
    if status not in allowed_transitions.get(booking.status, set()):
        raise HTTPException(409, "Invalid booking status transition")
    if status == "completed" and booking.start_time > local_now():
        raise HTTPException(409, "A future appointment cannot be completed")
    booking.status = status
    if status == "completed":
        existing = await db.execute(select(VisitRecord.id).where(VisitRecord.booking_id == booking.id))
        if not existing.scalar_one_or_none():
            customer = await db.get(Customer, booking.customer_id)
            service = await db.get(Service, booking.service_id)
            db.add(VisitRecord(specialist_id=specialist.id, customer_id=customer.id if customer else None, booking_id=booking.id, amount=service.price if service else 0, expenses=0))
    customer = await db.get(Customer, booking.customer_id)
    customer_user = await db.get(User, customer.user_id) if customer else None
    customer_telegram_id = customer_user.telegram_id if customer_user else None
    service = await db.get(Service, booking.service_id)
    start_time = booking.start_time
    await db.commit()
    if customer_telegram_id and bot is not None and status in {"accepted", "declined", "cancelled"}:
        try:
            status_label = {"accepted": "tasdiqlandi", "declined": "rad etildi", "cancelled": "bekor qilindi"}[status]
            await bot.send_message(customer_telegram_id, f"Broningiz {status_label}: {service.name if service else 'xizmat'}, {start_time:%d.%m %H:%M}")
        except Exception:
            logger.exception("Customer status notification failed")
    return {"ok": True, "status": booking.status}
