"""FastAPI application and Telegram webhook."""
import logging
import hmac
import uuid
import subprocess
import sys
from contextlib import asynccontextmanager
from pathlib import Path

from aiogram.types import Update
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select, text
from sqlalchemy.dialects.sqlite import insert as pg_insert

from api.routers.booking import router as booking_router
from api.routers.admin import router as admin_router
from api.routers.specialist import router as specialist_router
from bot.main import bot, dp, setup_webhook
from core.config import settings
from core.security import create_session_token, verify_telegram_init_data
from core.scheduler import start_scheduler, stop_scheduler
from db.models import Base, Specialist, User
from db.session import AsyncSessionLocal, engine

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def run_database_migrations() -> None:
    """Apply pending Alembic migrations before the API accepts requests."""
    project_root = Path(__file__).resolve().parent.parent
    logger.info("Applying database migrations")
    try:
        result = subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=project_root,
            check=True,
            capture_output=True,
            text=True,
            timeout=180,
        )
        if result.stdout.strip():
            logger.info("Database migration output:\\n%s", result.stdout.strip())
        if result.stderr.strip():
            logger.info("Database migration details:\\n%s", result.stderr.strip())
        logger.info("Database migrations completed")
    except subprocess.CalledProcessError as exc:
        logger.error("Database migrations failed (exit %s)", exc.returncode)
        if exc.stdout:
            logger.error("Migration output:\\n%s", exc.stdout.strip())
        if exc.stderr:
            logger.error("Migration error:\\n%s", exc.stderr.strip())
        raise
    except subprocess.TimeoutExpired:
        logger.exception("Database migrations timed out after 180 seconds")
        raise


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings.validate_production_secrets()
    if settings.database_url.startswith("postgresql"):
        run_database_migrations()
    # Alembic can report a revision as already applied even when a previous
    # interrupted/manual deployment left tables missing. create_all is
    # non-destructive: it creates missing tables and leaves existing tables
    # untouched. This guarantees the ORM's core tables exist before webhook
    # updates can reach handlers.
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    logger.info("Database schema presence check completed")
    logger.info("Starting Booking Platform")
    start_scheduler()
    if settings.bot_token and settings.webhook_secret and settings.base_url.startswith("https://"):
        try:
            await setup_webhook(app)
        except Exception:
            logger.exception("Webhook setup failed")
            if settings.app_env.lower() == "production":
                raise
    else:
        logger.warning("Webhook not registered: configure BOT_TOKEN, WEBHOOK_SECRET and HTTPS BASE_URL")
    yield
    stop_scheduler()
    if bot is not None:
        await bot.session.close()
    await engine.dispose()


app = FastAPI(title="Booking Platform", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.base_url.rstrip("/"), "https://web.telegram.org"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Telegram-Bot-Api-Secret-Token"],
)

@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Content-Security-Policy"] = "default-src 'self'; script-src 'self' https://telegram.org; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob: https:; connect-src 'self' https://telegram.org; frame-ancestors https://telegram.org https://web.telegram.org https://*.telegram.org; base-uri 'self'; form-action 'self'"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
    response.headers["Cache-Control"] = "no-store" if request.url.path.startswith("/api/") else "public, max-age=300"
    if settings.app_env.lower() == "production":
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return response

webapp_dir = Path(__file__).resolve().parent.parent / "webapp"
app.mount("/webapp", StaticFiles(directory=str(webapp_dir), html=True), name="webapp")
app.include_router(booking_router)
app.include_router(specialist_router)
app.include_router(admin_router)


@app.get("/api/config")
async def public_config():
    return {"max_booking_days": settings.max_booking_days, "timezone": settings.timezone}


@app.get("/health")
async def health():
    async with engine.begin() as conn:
        await conn.execute(text("SELECT 1"))
    return {"status": "ok", "db": "connected"}


@app.post(settings.webhook_path)
async def telegram_webhook(request: Request):
    if bot is None or not settings.webhook_secret:
        raise HTTPException(503, "Webhook is not configured")
    secret = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
    if not secret or not hmac.compare_digest(secret, settings.webhook_secret):
        raise HTTPException(403, "Forbidden")
    try:
        data = await request.json()
        if not isinstance(data, dict) or "update_id" not in data:
            raise ValueError("Invalid update")
        update = Update.model_validate(data, context={"bot": bot})
        await dp.feed_update(bot, update)
    except Exception:
        logger.exception("Telegram webhook processing failed")
        raise HTTPException(400, "Invalid update")
    return {"ok": True}


@app.post("/api/auth/telegram")
async def auth_telegram(request: Request):
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(400, "Invalid JSON")
    init_data = body.get("initData") if isinstance(body, dict) else None
    verified = verify_telegram_init_data(init_data or "", settings.bot_token)
    user_data = verified.get("user") if verified else None
    if not isinstance(user_data, dict) or not user_data.get("id"):
        raise HTTPException(401, "Invalid Telegram authentication")
    raw_user_id = user_data.get("id")
    if not isinstance(raw_user_id, int) or isinstance(raw_user_id, bool) or not 0 < raw_user_id < 2**63:
        raise HTTPException(401, "Invalid Telegram user")
    telegram_id = raw_user_id
    language_code = str(user_data.get("language_code") or "uz").lower().split("-", 1)[0]
    language = language_code if language_code in {"uz", "ru", "en"} else "uz"
    username = user_data.get("username") if isinstance(user_data.get("username"), str) else None
    first_name = user_data.get("first_name") if isinstance(user_data.get("first_name"), str) else None
    last_name = user_data.get("last_name") if isinstance(user_data.get("last_name"), str) else None
    username = username[:64] if username else None
    first_name = first_name[:128] if first_name else None
    last_name = last_name[:128] if last_name else None
    specialist_id = None
    role = "admin" if telegram_id in settings.admin_ids else "customer"
    async with AsyncSessionLocal() as db:
        upsert = pg_insert(User).values(
            id=uuid.uuid4(), telegram_id=telegram_id,
            username=username, first_name=first_name,
            last_name=last_name, language=language,
        ).on_conflict_do_update(
            index_elements=[User.telegram_id],
            set_={"username": username, "first_name": first_name,
                  "last_name": last_name, "language": language},
        ).returning(User.id)
        user_id = (await db.execute(upsert)).scalar_one()
        spec_result = await db.execute(select(Specialist).where(Specialist.user_id == user_id))
        specialist = spec_result.scalar_one_or_none()
        if role != "admin" and specialist and specialist.is_active and not specialist.is_blocked:
            role, specialist_id = "specialist", str(specialist.id)
        await db.commit()
    token = create_session_token(str(telegram_id), role, specialist_id)
    return {"token": token, "role": role, "specialist_id": specialist_id, "expires_in": 3600}
