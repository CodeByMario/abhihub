"""Process-local, server-side API request limits."""
from __future__ import annotations

import hashlib
import math
import threading
import time
from collections import OrderedDict, deque
from dataclasses import dataclass, field

_MAX_BUCKETS = 20_000
_BUCKET_RETENTION_SECONDS = 900
_BUCKETS: OrderedDict[str, "_RateLimitBucket"] = OrderedDict()
_LOCK = threading.RLock()


@dataclass
class _RateLimitBucket:
    identity: str
    identity_type: str
    scope: str
    timestamps: deque[float] = field(default_factory=deque)
    max_requests: int = 0
    window_seconds: int = 0
    blocked_requests: int = 0
    last_limited_at: float | None = None
    last_seen_monotonic: float = 0
    last_seen_at: float = 0


def _bucket_id(kind: str, principal: str) -> str:
    value = f"{kind}:{principal}".encode("utf-8", errors="replace")
    return hashlib.sha256(value).hexdigest()


def check_api_rate_limit(
    kind: str,
    principal: str,
    *,
    max_requests: int,
    window_seconds: int,
    now: float | None = None,
    scope: str = "API",
    identity_label: str | None = None,
) -> tuple[bool, int]:
    """Atomically admit a request and return ``(allowed, retry_after_seconds)``."""
    if max_requests < 1 or window_seconds < 1 or not principal:
        raise ValueError("A principal and positive rate-limit values are required")

    current = time.monotonic() if now is None else now
    key = _bucket_id(kind, principal)
    cutoff = current - window_seconds
    identity_type = "user" if kind.endswith("user") else "ip"
    label = (identity_label or principal)[:200]
    scope = scope[:50]
    wall_time = time.time()

    with _LOCK:
        bucket = _BUCKETS.get(key)
        if bucket is None:
            if len(_BUCKETS) >= _MAX_BUCKETS:
                expired_keys = [
                    bucket_key
                    for bucket_key, candidate in _BUCKETS.items()
                    if current - candidate.last_seen_monotonic > max(
                        _BUCKET_RETENTION_SECONDS, candidate.window_seconds
                    )
                ]
                for bucket_key in expired_keys:
                    _BUCKETS.pop(bucket_key, None)
                while len(_BUCKETS) >= _MAX_BUCKETS:
                    _BUCKETS.popitem(last=False)
            bucket = _RateLimitBucket(
                identity=label,
                identity_type=identity_type,
                scope=scope,
            )
            _BUCKETS[key] = bucket

        bucket.identity = label
        bucket.identity_type = identity_type
        bucket.scope = scope
        bucket.max_requests = max_requests
        bucket.window_seconds = window_seconds
        bucket.last_seen_monotonic = current
        bucket.last_seen_at = wall_time

        while bucket.timestamps and bucket.timestamps[0] <= cutoff:
            bucket.timestamps.popleft()

        _BUCKETS.move_to_end(key)
        if len(bucket.timestamps) >= max_requests:
            retry_after = max(1, math.ceil(bucket.timestamps[0] + window_seconds - current))
            bucket.blocked_requests += 1
            bucket.last_limited_at = wall_time
            return False, retry_after

        bucket.timestamps.append(current)
        return True, 0


def get_api_rate_limit_stats(*, limit: int = 100, now: float | None = None) -> list[dict]:
    """Return recent in-process rate-limit activity for the admin dashboard."""
    if limit < 1:
        raise ValueError("A positive result limit is required")

    current = time.monotonic() if now is None else now
    rows = []
    with _LOCK:
        for key, bucket in list(_BUCKETS.items()):
            if current - bucket.last_seen_monotonic > max(
                _BUCKET_RETENTION_SECONDS, bucket.window_seconds
            ):
                _BUCKETS.pop(key, None)
                continue

            cutoff = current - bucket.window_seconds
            while bucket.timestamps and bucket.timestamps[0] <= cutoff:
                bucket.timestamps.popleft()

            request_count = len(bucket.timestamps)
            rows.append({
                "identity": bucket.identity,
                "identity_type": bucket.identity_type,
                "scope": bucket.scope,
                "requests": request_count,
                "limit": bucket.max_requests,
                "window_seconds": bucket.window_seconds,
                "remaining": max(0, bucket.max_requests - request_count),
                "limited_now": request_count >= bucket.max_requests,
                "blocked_requests": bucket.blocked_requests,
                "last_limited_at": bucket.last_limited_at,
                "last_seen_at": bucket.last_seen_at,
            })

    rows.sort(
        key=lambda row: (
            max(row["last_seen_at"], row["last_limited_at"] or 0),
            row["requests"],
        ),
        reverse=True,
    )
    return rows[:limit]


def clear_api_rate_limits() -> None:
    """Clear in-memory state; intended for isolated tests and process shutdown."""
    with _LOCK:
        _BUCKETS.clear()
