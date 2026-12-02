from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase
from core.config import settings

# Database connection pool
import os
_is_sqlite = settings.database_url.startswith("sqlite")
if _is_sqlite:
    _db_path = settings.database_url.split("///", 1)[1]
    _folder = os.path.dirname(_db_path)
    if _folder:
        os.makedirs(_folder, exist_ok=True)
    engine = create_async_engine(settings.database_url, echo=False, connect_args={"timeout": 30})
else:
    engine = create_async_engine(
        settings.database_url,
        echo=False,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=5,
        pool_recycle=1800,
        pool_timeout=30,
    )
AsyncSessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

class Base(DeclarativeBase):
    pass

async def get_db():
    async with AsyncSessionLocal() as session:
        yield session
