import os
import json
import logging
from typing import Optional

logger = logging.getLogger("rag_backend")

REDIS_URL = os.environ.get("REDIS_URL", "redis://localhost:6379/0")
_r = None
_redis_available = True


def get_redis():
    global _r, _redis_available
    if not _redis_available:
        return None
    if _r is None:
        try:
            import redis

            _r = redis.from_url(REDIS_URL, socket_connect_timeout=1)
            _r.ping()
        except Exception as exc:
            logger.warning("Redis unavailable, caching disabled: %s", exc)
            _redis_available = False
            return None
    return _r


def ping_redis() -> bool:
    client = get_redis()
    if client is None:
        return False
    try:
        client.ping()
        return True
    except Exception:
        return False


def get_cached(key: str) -> Optional[dict]:
    client = get_redis()
    if client is None:
        return None
    try:
        value = client.get(key)
        if not value:
            return None
        return json.loads(value)
    except Exception as exc:
        logger.warning("Redis get failed: %s", exc)
        return None


def set_cached(key: str, value: dict, ttl: int = 300) -> None:
    client = get_redis()
    if client is None:
        return
    try:
        client.set(key, json.dumps(value), ex=ttl)
    except Exception as exc:
        logger.warning("Redis set failed: %s", exc)


def clear_user(user_id: int) -> None:
    """Drop a user's cached answers; they are out of date once the user's documents change."""
    client = get_redis()
    if client is None:
        return
    try:
        keys = list(client.scan_iter(match=f"query:{user_id}:*"))
        if keys:
            client.delete(*keys)
    except Exception as exc:
        logger.warning("Redis clear failed: %s", exc)
