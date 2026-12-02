"""Background jobs. Jobs are idempotent and safe to re-run."""
import logging
from datetime import datetime, timedelta
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy import select
from db.session import AsyncSessionLocal
from db.models import Booking, Customer, Specialist, User, ReminderLog, VisitRecord
from core.config import settings
from core.time import local_now

logger = logging.getLogger(__name__)
scheduler = AsyncIOScheduler(timezone=settings.timezone)

async def expire_pending_bookings():
    cutoff = datetime.utcnow() - timedelta(hours=settings.pending_expire_hours)
    expired_users = []
    async with AsyncSessionLocal() as db:
        result = await db.execute(select(Booking, User).join(Customer, Booking.customer_id == Customer.id).join(User, Customer.user_id == User.id).where(Booking.status == "pending", Booking.created_at < cutoff).with_for_update(skip_locked=True))
        rows = result.all()
        for booking, user in rows:
            booking.status = "cancelled"
            expired_users.append((user.telegram_id, booking.start_time))
        await db.commit()
    from bot.main import bot
    if bot is not None:
        for telegram_id, start_time in expired_users:
            try:
                await bot.send_message(telegram_id, f"Bron so‘rovingiz tasdiqlash muddati tugagani uchun bekor qilindi: {start_time:%d.%m %H:%M}")
            except Exception:
                logger.exception("Expiry notification failed")
    logger.info("Expired %d pending bookings", len(expired_users))

async def send_appointment_reminders():
    """Send 24h and 2h reminders once per booking and reminder type."""
    from bot.main import bot
    if bot is None:
        return
    now = local_now()
    windows = [(now + timedelta(hours=24), now + timedelta(hours=24, minutes=30), "24h", "24 soat"),
               (now + timedelta(hours=2), now + timedelta(hours=2, minutes=30), "2h", "2 soat")]
    async with AsyncSessionLocal() as db:
        for start, end, kind, label in windows:
            result = await db.execute(select(Booking, Customer, User, Specialist).join(Customer, Booking.customer_id == Customer.id).join(User, Customer.user_id == User.id).join(Specialist, Booking.specialist_id == Specialist.id).where(Booking.status == "accepted", Booking.start_time >= start, Booking.start_time < end))
            for booking, customer, user, specialist in result.all():
                if customer.opt_out_reminders:
                    continue
                logged = await db.execute(select(ReminderLog.id).where(ReminderLog.booking_id == booking.id, ReminderLog.reminder_type == kind))
                if logged.scalar_one_or_none():
                    continue
                try:
                    await bot.send_message(user.telegram_id, f"Eslatma: uchrashuvingizga {label} qoldi. {booking.start_time:%d.%m %H:%M}")
                    db.add(ReminderLog(booking_id=booking.id, reminder_type=kind))
                    await db.commit()
                except Exception:
                    await db.rollback()
                    logger.exception("Reminder delivery failed for booking %s", booking.id)

async def send_revisit_reminders():
    """Send one revisit reminder after specialist-configured days, respecting opt-out."""
    from bot.main import bot
    if bot is None:
        return
    cutoff = datetime.utcnow()
    async with AsyncSessionLocal() as db:
        result = await db.execute(select(VisitRecord, Customer, User, Specialist, Booking).join(Customer, VisitRecord.customer_id == Customer.id).join(User, Customer.user_id == User.id).join(Specialist, VisitRecord.specialist_id == Specialist.id).join(Booking, VisitRecord.booking_id == Booking.id).where(Booking.status == "completed"))
        for visit, customer, user, specialist, booking in result.all():
            if customer.opt_out_reminders or not specialist.revisit_days or visit.recorded_at > cutoff - timedelta(days=specialist.revisit_days):
                continue
            logged = await db.execute(select(ReminderLog.id).where(ReminderLog.booking_id == booking.id, ReminderLog.reminder_type == "revisit"))
            if logged.scalar_one_or_none():
                continue
            try:
                await bot.send_message(user.telegram_id, f"Siz {specialist.shop_name} xizmatidan yana foydalanishingiz mumkin. Yangi vaqt tanlash uchun havola: https://t.me/{settings.bot_username}?start={specialist.deep_link_token}")
                db.add(ReminderLog(booking_id=booking.id, reminder_type="revisit"))
                await db.commit()
            except Exception:
                await db.rollback()
                logger.exception("Revisit reminder failed for booking %s", booking.id)

async def send_daily_summaries():
    """Send daily earnings/booking summary to specialists at 21:00."""
    from bot.main import bot
    if bot is None:
        return
    today = local_now().date()
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(Specialist, User).join(User, Specialist.user_id == User.id).where(Specialist.is_active == True, Specialist.is_blocked == False, Specialist.approval_status == "approved")
        )
        for specialist, user in result.all():
            bookings = await db.execute(
                select(Booking).where(
                    Booking.specialist_id == specialist.id,
                    Booking.status == "accepted",
                    Booking.start_time >= datetime.combine(today, datetime.min.time()),
                    Booking.start_time < datetime.combine(today, datetime.min.time()) + timedelta(days=1)
                )
            )
            count = len(bookings.scalars().all())
            if count > 0:
                try:
                    await bot.send_message(
                        user.telegram_id,
                        f"📊 Bugungi hisobot\n\nBronlar: {count} ta\n\nErtangi kun uchun bo‘sh vaqtlaringizni tekshiring."
                    )
                except Exception:
                    logger.exception("Daily summary failed for %s", specialist.id)

async def nightly_backup():
    """Create an encrypted database backup; failure is logged without stopping jobs."""
    from core.backup import create_backup
    try:
        path = await create_backup()
        logger.info("Encrypted database backup created: %s", path.name)
    except Exception:
        logger.exception("Encrypted database backup failed")


def start_scheduler():
    if scheduler.running:
        return
    scheduler.add_job(expire_pending_bookings, CronTrigger(minute="*/15"), id="expire_pending", replace_existing=True, max_instances=1)
    scheduler.add_job(send_appointment_reminders, CronTrigger(minute="*/30"), id="appointment_reminders", replace_existing=True, max_instances=1)
    scheduler.add_job(send_revisit_reminders, CronTrigger(hour=10), id="revisit_reminders", replace_existing=True, max_instances=1)
    scheduler.add_job(send_daily_summaries, CronTrigger(hour=21), id="daily_summaries", replace_existing=True, max_instances=1)
    scheduler.add_job(nightly_backup, CronTrigger(hour=3), id="nightly_backup_notice", replace_existing=True, max_instances=1)
    scheduler.start()
    logger.info("Scheduler started")


def stop_scheduler():
    if scheduler.running:
        scheduler.shutdown(wait=False)
