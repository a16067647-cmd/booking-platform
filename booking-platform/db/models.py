from sqlalchemy import (
    Column, Integer, BigInteger, String, Text, Boolean, DateTime, ForeignKey, 
    Numeric, JSON, Index, UniqueConstraint, CheckConstraint, text
)
from sqlalchemy.dialects.postgresql import UUID, ARRAY
from sqlalchemy.orm import relationship
from datetime import datetime
import uuid
from db.session import Base

class User(Base):
    __tablename__ = "users"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    telegram_id = Column(BigInteger, unique=True, index=True, nullable=False)
    username = Column(String(64), nullable=True)
    first_name = Column(String(128), nullable=True)
    last_name = Column(String(128), nullable=True)
    language = Column(String(5), default="uz")
    phone = Column(String(32), nullable=True)  # Avoid collecting until encryption and privacy controls are enabled
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class Profession(Base):
    __tablename__ = "professions"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name_uz = Column(String(128), nullable=False)
    name_ru = Column(String(128), nullable=False)
    name_en = Column(String(128), nullable=False)
    client_term_uz = Column(String(64), default="mijoz")
    client_term_ru = Column(String(64), default="клиент")
    client_term_en = Column(String(64), default="client")
    default_revisit_days = Column(Integer, default=30)
    is_active = Column(Boolean, default=True)

class ProfessionRequest(Base):
    __tablename__ = "profession_requests"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    specialist_id = Column(UUID(as_uuid=True), ForeignKey("specialists.id"), nullable=True)
    requested_name = Column(String(128), nullable=False)
    status = Column(String(20), default="pending")  # pending, approved, rejected
    created_at = Column(DateTime, default=datetime.utcnow)
    reviewed_at = Column(DateTime, nullable=True)

class Specialist(Base):
    __tablename__ = "specialists"
    __table_args__ = (CheckConstraint("approval_status IN ('pending', 'approved', 'rejected')", name="ck_specialist_approval_status"),)
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), unique=True, nullable=False)
    profession_id = Column(UUID(as_uuid=True), ForeignKey("professions.id"), nullable=True)
    shop_name = Column(String(128), nullable=False)
    logo_url = Column(String(512), nullable=True)
    phone = Column(String(32), nullable=True)
    address = Column(Text, nullable=True)
    location_link = Column(String(512), nullable=True)
    deep_link_token = Column(String(64), unique=True, index=True, nullable=False)
    is_active = Column(Boolean, default=True)
    is_blocked = Column(Boolean, default=False)
    approval_status = Column(String(20), default="pending", nullable=False, server_default="pending")  # pending, approved, rejected
    subscription_status = Column(String(20), default="active")  # active, overdue, blocked
    due_date = Column(DateTime, nullable=True)
    working_hours = Column(JSON, default=dict)  # {"mon": {"start": "09:00", "end": "18:00"}, ...}
    revisit_days = Column(Integer, default=30)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    user = relationship("User")
    profession = relationship("Profession")

class InviteKey(Base):
    __tablename__ = "invite_keys"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    key_hash = Column(String(128), unique=True, nullable=False)
    created_by = Column(BigInteger, nullable=False)  # telegram id
    expires_at = Column(DateTime, nullable=False)
    used_at = Column(DateTime, nullable=True)
    used_by = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    is_revoked = Column(Boolean, default=False)

class Service(Base):
    __table_args__ = (CheckConstraint("price >= 0", name="ck_service_price_nonnegative"), CheckConstraint("duration_minutes >= 5 AND duration_minutes <= 720", name="ck_service_duration_range"))
    __tablename__ = "services"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    specialist_id = Column(UUID(as_uuid=True), ForeignKey("specialists.id"), index=True, nullable=False)
    name = Column(String(128), nullable=False)
    price = Column(Numeric(12, 2), nullable=False)  # in so'm
    duration_minutes = Column(Integer, nullable=False)
    description = Column(Text, nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)

class Customer(Base):
    __tablename__ = "customers"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    specialist_id = Column(UUID(as_uuid=True), ForeignKey("specialists.id"), index=True, nullable=False)
    notes = Column(Text, nullable=True)
    opt_out_reminders = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    __table_args__ = (UniqueConstraint("user_id", "specialist_id", name="uq_customer_user_specialist"),)

class Booking(Base):
    __table_args__ = (CheckConstraint("start_time < end_time", name="ck_booking_start_before_end"),)
    __tablename__ = "bookings"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    specialist_id = Column(UUID(as_uuid=True), ForeignKey("specialists.id"), index=True, nullable=False)
    customer_id = Column(UUID(as_uuid=True), ForeignKey("customers.id"), nullable=False)
    service_id = Column(UUID(as_uuid=True), ForeignKey("services.id"), nullable=False)
    start_time = Column(DateTime, nullable=False, index=True)
    end_time = Column(DateTime, nullable=False)
    status = Column(String(20), default="pending")  # pending, accepted, declined, cancelled, completed
    note = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    # Exclusion constraint for no double booking would be added in migration

class VisitRecord(Base):
    __tablename__ = "visit_records"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    specialist_id = Column(UUID(as_uuid=True), ForeignKey("specialists.id"), index=True, nullable=False)
    customer_id = Column(UUID(as_uuid=True), ForeignKey("customers.id"), nullable=True)
    booking_id = Column(UUID(as_uuid=True), ForeignKey("bookings.id"), nullable=True)
    amount = Column(Numeric(12, 2), nullable=False)
    expenses = Column(Numeric(12, 2), default=0)
    note = Column(Text, nullable=True)
    recorded_at = Column(DateTime, default=datetime.utcnow)

class GalleryPhoto(Base):
    __tablename__ = "gallery_photos"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    specialist_id = Column(UUID(as_uuid=True), ForeignKey("specialists.id"), index=True, nullable=False)
    file_path = Column(String(512), nullable=False)
    thumbnail_path = Column(String(512), nullable=True)
    uploaded_at = Column(DateTime, default=datetime.utcnow)

class Payment(Base):
    __tablename__ = "payments"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    specialist_id = Column(UUID(as_uuid=True), ForeignKey("specialists.id"), index=True, nullable=False)
    amount = Column(Numeric(12, 2), nullable=False)
    paid_at = Column(DateTime, default=datetime.utcnow)
    marked_by = Column(BigInteger, nullable=False)  # admin telegram id
    period_start = Column(DateTime, nullable=True)
    period_end = Column(DateTime, nullable=True)

class AuditLog(Base):
    __tablename__ = "audit_log"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    actor_telegram_id = Column(BigInteger, nullable=False)
    action = Column(String(128), nullable=False)
    details = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

# Indexes for performance
Index("ix_bookings_specialist_time", Booking.specialist_id, Booking.start_time)
Index("ix_specialists_approval_status", Specialist.approval_status)
Index("ix_customers_specialist", Customer.specialist_id)


class ReminderLog(Base):
    __tablename__ = "reminder_logs"
    __table_args__ = (UniqueConstraint("booking_id", "reminder_type", name="uq_reminder_booking_type"),)
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    booking_id = Column(UUID(as_uuid=True), ForeignKey("bookings.id", ondelete="CASCADE"), nullable=False, index=True)
    reminder_type = Column(String(32), nullable=False)  # 24h, 2h, revisit
    sent_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class WaitlistEntry(Base):
    __tablename__ = "waitlist_entries"
    __table_args__ = (
        Index("ix_waitlist_specialist_date", "specialist_id", "preferred_date"),
        UniqueConstraint("customer_id", "specialist_id", "service_id", "preferred_date", name="uq_waitlist_customer_slot"),
    )
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    specialist_id = Column(UUID(as_uuid=True), ForeignKey("specialists.id"), nullable=False, index=True)
    customer_id = Column(UUID(as_uuid=True), ForeignKey("customers.id"), nullable=False)
    service_id = Column(UUID(as_uuid=True), ForeignKey("services.id"), nullable=True)
    preferred_date = Column(DateTime, nullable=False)
    preferred_start = Column(DateTime, nullable=True)  # optional specific time window
    preferred_end = Column(DateTime, nullable=True)
    status = Column(String(20), default="waiting")  # waiting, notified, expired, converted, cancelled
    notified_at = Column(DateTime, nullable=True)
    expires_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    note = Column(Text, nullable=True)


class FavoriteSpecialist(Base):
    __tablename__ = "favorite_specialists"
    __table_args__ = (UniqueConstraint("user_id", "specialist_id", name="uq_favorite_user_specialist"),)
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    specialist_id = Column(UUID(as_uuid=True), ForeignKey("specialists.id"), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)


class Referral(Base):
    __tablename__ = "referrals"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    referrer_user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    referee_user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    code = Column(String(16), unique=True, nullable=False, index=True)
    used_at = Column(DateTime, nullable=True)
    reward_given = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)


class AvailabilityTemplate(Base):
    __tablename__ = "availability_templates"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    specialist_id = Column(UUID(as_uuid=True), ForeignKey("specialists.id"), nullable=False, index=True)
    name = Column(String(64), nullable=False)
    # JSON: {"mon": ["09:00-18:00"], "tue": [...], ...} or full schedule override
    schedule = Column(JSON, nullable=False)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
