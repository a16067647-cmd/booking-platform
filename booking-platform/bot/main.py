"""Telegram Bot entry point using aiogram 3.x in webhook mode."""
from aiogram import Bot, Dispatcher
from fastapi import FastAPI
from core.config import settings
from bot.handlers.start import router as start_router
from bot.handlers.specialist import router as specialist_router
from bot.handlers.admin import router as admin_router
from bot.handlers.booking import router as booking_router
from bot.handlers.walkin import router as walkin_router
import logging

logger = logging.getLogger(__name__)
# A local development environment can import the API without a real token.
bot = Bot(token=settings.bot_token) if settings.bot_token else None
dp = Dispatcher()
dp.include_router(start_router)
dp.include_router(specialist_router)
dp.include_router(admin_router)
dp.include_router(booking_router)
dp.include_router(walkin_router)

async def setup_webhook(app: FastAPI):
    if bot is None:
        raise RuntimeError("BOT_TOKEN is not configured")
    webhook_url = f"{settings.base_url.rstrip('/')}{settings.webhook_path}"
    await bot.set_webhook(url=webhook_url, secret_token=settings.webhook_secret)
    logger.info("Telegram webhook configured")
