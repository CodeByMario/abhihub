"""Redis-backed rolling daily wait policy for Free gated-content opens.

This queue intentionally uses no database tables. Redis is the shared authority
across workers/devices; in-memory fallback is suitable only for local development.
"""
from datetime import datetime, timezone
import hashlib
import json
import os
import secrets
import time

from methods.redis_client import get_redis_client

WAIT_TIERS_SECONDS = ((0, 5), (3, 10), (8, 15))
ACCESS_WINDOW_SECONDS = 600
DAY_SECONDS = 86400
CPU_LOAD_THRESHOLD_PCT = float(os.getenv('ACCESS_QUEUE_CPU_PCT', '75'))
LOADAVG_RATIO_THRESHOLD = float(os.getenv('ACCESS_QUEUE_LOAD_RATIO', '0.85'))


def is_server_under_load():
    """Return True only when CPU/load metrics or budget state indicate real load."""
    try:
        import psutil
        if psutil.cpu_percent(interval=None) >= CPU_LOAD_THRESHOLD_PCT:
            return True
    except Exception:
        pass
    try:
        if hasattr(os, 'getloadavg'):
            cores = max(1, os.cpu_count() or 1)
            if (os.getloadavg()[0] / cores) >= LOADAVG_RATIO_THRESHOLD:
                return True
    except Exception:
        pass
    try:
        from methods.load_governor import DEFAULT_DAILY_CPU_BUDGET_MS, get_load_state
        if DEFAULT_DAILY_CPU_BUDGET_MS > 0 and get_load_state() in ('yellow', 'red'):
            return True
    except Exception:
        pass
    return False


def _uid_key(user_id):
    return hashlib.sha256(str(user_id).encode()).hexdigest()


def _item_key(content_type=None, content_id=None):
    raw = f'{content_type or ""}:{content_id or ""}'
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def _keys(user_id, content_type=None, content_id=None):
    day = datetime.now(timezone.utc).strftime('%Y-%m-%d')
    uid = _uid_key(user_id)
    cid = _item_key(content_type, content_id)
    return f'accessq:opens:{uid}:{day}', f'accessq:wait:{uid}:{cid}', f'accessq:ticket:{uid}:{cid}'


def _wait_seconds(opens):
    result = WAIT_TIERS_SECONDS[0][1]
    for threshold, seconds in WAIT_TIERS_SECONDS:
        if opens >= threshold:
            result = seconds
    return result


def request_access(user_id, content_type, content_id):
    """Return an existing per-item timer or create a short one only under load."""
    redis = get_redis_client()
    opens_key, wait_key, ticket_key = _keys(user_id, content_type, content_id)
    now = int(time.time())
    opens = int(redis.get(opens_key) or 0)
    if not is_server_under_load():
        return {'status': 'ready', 'ready_at': now, 'seconds_left': 0,
                'opens_today': opens, 'under_load': False}
    existing = redis.get(wait_key)
    if existing:
        payload = json.loads(existing)
        ready_at = int(payload['ready_at'])
        return {'status': 'waiting' if now < ready_at else 'ready', 'ready_at': ready_at,
                'seconds_left': max(0, ready_at - now), 'opens_today': opens, 'under_load': True}
    wait_seconds = _wait_seconds(opens)
    ready_at = now + wait_seconds
    redis.setex(wait_key, wait_seconds + ACCESS_WINDOW_SECONDS,
                json.dumps({'ready_at': ready_at, 'content_type': content_type, 'content_id': str(content_id)}))
    redis.delete(ticket_key)
    return {'status': 'waiting' if wait_seconds else 'ready', 'ready_at': ready_at,
            'seconds_left': wait_seconds, 'opens_today': opens, 'under_load': True}


def claim_access(user_id, content_type=None, content_id=None):
    """Consume a ready per-item timer and issue a one-use token."""
    redis = get_redis_client()
    _, wait_key, ticket_key = _keys(user_id, content_type, content_id)
    now = int(time.time())
    raw = redis.get(wait_key)
    if raw is None:
        if not is_server_under_load() and content_type and content_id:
            ticket = secrets.token_urlsafe(32)
            redis.setex(ticket_key, ACCESS_WINDOW_SECONDS, json.dumps({
                'hash': hashlib.sha256(ticket.encode()).hexdigest(),
                'content_type': content_type, 'content_id': str(content_id)}))
            return {'status': 'claimed', 'ticket': ticket, 'content_type': content_type,
                    'content_id': str(content_id)}
        return None
    payload = json.loads(raw)
    ready_at = int(payload['ready_at'])
    if now < ready_at:
        return {'status': 'waiting', 'seconds_left': ready_at - now, 'ready_at': ready_at}
    ticket = secrets.token_urlsafe(32)
    redis.setex(ticket_key, ACCESS_WINDOW_SECONDS, json.dumps({
        'hash': hashlib.sha256(ticket.encode()).hexdigest(),
        'content_type': payload['content_type'], 'content_id': payload['content_id']}))
    redis.delete(wait_key)
    return {'status': 'claimed', 'ticket': ticket, 'content_type': payload['content_type'],
            'content_id': payload['content_id']}


def verify_ticket(user_id, ticket, content_type=None, content_id=None):
    """One-time ticket verification. Redis GETDEL prevents replay."""
    if not ticket:
        return False
    redis = get_redis_client()
    opens_key, _, ticket_key = _keys(user_id, content_type, content_id)
    stored = redis.get(ticket_key)
    if not stored:
        return False
    data = json.loads(stored)
    if not secrets.compare_digest(str(data.get('hash', '')), hashlib.sha256(ticket.encode()).hexdigest()):
        return False
    redis.getdel(ticket_key)
    redis.incr(opens_key)
    redis.expire(opens_key, DAY_SECONDS * 2)
    return data
