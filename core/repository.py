"""Domain repository helpers with tenant and booking-integrity checks."""
from datetime import datetime
from uuid import UUID
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from db.models import Booking, Customer, Service, Specialist


class BookingListRepository:
    def __init__(self, session: AsyncSession, specialist_id: UUID):
        self.session = session
        self.specialist_id = specialist_id

    async def get_services(self):
        result = await self.session.execute(select(Service).where(
            Service.specialist_id == self.specialist_id, Service.is_active.is_(True)
        ).order_by(Service.created_at))
        return result.scalars().all()

    async def create_booking(self, customer_id: UUID, service_id: UUID, start: datetime, end: datetime, note=None):
        if start >= end:
            raise HTTPException(400, "Invalid booking interval")
        specialist_result = await self.session.execute(
            select(Specialist).where(Specialist.id == self.specialist_id).with_for_update()
        )
        specialist = specialist_result.scalar_one_or_none()
        if not specialist or specialist.approval_status != "approved" or not specialist.is_active or specialist.is_blocked:
            raise HTTPException(404, "Specialist unavailable")
        service = await self.session.get(Service, service_id)
        if not service or not service.is_active or service.specialist_id != self.specialist_id:
            raise HTTPException(400, "Service does not belong to this specialist")
        if (end - start).total_seconds() != service.duration_minutes * 60:
            raise HTTPException(400, "Booking duration does not match service")
        customer = await self.session.get(Customer, customer_id)
        if not customer or customer.specialist_id != self.specialist_id:
            raise HTTPException(400, "Customer does not belong to this specialist")
        conflict = await self.session.execute(select(Booking.id).where(
            Booking.specialist_id == self.specialist_id,
            Booking.status.in_(["pending", "accepted"]),
            Booking.start_time < end,
            Booking.end_time > start,
        ).limit(1))
        if conflict.scalar_one_or_none():
            raise HTTPException(409, "Time slot is already booked")
        booking = Booking(specialist_id=self.specialist_id, customer_id=customer_id,
                         service_id=service_id, start_time=start, end_time=end,
                         note=note, status="pending")
        self.session.add(booking)
        await self.session.commit()
        await self.session.refresh(booking)
        return booking
