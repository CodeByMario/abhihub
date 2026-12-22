"""
methods/payment_plans.py — Premium Plans, Webhook Verification & Signed URLs
=============================================================================
Manages Razorpay premium subscription tiers, HMAC signature validation,
database-backed payment idempotency, entitlement lifecycle, and 15m signed URLs.
"""
import os
import time
import hmac
import hashlib
import logging
from datetime import datetime, timezone
from typing import Optional, Dict, Any, Tuple
from methods.redis_client import cache_delete, get_redis_client

DEFAULT_FEATURE_TRIAL_TRIES = 3
TRIAL_DEDUCT_INTERVAL_SECONDS = 180  # 3 minutes minimum between deductions


def consume_feature_trial(
    feature: str,
    user_key: str,
    max_tries: int = DEFAULT_FEATURE_TRIAL_TRIES,
    cooldown_seconds: int = TRIAL_DEDUCT_INTERVAL_SECONDS,
    now: Optional[int] = None,
) -> Tuple[bool, int]:
    """
    Allow non-premium users at least `max_tries` (default 3) free tries per feature.
    Only deducts a try if at least `cooldown_seconds` (3 min) elapsed since the last deduction.
    Returns (allowed, remaining_tries).
    """
    if not user_key:
        return False, 0
    try:
        r = get_redis_client()
        now_ts = int(now if now is not None else time.time())
        key = f"trial:{feature}:{user_key}"
        last_key = f"trial_last:{feature}:{user_key}"
        used = int(r.get(key) or 0)
        last_ts = int(r.get(last_key) or 0)

        if used > 0 and last_ts > 0 and (now_ts - last_ts) < cooldown_seconds:
            return True, max(0, max_tries - used)

        if used >= max_tries:
            return False, 0
        new_used = r.incr(key)
        if new_used == 1:
            r.expire(key, 86400 * 30)
        if new_used > max_tries:
            return False, 0
        r.setex(last_key, cooldown_seconds, str(now_ts))
        return True, max(0, max_tries - new_used)
    except Exception:
        return False, 0

logger = logging.getLogger("payment.plans")

# Feature flag defaults to enabled for the Oracle Cloud deployment.
def is_payments_feature_enabled() -> bool:
    return os.getenv("FEATURE_PAYMENTS", "true").lower() in ("1", "true", "yes", "on")

# Official Premium Plans
PREMIUM_PLANS: Dict[str, Dict[str, Any]] = {
    'monthly_pass': {
        'id': 'monthly_pass',
        'name': '1 Month Uninterrupted',
        'amount_inr': 19,
        'duration_seconds': 86400 * 30,  # 1 month
        'description': '1-month uninterrupted access (zero cooling wait)'
    },
    'semester_pro': {
        'id': 'semester_pro',
        'name': '1 Semester (6 Months)',
        'amount_inr': 49,
        'duration_seconds': 86400 * 180,  # 6 months
        'description': 'Full semester (6 months) uninterrupted access'
    },
    'yearly_pro': {
        'id': 'yearly_pro',
        'name': '1 Year Uninterrupted',
        'amount_inr': 99,
        'duration_seconds': 86400 * 365,  # 1 year
        'description': 'Full year uninterrupted access'
    },
    'day_pass': {
        'id': 'day_pass',
        'name': 'Day Pass',
        'amount_inr': 29,
        'reg_amount_inr': 49,
        'duration_seconds': 86400,  # 24h
        'description': '24-hour instant unmetered access'
    },
    'exam_sprint': {
        'id': 'exam_sprint',
        'name': 'Exam Sprint',
        'amount_inr': 79,
        'reg_amount_inr': 199,
        'duration_seconds': 86400 * 7,  # 7 days
        'description': '7-day exam crunch access'
    },
}

FAIR_USE_POLICY = {
    'daily_ai_requests': 30,
    'monthly_ai_requests': 400,
    'daily_ocr_requests': 40,
    'signed_url_ttl_seconds': 900  # 15 minutes
}


def verify_razorpay_signature(payload_bytes: bytes, signature: str, secret: Optional[str] = None) -> bool:
    """Verify Razorpay webhook HMAC-SHA256 signature."""
    sec = secret or os.getenv("RAZORPAY_WEBHOOK_SECRET") or os.getenv("RAZORPAY_KEY_SECRET", "")
    if not sec or not signature:
        return False
    try:
        computed = hmac.new(sec.encode('utf-8'), payload_bytes, hashlib.sha256).hexdigest()
        return hmac.compare_digest(computed.lower(), signature.lower())
    except Exception as e:
        logger.warning("[PAYMENTS] Signature verification error: %s", e)
        return False


def is_user_premium(profile_or_user: Any) -> Tuple[bool, Optional[str]]:
    """
    Check if user has an active premium entitlement.
    Returns (is_active, premium_until_iso).
    """
    if not profile_or_user:
        return False, None

    data = profile_or_user if isinstance(profile_or_user, dict) else getattr(profile_or_user, '__dict__', {})
    tier = data.get('subscription_tier') or data.get('tier') or ('premium' if data.get('is_premium') else 'free')
    until_str = data.get('subscription_expires_at') or data.get('premium_until')

    if tier != 'premium' and not data.get('is_premium'):
        return False, until_str

    if not until_str:
        # Lifetime or admin grant
        return True, None

    try:
        # Parse ISO timestamp
        until_dt = datetime.fromisoformat(until_str.replace("Z", "+00:00"))
        now_dt = datetime.now(timezone.utc)
        if until_dt > now_dt:
            return True, until_str
        else:
            return False, until_str  # Expired
    except Exception:
        return bool(data.get('is_premium')), until_str


def fulfill_premium_subscription(
    payment_id: str,
    user_id: str,
    plan_id: str,
    supabase_client: Any = None,
    order_id: Optional[str] = None,
) -> Tuple[bool, str]:
    """
    Fulfill a Premium payment through the database's atomic idempotency RPC.
    """
    if not payment_id or not user_id:
        return False, "payment_id and user_id required"
    if plan_id not in PREMIUM_PLANS:
        return False, "invalid_plan"

    try:
        from methods.supabase_helper import init_supabase_admin, init_supabase
        client = supabase_client or init_supabase_admin() or init_supabase()
        if not client:
            return False, "premium entitlement storage unavailable"

        result = client.rpc(
            "fulfill_premium_subscription",
            {
                "p_payment_id": payment_id,
                "p_order_id": order_id or payment_id,
                "p_user_id": user_id,
                "p_plan_id": plan_id,
            },
        ).execute()
        rows = result.data or []
        row = rows[0] if isinstance(rows, list) and rows else rows
        status = row.get("result_status") if isinstance(row, dict) else None
        if status not in ("fulfilled", "already_fulfilled", "already_premium"):
            return False, status or "invalid fulfillment response"

        if status != "already_premium":
            try:
                cache_delete(f"user:profile:{user_id}")
                cache_delete(f"user:{user_id}")
            except Exception as cache_err:
                logger.warning(
                    "[PAYMENTS] Entitlement cache invalidation failed (error_type=%s)",
                    type(cache_err).__name__,
                )

        logger.info(
            "[PAYMENTS] Payment %s entitlement status=%s user=%s plan=%s",
            payment_id,
            status,
            user_id,
            plan_id,
        )
        return True, status
    except Exception as db_err:
        logger.error(
            "[PAYMENTS] Premium fulfillment failed (error_type=%s)",
            type(db_err).__name__,
        )
        return False, "premium entitlement fulfillment unavailable"


def generate_signed_document_url(doc_id_or_path: str, file_url: str = "", expires_in: int = 900) -> str:
    """
    Generate short-lived (15 min) signed URL for premium users.
    Prevents link scraping and unauthorized external sharing.
    """
    # 1. Attempt Supabase Storage signed URL if path is relative or storage URL
    try:
        from methods.supabase_helper import init_supabase_admin, init_supabase
        client = init_supabase_admin() or init_supabase()
        if client and hasattr(client, 'storage'):
            clean_path = doc_id_or_path
            if '/storage/v1/object/public/documents/' in file_url:
                clean_path = file_url.split('/storage/v1/object/public/documents/')[-1].split('?')[0]
            elif file_url.startswith('documents/'):
                clean_path = file_url.replace('documents/', '', 1)

            res = client.storage.from_('documents').create_signed_url(clean_path, expires_in)
            if res and isinstance(res, dict) and 'signedURL' in res:
                return res['signedURL']
    except Exception as e:
        logger.debug("[SIGNED_URL] Supabase storage sign skipped: %s", e)

    # 2. Cryptographic HMAC fallback signature query parameter
    secret = os.getenv("SIGNING_SECRET") or os.getenv("SUPABASE_KEY")
    if not secret:
        raise RuntimeError("SIGNING_SECRET or SUPABASE_KEY environment variable is required")
    exp_ts = int(datetime.now(timezone.utc).timestamp()) + expires_in
    data_to_sign = f"{doc_id_or_path}:{exp_ts}".encode('utf-8')
    sig = hmac.new(secret.encode('utf-8'), data_to_sign, hashlib.sha256).hexdigest()[:16]

    base_url = file_url or f"/api/view-doc/{doc_id_or_path}"
    sep = '&' if '?' in base_url else '?'
    return f"{base_url}{sep}expires={exp_ts}&sig={sig}"
