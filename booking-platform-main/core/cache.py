"""Optional Redis cache with in-memory fallback."""
import json
import logging
from typing import Any, Optional
from datetime import datetime

try:
    import redis.asyncio as redis
except ImportError:
    redis = None

from core.config import settings

logger = logging.getLogger(__name__)

_redis_client: Optional[Any] = None
_memory_cache: dict = {}
_TTL = 45

async def get_redis():
    global _redis_client
    if _redis_client is not None:
        return _redis_client
    if settings.redis_url and redis:
        try:
            _redis_client = redis.from_url(settings.redis_url, decode_responses=True)
            await _redis_client.ping()
            logger.info("Redis cache connected")
            return _redis_client
        except Exception as e:
            logger.warning(f"Redis unavailable, falling back to memory: {e}")
            _redis_client = None
    return None

async def cache_get(key: str) -> Optional[Any]:
    r = await get_redis()
    if r:
        try:
            val = await r.get(key)
            return json.loads(val) if val else None
        except Exception:
            pass
    # Memory fallback
    item = _memory_cache.get(key)
    if item and item["exp"] > datetime.utcnow().timestamp():
        return item["data"]
    return None

async def cache_set(key: str, data: Any, ttl: int = _TTL):
    r = await get_redis()
    if r:
        try:
            await r.setex(key, ttl, json.dumps(data))
            return
        except Exception:
            pass
    # Memory fallback
    _memory_cache[key] = {"data": data, "exp": datetime.utcnow().timestamp() + ttl}
    if len(_memory_cache) > 500:
        oldest = min(_memory_cache, key=lambda k: _memory_cache[k]["exp"])
        _memory_cache.pop(oldest, None)


async def cache_delete(key: str) -> None:
    """Delete one cached entry from Redis and the local fallback."""
    _memory_cache.pop(key, None)
    r = await get_redis()
    if r:
        try:
            await r.delete(key)
        except Exception:
            logger.warning("Could not invalidate Redis cache key %s", key)
