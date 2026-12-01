"""Application clock helpers. Booking timestamps are stored as naive local time."""
from datetime import datetime
from zoneinfo import ZoneInfo
from core.config import settings


def local_now() -> datetime:
    return datetime.now(ZoneInfo(settings.timezone)).replace(tzinfo=None)


def local_date():
    return local_now().date()
