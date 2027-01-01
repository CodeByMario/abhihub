"""
services/plans.py — Single source of truth for Premium plan config.
All prices, limits, copy and offer dates live here.
Never trust the browser for any of these values.
"""
from __future__ import annotations
import os
import logging
from datetime import datetime, timezone, timedelta
from typing import Optional, Tuple, Dict, Any

logger = logging.getLogger("plans")

# ── Offer window ──────────────────────────────────────────────────────────────
OFFER_ENDS = "2027-01-31"          # ISO date, inclusive
DISCOUNT   = 0.8                   # 80 % off → user pays 20 %
LAUNCH_MONTHS = [1, 3]             # only these durations are on sale

# ── Duration map: months → days ───────────────────────────────────────────────
MONTH_DAYS: Dict[int, int] = {1: 30, 3: 90, 6: 180, 12: 365}

# ── Regular prices (incl. GST) ────────────────────────────────────────────────
PREMIUM_REGULAR: Dict[int, int] = {1: 95, 3: 245, 6: 445, 12: 745}
ULTRA_REGULAR:   Dict[int, int] = {1: 399, 3: 999, 6: 1799, 12: 2999}

# ── Limits ────────────────────────────────────────────────────────────────────
DEVICE_LIMIT   = 3
AI_MESSAGES    = {"premium": 50, "ultra": 150}   # per month
SUPPORT_LIMIT  = 5
REQUEST_LIMIT  = 3
FREE_AI_DAILY  = 4                               # "ask other AI" messages/day

# ── Tier enum ─────────────────────────────────────────────────────────────────
VALID_TIERS = ("premium",)          # ultra is coming-soon, never purchasable


def _offer_active() -> bool:
    today = datetime.now(timezone.utc).date()
    end   = datetime.strptime(OFFER_ENDS, "%Y-%m-%d").date()
    return today <= end


def sale_price(tier: str, months: int) -> Optional[int]:
    """
    Return the price the user should pay right now, or None if not available.
    Ultra is always None (coming soon).
    During the launch offer only LAUNCH_MONTHS are available at 20 % of regular.
    After OFFER_ENDS the 6 and 12 month plans open at regular price.
    """
    if tier != "premium":
        return None
    if months not in MONTH_DAYS:
        return None
    if _offer_active():
        if months not in LAUNCH_MONTHS:
            return None                          # not on sale yet
        return round(PREMIUM_REGULAR[months] * (1 - DISCOUNT))
    else:
        return PREMIUM_REGULAR[months]           # full price, all durations


def available_plans(tier: str = "premium") -> list[Dict[str, Any]]:
    """Return the list of purchasable plans for the pricing page."""
    if tier != "premium":
        return []
    offer = _offer_active()
    plans = []
    for months in [1, 3, 6, 12]:
        price = sale_price(tier, months)
        plans.append({
            "months":       months,
            "days":         MONTH_DAYS[months],
            "regular_price": PREMIUM_REGULAR[months],
            "price":        price,
            "available":    price is not None,
            "on_sale":      offer and months in LAUNCH_MONTHS,
            "discount_pct": round(DISCOUNT * 100) if (offer and months in LAUNCH_MONTHS) else 0,
        })
    return plans


def universal_premium_plans() -> list[Dict[str, Any]]:
    """Return only currently available Premium plans matching the /premium route."""
    plans = []
    for p in available_plans("premium"):
        if not p.get("available"):
            continue
        months = p["months"]
        label = f"{months} month" if months == 1 else f"{months} months"
        title = f"{months} Month" if months == 1 else f"{months} Months"
        plans.append({
            "id": f"premium_{months}m",
            "months": months,
            "days": p["days"],
            "label": label,
            "title": title,
            "name": f"{title} Premium",
            "price": p["price"],
            "amount_inr": p["price"],
            "regular_price": p["regular_price"],
            "on_sale": p["on_sale"],
            "discount_pct": p["discount_pct"],
            "duration_seconds": 86400 * p["days"],
            "description": f"{p['days']} days of Study Kit, ad-free reading, and zero queue wait.",
        })
    return plans


def plans_json() -> Dict[str, Any]:
    """Full config blob exposed to the Jinja template as JSON."""
    return {
        "offer_ends":    OFFER_ENDS,
        "discount":      DISCOUNT,
        "launch_months": LAUNCH_MONTHS,
        "offer_active":  _offer_active(),
        "premium":       available_plans("premium"),
        "ultra_regular": ULTRA_REGULAR,
        "limits": {
            "device_limit":  DEVICE_LIMIT,
            "ai_messages":   AI_MESSAGES,
            "support_limit": SUPPORT_LIMIT,
            "request_limit": REQUEST_LIMIT,
            "free_ai_daily": FREE_AI_DAILY,
        },
    }


# ── Subscription helpers ──────────────────────────────────────────────────────

# Cache whether abhihub.subscriptions exists in PostgREST schema cache
_SUBSCRIPTIONS_TABLE_EXISTS: Optional[bool] = None


def get_user_plan(user_id: str) -> Dict[str, Any]:
    """
    Read the user's active subscription from abhihub.subscriptions, falling back
    to public.profiles (used by referral offers & legacy grants).
    Returns a dict with keys: tier, status, starts_at, ends_at, days_left, is_active.
    """
    global _SUBSCRIPTIONS_TABLE_EXISTS
    free = {"tier": "free", "status": "free", "starts_at": None, "ends_at": None, "days_left": None, "is_active": False}
    if not user_id:
        return free
    cache_key = f"user:plan:{user_id}"
    try:
        from cache_manager import get_cache
        l1 = getattr(get_cache(), "l1", None)
        if l1:
            hit, _ = l1.get(cache_key)
            if hit is not None:
                return hit
    except Exception:
        l1 = None

    def _cache_return(plan: Dict[str, Any]) -> Dict[str, Any]:
        if l1:
            try:
                l1.set(cache_key, plan, ttl=120)
            except Exception:
                pass
        return plan

    try:
        from methods.supabase_helper import init_supabase_admin, init_supabase
        client = init_supabase_admin() or init_supabase()
        if not client:
            return free

        if _SUBSCRIPTIONS_TABLE_EXISTS is not False:
            try:
                res = client.schema("abhihub").table("subscriptions") \
                    .select("tier, status, starts_at, ends_at") \
                    .eq("user_id", user_id) \
                    .eq("status", "active") \
                    .order("ends_at", desc=True) \
                    .limit(1).execute()
                _SUBSCRIPTIONS_TABLE_EXISTS = True
                rows = res.data or []
                if rows:
                    row = rows[0]
                    ends_at_str = row.get("ends_at")
                    days_left = None
                    active = True
                    if ends_at_str:
                        ends_dt = datetime.fromisoformat(str(ends_at_str).replace("Z", "+00:00"))
                        now_dt = datetime.now(timezone.utc)
                        if ends_dt <= now_dt:
                            active = False
                        else:
                            days_left = max(0, (ends_dt.date() - now_dt.date()).days)
                    if active:
                        return _cache_return({
                            "tier":      row.get("tier", "premium"),
                            "status":    row.get("status", "active"),
                            "starts_at": row.get("starts_at"),
                            "ends_at":   ends_at_str,
                            "days_left": days_left,
                            "is_active": True,
                        })
            except Exception as exc:
                if "PGRST205" in str(exc):
                    _SUBSCRIPTIONS_TABLE_EXISTS = False
                else:
                    logger.warning("[plans] subscriptions lookup failed (%s)", type(exc).__name__)

        # Fallback: verify profiles entitlement (referral offers, admin grants, legacy RPC)
        from methods.payment_plans import is_user_premium
        prof_res = client.table("profiles") \
            .select("subscription_tier, subscription_expires_at") \
            .eq("id", str(user_id)).limit(1).execute()
        profile = (prof_res.data or [None])[0]
        is_prem, until_str = is_user_premium(profile)
        if is_prem:
            days_left = None
            if until_str:
                try:
                    ends_dt = datetime.fromisoformat(str(until_str).replace("Z", "+00:00"))
                    days_left = max(0, (ends_dt.date() - datetime.now(timezone.utc).date()).days)
                except Exception:
                    pass
            return _cache_return({
                "tier":      (profile or {}).get("subscription_tier") or "premium",
                "status":    "active",
                "starts_at": None,
                "ends_at":   until_str,
                "days_left": days_left,
                "is_active": True,
            })
        return _cache_return(free)
    except Exception as exc:
        logger.warning("[plans] get_user_plan failed (%s)", type(exc).__name__)
        return free


def activate_subscription(
    user_id: str,
    tier: str,
    months: int,
    gateway_payment_id: str,
    gateway_order_id: str,
) -> Tuple[bool, str]:
    """
    Idempotently activate or extend a subscription.
    Uses abhihub.subscriptions when available, falling back to public.profiles
    when the subscriptions table is not provisioned.
    """
    global _SUBSCRIPTIONS_TABLE_EXISTS
    if tier not in VALID_TIERS:
        return False, "invalid_tier"
    days = MONTH_DAYS.get(months)
    if not days:
        return False, "invalid_months"

    try:
        from methods.supabase_helper import init_supabase_admin, init_supabase
        client = init_supabase_admin() or init_supabase()
        if not client:
            return False, "db_unavailable"

        # 1. Idempotency check on abhihub.subscriptions if table exists
        if _SUBSCRIPTIONS_TABLE_EXISTS is not False:
            try:
                prior = client.schema("abhihub").table("subscriptions") \
                    .select("user_id, tier, gateway_order_id") \
                    .eq("gateway_payment_id", gateway_payment_id) \
                    .limit(1).execute()
                _SUBSCRIPTIONS_TABLE_EXISTS = True
                if prior.data:
                    row = prior.data[0]
                    if (str(row.get("user_id")) == str(user_id)
                            and row.get("tier") == tier
                            and row.get("gateway_order_id") == gateway_order_id):
                        return True, "already_fulfilled"
                    return False, "payment_conflict"
            except Exception as exc:
                if "PGRST205" in str(exc):
                    _SUBSCRIPTIONS_TABLE_EXISTS = False
                else:
                    raise

        # 1b. Fallback idempotency check via credit_transactions.payment_id when subscriptions table absent
        if _SUBSCRIPTIONS_TABLE_EXISTS is False and gateway_payment_id:
            try:
                tx_prior = client.table("credit_transactions") \
                    .select("user_id, order_id, status") \
                    .eq("payment_id", gateway_payment_id) \
                    .eq("status", "completed") \
                    .limit(1).execute()
                if tx_prior.data:
                    row = tx_prior.data[0]
                    if str(row.get("user_id")) == str(user_id) and str(row.get("order_id")) == str(gateway_order_id):
                        return True, "already_fulfilled"
                    return False, "payment_conflict"
            except Exception:
                pass

        now = datetime.now(timezone.utc)

        # Check for existing active subscription to extend from
        existing = get_user_plan(user_id)
        if existing["is_active"] and existing["ends_at"]:
            base = datetime.fromisoformat(existing["ends_at"].replace("Z", "+00:00"))
            if base < now:
                base = now
        else:
            base = now

        starts_at = now.isoformat()
        ends_at   = (base + timedelta(days=days)).isoformat()

        # 2. Upsert into abhihub.subscriptions if table exists
        if _SUBSCRIPTIONS_TABLE_EXISTS is not False:
            try:
                client.schema("abhihub").table("subscriptions").upsert({
                    "user_id":            user_id,
                    "tier":               tier,
                    "status":             "active",
                    "starts_at":          starts_at,
                    "ends_at":            ends_at,
                    "gateway_payment_id": gateway_payment_id,
                    "gateway_order_id":   gateway_order_id,
                    "months":             months,
                }, on_conflict="gateway_payment_id").execute()
            except Exception as exc:
                if "PGRST205" in str(exc):
                    _SUBSCRIPTIONS_TABLE_EXISTS = False
                else:
                    raise

        # 3. Update profiles (primary store when subscriptions table absent, mirror otherwise)
        client.table("profiles").update({
            "subscription_tier":       tier,
            "subscription_expires_at": ends_at,
        }).eq("id", str(user_id)).execute()

        # Invalidate cache (Redis + L1 home premium cache)
        try:
            from methods.redis_client import cache_delete
            cache_delete(f"user:profile:{user_id}")
            cache_delete(f"user:{user_id}")
        except Exception:
            pass
        try:
            from cache_manager import invalidate_home_cache, get_cache
            invalidate_home_cache(str(user_id), section="premium")
            l1 = getattr(get_cache(), "l1", None)
            if l1:
                l1.delete(f"user:plan:{user_id}")
        except Exception:
            pass

        logger.info("[plans] activated %s for user=%s payment=%s ends=%s",
                    tier, user_id, gateway_payment_id, ends_at)
        return True, "activated"

    except Exception as exc:
        logger.error("[plans] activate_subscription failed (%s)", type(exc).__name__)
        return False, "db_error"
