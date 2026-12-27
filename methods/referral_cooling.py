"""
Referral-linked cooling period & unlock gate for /resource routes.

Rules:
- Plans (₹19/1mo, ₹49/6mo, ₹99/1yr) bypass cooling completely.
- Successful referrals grant a time-limited unlock (max 1 month):
    1 referral -> 3 days unlock  (fallback max cooling: 1h)
    2 referrals -> 7 days unlock (fallback max cooling: 30m)
    3+ referrals -> 30 days (1 month) unlock
- Without an active plan or referral unlock, a cooling timer starts after
  each file view: 5m -> 30m -> 1h -> 4h (capped by referral count).
"""

import time
from typing import Any, Dict, Optional

from methods.payment_plans import is_user_premium
from methods.redis_client import get_redis_client

COOLING_LADDER_SECONDS = [
    5 * 60,       # 5 min
    30 * 60,      # 30 min
    60 * 60,      # 1 hr
    4 * 60 * 60,  # 4 hr
]

REFERRAL_UNLOCK_SECONDS = {
    1: 3 * 86400,   # 3 days
    2: 7 * 86400,   # 7 days
    3: 30 * 86400,  # 1 month max
}
MAX_REFERRAL_UNLOCK_SECONDS = 30 * 86400
SAME_DOC_GRACE_SECONDS = 30 * 60
FREE_RESOURCE_TRIAL_VIEWS = 0
FREE_RESOURCE_TRIAL_DEDUCT_INTERVAL_SECONDS = 180  # 3 minutes minimum between deductions

_CRAWLER_TOKENS = (
    'googlebot', 'bingbot', 'slurp', 'duckduckbot', 'baiduspider', 'yandexbot',
    'facebot', 'twitterbot', 'linkedinbot', 'applebot', 'semrushbot', 'ahrefsbot',
    'mj12bot', 'dotbot', 'petalbot', 'bytespider', 'gptbot', 'claudebot',
    'crawler', 'spider',
)


def is_crawler_user_agent(user_agent: str) -> bool:
    ua = (user_agent or '').lower()
    return any(tok in ua for tok in _CRAWLER_TOKENS)


def _max_ladder_index(referral_count: int) -> int:
    if referral_count >= 2:
        return 1  # max 30 min
    if referral_count == 1:
        return 2  # max 1 hr
    return 3      # max 4 hr


def _sync_referral_unlock(redis_client, user_key: str, referral_count: int, now: int) -> int:
    """Grant/extend time-limited unlock when verified referral_count increases (max 30 days)."""
    if referral_count <= 0:
        return 0

    tier = min(referral_count, 3)
    duration = min(REFERRAL_UNLOCK_SECONDS[tier], MAX_REFERRAL_UNLOCK_SECONDS)
    seen_key = f"refgate:seen_refs:{user_key}"
    unlock_key = f"refgate:unlock_until:{user_key}"

    prev_seen = int(redis_client.get(seen_key) or 0)
    unlock_until = int(redis_client.get(unlock_key) or 0)

    if referral_count > prev_seen:
        unlock_until = now + duration
        redis_client.set(seen_key, str(referral_count))
        redis_client.set(unlock_key, str(unlock_until), ex=duration)

    return unlock_until if unlock_until > now else 0


def get_gate_plans():
    """Return universal Premium plans matching /premium for the lock screen."""
    from services.plans import universal_premium_plans
    return universal_premium_plans()


def check_resource_access(
    user_key: str,
    profile: Optional[Dict[str, Any]] = None,
    now: Optional[int] = None,
    doc_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Check whether a user can view a resource or is currently in a cooling period."""
    now_ts = int(now if now is not None else time.time())
    prof = profile or {}

    if is_user_premium(prof)[0]:
        return {
            'allowed': True,
            'locked': False,
            'reason': 'premium',
            'remaining_seconds': 0,
            'referral_count': int(prof.get('referral_count') or 0),
        }

    referral_count = max(0, int(prof.get('referral_count') or 0))
    r = get_redis_client()

    unlock_until = _sync_referral_unlock(r, user_key, referral_count, now_ts)
    if unlock_until > now_ts:
        return {
            'allowed': True,
            'locked': False,
            'reason': 'referral_unlock',
            'unlock_until': unlock_until,
            'unlock_remaining_seconds': unlock_until - now_ts,
            'remaining_seconds': 0,
            'referral_count': referral_count,
        }

    if doc_id:
        grace_until = int(r.get(f"refgate:doc_grace:{user_key}:{doc_id}") or 0)
        if grace_until > now_ts:
            return {
                'allowed': True,
                'locked': False,
                'reason': 'same_doc_grace',
                'remaining_seconds': 0,
                'referral_count': referral_count,
            }

    cooldown_until = int(r.get(f"refgate:cooldown_until:{user_key}") or 0)
    step = int(r.get(f"refgate:step:{user_key}") or 0)
    max_idx = _max_ladder_index(referral_count)

    if cooldown_until > now_ts:
        remaining = cooldown_until - now_ts
        next_idx = min(step, max_idx)
        return {
            'allowed': False,
            'locked': True,
            'reason': 'cooling_period',
            'remaining_seconds': remaining,
            'cooldown_until': cooldown_until,
            'step_index': min(max(0, step - 1), max_idx),
            'next_cooling_seconds': COOLING_LADDER_SECONDS[next_idx],
            'max_cooling_seconds': COOLING_LADDER_SECONDS[max_idx],
            'referral_count': referral_count,
            'referrals_needed_for_max': max(0, 3 - referral_count),
            'plans': get_gate_plans(),
        }

    return {
        'allowed': True,
        'locked': False,
        'reason': 'ok',
        'remaining_seconds': 0,
        'referral_count': referral_count,
    }


def record_resource_view_and_start_cooling(
    user_key: str,
    profile: Optional[Dict[str, Any]] = None,
    now: Optional[int] = None,
    doc_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Start the cooling timer immediately after a file view if not unlocked."""
    now_ts = int(now if now is not None else time.time())
    prof = profile or {}

    if is_user_premium(prof)[0]:
        return {'cooling_started': False, 'reason': 'premium'}

    referral_count = max(0, int(prof.get('referral_count') or 0))
    r = get_redis_client()

    if _sync_referral_unlock(r, user_key, referral_count, now_ts) > now_ts:
        return {'cooling_started': False, 'reason': 'referral_unlock'}

    if doc_id:
        grace_key = f"refgate:doc_grace:{user_key}:{doc_id}"
        if int(r.get(grace_key) or 0) > now_ts:
            return {'cooling_started': False, 'reason': 'same_doc_grace'}
        r.set(grace_key, str(now_ts + SAME_DOC_GRACE_SECONDS), ex=SAME_DOC_GRACE_SECONDS)

    trial_key = f"refgate:free_views:{user_key}"
    trial_last_key = f"refgate:free_views_last:{user_key}"
    trial_used = int(r.get(trial_key) or 0)
    trial_last_ts = int(r.get(trial_last_key) or 0)

    if trial_used > 0 and trial_last_ts > 0 and (now_ts - trial_last_ts) < FREE_RESOURCE_TRIAL_DEDUCT_INTERVAL_SECONDS:
        return {
            'cooling_started': False,
            'reason': 'free_trial',
            'trial_views_used': trial_used,
            'trial_views_remaining': max(0, FREE_RESOURCE_TRIAL_VIEWS - trial_used),
            'deducted': False,
        }

    if trial_used < FREE_RESOURCE_TRIAL_VIEWS:
        new_used = r.incr(trial_key)
        if new_used == 1:
            r.expire(trial_key, MAX_REFERRAL_UNLOCK_SECONDS)
        r.set(trial_last_key, str(now_ts), ex=FREE_RESOURCE_TRIAL_DEDUCT_INTERVAL_SECONDS)
        return {
            'cooling_started': False,
            'reason': 'free_trial',
            'trial_views_used': new_used,
            'trial_views_remaining': max(0, FREE_RESOURCE_TRIAL_VIEWS - new_used),
            'deducted': True,
        }

    step_key = f"refgate:step:{user_key}"
    cooldown_key = f"refgate:cooldown_until:{user_key}"

    current_step = int(r.get(step_key) or 0)
    max_idx = _max_ladder_index(referral_count)
    applied_idx = min(current_step, max_idx)
    duration = COOLING_LADDER_SECONDS[applied_idx]

    cooldown_until = now_ts + duration
    next_step = min(current_step + 1, max_idx + 1)

    r.set(cooldown_key, str(cooldown_until), ex=duration + 60)
    r.set(step_key, str(next_step), ex=86400)

    return {
        'cooling_started': True,
        'duration_seconds': duration,
        'cooldown_until': cooldown_until,
        'step_index': applied_idx,
        'max_cooling_seconds': COOLING_LADDER_SECONDS[max_idx],
    }


def evaluate_long_lock_for_request(
    user_info: Optional[Dict[str, Any]],
    document: Optional[Dict[str, Any]],
    doc_id: str,
    client: Any = None,
    user_agent: str = '',
    is_admin: bool = False,
    now: Optional[int] = None,
):
    """Shared long-lock access check for /resource and /api/view-doc/<id>/authorize."""
    info = user_info or {}
    current_user_id = info.get('uid') or info.get('id')
    if not current_user_id:
        return {'allowed': True, 'locked': False, 'reason': 'anonymous'}, {}, ''

    is_uploader = bool(str((document or {}).get('uploader_id') or '') == str(current_user_id))
    if is_admin or is_uploader:
        return {'allowed': True, 'locked': False, 'reason': 'privileged'}, {}, ''

    if is_crawler_user_agent(user_agent):
        return {'allowed': True, 'locked': False, 'reason': 'crawler'}, {}, ''

    user_profile: Dict[str, Any] = {}
    referral_code = ''
    if client:
        try:
            p_res = client.table('profiles').select(
                'referral_count, referral_code, subscription_tier, subscription_expires_at'
            ).eq('id', current_user_id).limit(1).execute()
            if p_res.data:
                user_profile = p_res.data[0]
                referral_code = user_profile.get('referral_code') or ''
        except Exception:
            pass
    if not user_profile.get('is_premium') and info.get('is_premium'):
        user_profile['is_premium'] = True
        user_profile['tier'] = info.get('tier', 'premium')

    gate = check_resource_access(current_user_id, profile=user_profile, now=now, doc_id=doc_id)
    return gate, user_profile, referral_code
