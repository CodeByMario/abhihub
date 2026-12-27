"""Per-process load shedding: refuse early instead of letting requests pile up.

Free and anonymous visitors may use only part of the capacity, so premium users
always have room. Limits apply to each gunicorn worker separately.
"""
import os
import threading

from flask import g, jsonify, request, session

# /socket.io is excluded because its requests stay open for a long time.
EXEMPT_PREFIXES = ('/static/', '/health', '/api/health', '/api/webhooks/', '/socket.io', '/sw.js')

_active = 0
_lock = threading.Lock()


def _int_env(name, default):
    try:
        return max(1, int(os.getenv(name, default)))
    except (TypeError, ValueError):
        return default


def _is_premium():
    user = session.get('user') or {}
    return bool(user.get('is_premium') or str(user.get('subscription_tier') or user.get('tier') or '').lower()
                in ('premium', 'ultra'))


def install_backpressure(app):
    @app.before_request
    def _admit():
        global _active
        if request.path.startswith(EXEMPT_PREFIXES):
            return None
        limit = _int_env('MAX_INFLIGHT_REQUESTS', 200)
        free_limit = max(1, limit * _int_env('FREE_INFLIGHT_PERCENT', 80) // 100)
        premium = _is_premium()
        with _lock:
            full = _active >= limit or (_active >= free_limit and not premium)
            if not full:
                _active += 1
        if full:
            response = jsonify(success=False, message='Server is busy. Please try again in a few seconds.')
            response.status_code = 503
            response.headers['Retry-After'] = '3'
            response.headers['Cache-Control'] = 'no-store'
            return response
        g.counted_inflight = True
        return None

    @app.teardown_request
    def _release(_exc):
        global _active
        if g.pop('counted_inflight', False):
            with _lock:
                _active -= 1
