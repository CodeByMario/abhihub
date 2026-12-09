"""License lifecycle and server-owned settings for the LNT browser extension."""

import calendar
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

EXTENSION_PLANS = {
    'lnt_6mo': {'plan': '6mo', 'amount_inr': 499, 'months': 6},
    'lnt_1yr': {'plan': '1yr', 'amount_inr': 999, 'months': 12},
    'lnt_lifetime': {'plan': 'lifetime', 'amount_inr': 2000, 'months': None},
}

EXTENSION_CONFIG = {
    'settings': {
        'master': True,
        'autoPlay': True,
        'autoSwitch': True,
        'playIncomplete': True,
        'startPending': True,
        'background': True,
    },
    'runtime': {
        'courseKeyword': '',
        'tickInterval': 2500,
        'navigationDelay': 2500,
        'moduleLoadTimeout': 15000,
        'clickCooldown': 8000,
        'idleJumpAfter': 30000,
        'noSelectionTicks': 4,
        'maxCourseOpenAttempts': 20,
        'playerHelloInterval': 5000,
        'playerPauseRetryDelay': 1000,
        'playerBindInterval': 1000,
        'playerHeartbeatInterval': 2000,
        'rowPollInterval': 500,
        'rowClickDelay': 4000,
        'panelRebuildInterval': 3000,
        'endMargin': 1.0,
        'debug': False,
    },
    'policy': {
        'offlineGraceHours': 48,
        'revalidateIntervalHours': 24,
    },
}


class LicenseStoreUnavailable(RuntimeError):
    """Raised when the privileged Supabase client is not available."""


def _client():
    from methods.supabase_helper import init_supabase_admin

    client = init_supabase_admin()
    if not client:
        raise LicenseStoreUnavailable('License database is unavailable')
    return client


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _as_datetime(value: Any) -> Optional[datetime]:
    if not value:
        return None
    if isinstance(value, datetime):
        parsed = value
    else:
        parsed = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _add_calendar_months(value: datetime, months: int) -> datetime:
    month_index = value.month - 1 + months
    year = value.year + month_index // 12
    month = month_index % 12 + 1
    day = min(value.day, calendar.monthrange(year, month)[1])
    return value.replace(year=year, month=month, day=day)


def _rows_for_user(user_id: str) -> List[Dict[str, Any]]:
    response = (
        _client()
        .table('extension_licenses')
        .select('id,user_id,plan,created_at,expires_at,device_id,status,payment_id')
        .eq('user_id', user_id)
        .order('created_at', desc=True)
        .execute()
    )
    return response.data or []


def _is_current(row: Dict[str, Any], now: Optional[datetime] = None) -> bool:
    now = now or _now()
    expiry = _as_datetime(row.get('expires_at'))
    return row.get('status') == 'active' and (expiry is None or expiry > now)


def _active_rows(rows: List[Dict[str, Any]], now: Optional[datetime] = None) -> List[Dict[str, Any]]:
    return [row for row in rows if _is_current(row, now)]


def get_active_entitlement(user_id: str) -> Optional[Dict[str, Any]]:
    """Return a current entitlement for a purchase/download page, if any."""
    if not user_id:
        return None
    current = _active_rows(_rows_for_user(user_id))
    if not current:
        return None
    return max(
        current,
        key=lambda row: _as_datetime(row.get('expires_at')) or datetime.max.replace(tzinfo=timezone.utc),
    )


def has_active_lifetime(user_id: str) -> bool:
    return any(row.get('plan') == 'lifetime' for row in _active_rows(_rows_for_user(user_id)))


def create_extension_license(
    payment_id: str,
    user_id: str,
    extension_plan: str,
    paid_amount: float,
) -> Dict[str, Any]:
    """Create one license per captured payment; duplicate webhooks are idempotent."""
    if not payment_id or not user_id:
        raise ValueError('payment_id and user_id are required')
    plan_details = EXTENSION_PLANS.get(extension_plan)
    if not plan_details:
        raise ValueError('Unknown extension plan')
    if round(float(paid_amount), 2) != float(plan_details['amount_inr']):
        raise ValueError('Captured amount does not match the selected extension plan')

    client = _client()
    existing = (
        client.table('extension_licenses')
        .select('*')
        .eq('payment_id', payment_id)
        .limit(1)
        .execute()
    )
    if existing.data:
        row = existing.data[0]
        if str(row.get('user_id')) != str(user_id):
            raise ValueError('Payment is already associated with another user')
        return row

    now = _now()
    active_rows = _active_rows(_rows_for_user(user_id), now)

    bound_devices = {row['device_id'] for row in active_rows if row.get('device_id')}
    if len(bound_devices) > 1:
        raise ValueError('Active licenses are bound to different devices')
    inherited_device = next(iter(bound_devices), None)

    expiry = None
    if plan_details['months'] is not None:
        base = now
        for row in active_rows:
            row_expiry = _as_datetime(row.get('expires_at'))
            if row_expiry and row_expiry > base:
                base = row_expiry
        expiry = _add_calendar_months(base, plan_details['months']).isoformat()

    payload = {
        'user_id': user_id,
        'plan': plan_details['plan'],
        'expires_at': expiry,
        'device_id': inherited_device,
        'status': 'active',
        'payment_id': payment_id,
    }
    try:
        result = client.table('extension_licenses').insert(payload).execute()
    except Exception as exc:
        # A concurrent duplicate webhook can race the initial payment_id lookup.
        if '23505' in str(exc) or 'duplicate key' in str(exc).lower():
            raced = (
                client.table('extension_licenses')
                .select('*')
                .eq('payment_id', payment_id)
                .limit(1)
                .execute()
            )
            if raced.data and str(raced.data[0].get('user_id')) == str(user_id):
                return raced.data[0]
        logger.exception('Could not create extension license')
        raise
    if not result.data:
        raise RuntimeError('License insert returned no record')
    return result.data[0]


def validate_extension_license(
    user_id: str,
    device_id: str,
    bind_device: bool = True,
) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
    """Validate all current licenses for one account and enforce a single device."""
    if not user_id or not device_id or len(device_id) > 128:
        return False, 'invalid_request', None

    rows = _rows_for_user(user_id)
    active = [row for row in rows if row.get('status') == 'active']
    if not active:
        if any(row.get('status') == 'revoked' for row in rows):
            return False, 'revoked', None
        return False, 'not_found', None

    current = _active_rows(active)
    if not current:
        return False, 'expired', None

    bound_devices = {row['device_id'] for row in current if row.get('device_id')}
    if bound_devices and bound_devices != {device_id}:
        return False, 'device_mismatch', None
    if not bind_device and any(not row.get('device_id') for row in current):
        return False, 'device_not_bound', None

    if bind_device:
        client = _client()
        for row in current:
            if row.get('device_id'):
                continue
            (
                client.table('extension_licenses')
                .update({'device_id': device_id})
                .eq('id', row['id'])
                .eq('status', 'active')
                .is_('device_id', 'null')
                .execute()
            )
        current = _active_rows(_rows_for_user(user_id))
        bound_devices = {row['device_id'] for row in current if row.get('device_id')}
        if bound_devices != {device_id}:
            return False, 'device_mismatch', None

    entitlement = max(
        current,
        key=lambda row: _as_datetime(row.get('expires_at')) or datetime.max.replace(tzinfo=timezone.utc),
    )
    return True, 'active', entitlement


def get_extension_config() -> Dict[str, Any]:
    """Return JSON-only settings. Extension executable code is never served remotely."""
    return {
        'settings': dict(EXTENSION_CONFIG['settings']),
        'runtime': dict(EXTENSION_CONFIG['runtime']),
        'policy': dict(EXTENSION_CONFIG['policy']),
    }


def reset_extension_device(user_id: str) -> int:
    """Clear active bindings after a support-approved device reset."""
    if not user_id:
        raise ValueError('user_id is required')
    result = (
        _client()
        .table('extension_licenses')
        .update({'device_id': None})
        .eq('user_id', user_id)
        .eq('status', 'active')
        .select('id')
        .execute()
    )
    return len(result.data or [])
