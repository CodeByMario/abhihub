"""Best-effort operational counters for search and file delivery.

Counters are observational only: Redis failures never block user requests.
Keys expire after 8 days and include UTC date for simple daily analysis.
"""
from datetime import datetime, timezone
import logging

log = logging.getLogger("usage.meter")


def record_usage(operation: str, *, source: str = "unknown", count: int = 1, bytes_sent: int = 0):
    if operation not in {"search", "file_delivery"}:
        return
    try:
        from methods.redis_client import get_redis_client
        day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        redis = get_redis_client()
        base = f"usage:v1:{operation}:{source}:{day}"
        redis.incrby(f"{base}:requests", max(0, int(count)))
        redis.expire(f"{base}:requests", 691200)
        if bytes_sent > 0:
            redis.incrby(f"{base}:bytes", int(bytes_sent))
            redis.expire(f"{base}:bytes", 691200)
    except Exception as exc:
        log.debug("Usage metering unavailable (%s)", type(exc).__name__)
