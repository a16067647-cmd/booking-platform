"""Super-admin moderation endpoints. Access is granted only to configured Telegram admin IDs."""
import logging
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.main import bot
from core.security import require_role
from core.cache import cache_delete
from db.models import AuditLog, Specialist, User
from db.session import get_db

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.get("/specialists")
async def list_specialists(
    status: str = Query(default="pending", pattern="^(pending|approved|rejected)$"),
    limit: int = Query(default=50, ge=1, le=100),
    claims: dict = Depends(require_role("admin")),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Specialist, User)
        .join(User, Specialist.user_id == User.id)
        .where(Specialist.approval_status == status)
        .order_by(Specialist.created_at.asc())
        .limit(limit)
    )
    return {
        "specialists": [
            {
                "id": str(specialist.id),
                "shop_name": specialist.shop_name,
                "profession_id": str(specialist.profession_id) if specialist.profession_id else None,
                "telegram_id": user.telegram_id,
                "username": user.username,
                "first_name": user.first_name,
                "phone": specialist.phone,
                "address": specialist.address,
                "created_at": specialist.created_at.isoformat() if specialist.created_at else None,
                "approval_status": specialist.approval_status,
            }
            for specialist, user in result.all()
        ]
    }


@router.patch("/specialists/{specialist_id}/approval")
async def set_specialist_approval(
    specialist_id: UUID,
    status: str = Query(pattern="^(approved|rejected)$"),
    claims: dict = Depends(require_role("admin")),
    db: AsyncSession = Depends(get_db),
):
    try:
        actor_id = int(claims["sub"])
    except (KeyError, TypeError, ValueError):
        raise HTTPException(401, "Invalid admin session")

    result = await db.execute(
        select(Specialist, User)
        .join(User, Specialist.user_id == User.id)
        .where(Specialist.id == specialist_id)
        .with_for_update()
    )
    row = result.one_or_none()
    if not row:
        raise HTTPException(404, "Specialist not found")
    specialist, owner = row
    previous = specialist.approval_status
    specialist.approval_status = status
    db.add(AuditLog(
        actor_telegram_id=actor_id,
        action=f"specialist_{status}",
        details={"specialist_id": str(specialist.id), "previous_status": previous},
    ))
    await db.commit()
    await cache_delete(f"spec:{specialist.deep_link_token}")

    if bot is not None:
        try:
            if status == "approved":
                from core.config import settings
                public_link = f"https://t.me/{settings.bot_username}?start={specialist.deep_link_token}"
                message = f"✅ Arizangiz tasdiqlandi. Endi biznes profilingiz mijozlarga ochiq.\n\nHavola: {public_link}"
            else:
                message = "Arizangiz hozircha rad etildi. Qo‘shimcha ma’lumot uchun administrator bilan bog‘laning."
            await bot.send_message(owner.telegram_id, message)
        except Exception:
            logger.exception("Could not notify specialist about approval decision")

    return {"ok": True, "specialist_id": str(specialist.id), "approval_status": status}
