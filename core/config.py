from typing import List
import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", case_sensitive=False, extra="ignore")

    bot_token: str = ""
    bot_username: str = ""
    webhook_secret: str = ""
    webhook_path: str = "/webhook/telegram"
    database_url: str = "postgresql+asyncpg://localhost/booking"
    supabase_url: str = ""
    supabase_key: str = ""
    supabase_bucket: str = "gallery"
    jwt_secret: str = "local-development-only-change-me-32chars"
    backup_encryption_key: str = ""
    super_admin_ids: str = ""
    app_env: str = "development"
    timezone: str = "Asia/Tashkent"
    max_booking_days: int = 30
    pending_expire_hours: int = 12
    base_url: str = "http://localhost:8000"
    max_upload_bytes: int = 5 * 1024 * 1024
    redis_url: str = ""  # optional, e.g. redis://localhost:6379/0 or rediss://...

    @field_validator("database_url", mode="before")
    @classmethod
    def normalize_database_url(cls, value: str) -> str:
        """Accept standard Render/Postgres URLs and adapt them to async SQLAlchemy."""
        if not isinstance(value, str):
            return value
        value = value.strip()
        if value.startswith("postgres://"):
            return "postgresql+asyncpg://" + value[len("postgres://"):]
        if value.startswith("postgresql://"):
            return "postgresql+asyncpg://" + value[len("postgresql://"):]
        return value

    @field_validator("max_booking_days")
    @classmethod
    def validate_booking_days(cls, value: int) -> int:
        if not 1 <= value <= 365:
            raise ValueError("MAX_BOOKING_DAYS must be between 1 and 365")
        return value

    @field_validator("pending_expire_hours")
    @classmethod
    def validate_pending_expiry(cls, value: int) -> int:
        if not 1 <= value <= 168:
            raise ValueError("PENDING_EXPIRE_HOURS must be between 1 and 168")
        return value

    @field_validator("max_upload_bytes")
    @classmethod
    def validate_upload_size(cls, value: int) -> int:
        if not 1024 <= value <= 20 * 1024 * 1024:
            raise ValueError("MAX_UPLOAD_BYTES must be between 1 KB and 20 MB")
        return value

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as exc:
            raise ValueError("TIMEZONE must be a valid IANA timezone") from exc
        return value

    @field_validator("webhook_path")
    @classmethod
    def validate_webhook_path(cls, value: str) -> str:
        if not value.startswith("/") or ".." in value or "?" in value or "#" in value:
            raise ValueError("WEBHOOK_PATH must be an absolute path without query or fragment")
        return value


    @field_validator("super_admin_ids")
    @classmethod
    def validate_admin_ids(cls, value: str) -> str:
        parts = [part.strip() for part in value.split(",") if part.strip()]
        for part in parts:
            if not part.isdigit() or not 0 < int(part) < 2**63:
                raise ValueError("SUPER_ADMIN_IDS must be comma-separated positive Telegram IDs")
        return ",".join(parts)

    @property
    def admin_ids(self) -> List[int]:
        return [int(x.strip()) for x in self.super_admin_ids.split(",") if x.strip()]

    def validate_production_secrets(self) -> None:
        if self.app_env.lower() == "production":
            if self.jwt_secret == "local-development-only-change-me-32chars" or len(self.jwt_secret) < 32 or self.jwt_secret.startswith("generate_"):
                raise RuntimeError("JWT_SECRET must be at least 32 characters in production")
            if not self.bot_token or not self.webhook_secret:
                raise RuntimeError("BOT_TOKEN and WEBHOOK_SECRET are required in production")
            if len(self.webhook_secret) < 32 or self.webhook_secret.startswith("generate_"):
                raise RuntimeError("WEBHOOK_SECRET must be at least 32 characters in production")
            if not self.bot_username or not re.fullmatch(r"[A-Za-z0-9_]{5,32}", self.bot_username) or not self.base_url.startswith("https://") or "your-domain.example" in self.base_url or "localhost" in self.base_url:
                raise RuntimeError("BOT_USERNAME and an HTTPS BASE_URL are required in production")
            if not self.database_url.startswith("postgresql+asyncpg://") or "@host:" in self.database_url or "localhost" in self.database_url:
                raise RuntimeError("DATABASE_URL must be a real PostgreSQL async connection URL in production")
            if not re.fullmatch(r"[0-9a-fA-F]{64}", self.backup_encryption_key):
                raise RuntimeError("BACKUP_ENCRYPTION_KEY must be 32 random bytes encoded as 64 hexadecimal characters")


settings = Settings()
