"""Super-admin Telegram commands for specialist application moderation."""
import logging
from uuid import UUID

from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message
from sqlalchemy import select

from core.config import settings
from core.cache import cache_delete
from bot.keyboards.common import open_miniapp_keyboard
from db.models import AuditLog, Specialist, User
from db.session import AsyncSessionLocal

logger = logging.getLogger(__name__)
router = Router()


def is_super_admin(telegram_id: int) -> bool:
    return telegram_id in settings.admin_ids


@router.message(Command("adminpanel"))
async def open_admin_panel(message: Message):
    if not message.from_user or not is_super_admin(message.from_user.id):
        await message.answer("Ruxsat yo‘q.")
        return
    if not settings.base_url.startswith("https://"):
        await message.answer("Admin panel uchun HTTPS domen sozlanmagan.")
        return
    await message.answer(
        "Super-admin panelini oching:",
        reply_markup=open_miniapp_keyboard(f"{settings.base_url.rstrip('/')}/webapp", "Admin panel"),
    )


@router.message(Command("pending"))
async def list_pending_specialists(message: Message):
    if not message.from_user or not is_super_admin(message.from_user.id):
        await message.answer("Ruxsat yo‘q.")
        return
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(Specialist, User).join(User, Specialist.user_id == User.id)
            .where(Specialist.approval_status == "pending")
            .order_by(Specialist.created_at.asc()).limit(30)
        )
        rows = result.all()
    if not rows:
        await message.answer("Kutilayotgan arizalar yo‘q.")
        return
    lines = ["⏳ Tasdiqlash kutilmoqda:"]
    for specialist, owner in rows:
        lines.append(
            f"\n• {specialist.shop_name} — {owner.first_name or 'Noma’lum'}"
            f"\nID: {specialist.id}"
            f"\nTasdiqlash: /approve {specialist.id}"
            f"\nRad etish: /reject {specialist.id}"
        )
    await message.answer("\n".join(lines))


async def moderate_specialist(message: Message, status: str):
    if not message.from_user or not is_super_admin(message.from_user.id):
        await message.answer("Ruxsat yo‘q.")
        return
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) != 2:
        await message.answer("Foydalanish: /approve SPECIALIST_ID" if status == "approved" else "Foydalanish: /reject SPECIALIST_ID")
        return
    try:
        specialist_id = UUID(parts[1].strip())
    except ValueError:
        await message.answer("Specialist ID noto‘g‘ri.")
        return
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(Specialist, User).join(User, Specialist.user_id == User.id)
            .where(Specialist.id == specialist_id).with_for_update()
        )
        row = result.one_or_none()
        if not row:
            await message.answer("Mutaxassis topilmadi.")
            return
        specialist, owner = row
        previous = specialist.approval_status
        specialist.approval_status = status
        db.add(AuditLog(actor_telegram_id=message.from_user.id, action=f"specialist_{status}",
                        details={"specialist_id": str(specialist.id), "previous_status": previous}))
        owner_telegram_id = owner.telegram_id
        deep_link_token = specialist.deep_link_token
        await db.commit()
    await cache_delete(f"spec:{deep_link_token}")
    await message.answer("✅ Mutaxassis tasdiqlandi." if status == "approved" else "Ariza rad etildi.")
    try:
        if status == "approved":
            public_link = f"https://t.me/{settings.bot_username}?start={specialist.deep_link_token}"
            notification = f"✅ Arizangiz tasdiqlandi. Endi biznes profilingiz mijozlarga ochiq.\n\nHavola: {public_link}"
        else:
            notification = "Arizangiz hozircha rad etildi. Qo‘shimcha ma’lumot uchun administrator bilan bog‘laning."
        await message.bot.send_message(owner_telegram_id, notification)
    except Exception:
        logger.exception("Could not notify specialist about moderation decision")


@router.message(Command("approve"))
async def approve_specialist(message: Message):
    await moderate_specialist(message, "approved")


@router.message(Command("reject"))
async def reject_specialist(message: Message):
    await moderate_specialist(message, "rejected")
