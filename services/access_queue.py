"""Redis-backed rolling daily wait policy for Free gated-content opens.

This queue intentionally uses no database tables. Redis is the shared authority
across workers/devices; in-memory fallback is suitable only for local development.
"""
from datetime import datetime, timezone
import hashlib
import json
import secrets
import time

from methods.redis_client import get_redis_client

WAIT_TIERS = ((0, 5), (3, 30), (8, 60))
ACCESS_WINDOW_SECONDS = 600
DAY_SECONDS = 86400


def _uid_key(user_id):
    return hashlib.sha256(str(user_id).encode()).hexdigest()


def _keys(user_id):
    day = datetime.now(timezone.utc).strftime('%Y-%m-%d')
    uid = _uid_key(user_id)
    return f'accessq:opens:{uid}:{day}', f'accessq:wait:{uid}', f'accessq:ticket:{uid}'


def _wait_minutes(opens):
    result = 5
    for threshold, minutes in WAIT_TIERS:
        if opens >= threshold:
            result = minutes
    return result


def request_access(user_id, content_type, content_id):
    """Return an existing timer unchanged or create one from today's open count."""
    redis = get_redis_client()
    opens_key, wait_key, ticket_key = _keys(user_id)
    now = int(time.time())
    existing = redis.get(wait_key)
    if existing:
        payload = json.loads(existing)
        ready_at = int(payload['ready_at'])
        return {'status': 'waiting' if now < ready_at else 'ready', 'ready_at': ready_at,
                'seconds_left': max(0, ready_at-now), 'opens_today': int(redis.get(opens_key) or 0)}
    opens = int(redis.get(opens_key) or 0)
    wait_seconds = _wait_minutes(opens) * 60
    ready_at = now + wait_seconds
    redis.setex(wait_key, wait_seconds + ACCESS_WINDOW_SECONDS,
                json.dumps({'ready_at': ready_at, 'content_type': content_type, 'content_id': str(content_id)}))
    redis.delete(ticket_key)
    return {'status': 'waiting' if wait_seconds else 'ready', 'ready_at': ready_at,
            'seconds_left': wait_seconds, 'opens_today': opens}


def claim_access(user_id):
    """Consume a ready timer, count a successful open, and issue a one-use token."""
    redis = get_redis_client()
    opens_key, wait_key, ticket_key = _keys(user_id)
    raw = redis.get(wait_key)
    if raw is None:
        return None
    payload = json.loads(raw)
    ready_at = int(payload['ready_at'])
    now = int(time.time())
    if now < ready_at:
        return {'status': 'waiting', 'seconds_left': ready_at-now, 'ready_at': ready_at}
    ticket = secrets.token_urlsafe(32)
    redis.setex(ticket_key, ACCESS_WINDOW_SECONDS, json.dumps({
        'hash': hashlib.sha256(ticket.encode()).hexdigest(),
        'content_type': payload['content_type'], 'content_id': payload['content_id']}))
    redis.delete(wait_key)
    return {'status': 'claimed', 'ticket': ticket, 'content_type': payload['content_type'],
            'content_id': payload['content_id']}


def verify_ticket(user_id, ticket):
    """One-time ticket verification. Redis GETDEL prevents replay."""
    if not ticket:
        return False
    redis = get_redis_client()
    opens_key, _, ticket_key = _keys(user_id)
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
