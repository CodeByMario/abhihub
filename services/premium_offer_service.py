"""Persistence and entitlement operations for the free Premium offer."""

import re
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from methods.supabase_helper import init_supabase_admin


CAMPAIGN_ID = "free-six-month-premium"
MAX_CLAIMS = 20
OFFER_DAYS = 6
ELIGIBILITY_CUTOFF_LABEL = "December 12, 2026 (IST)"
KOLKATA_TZ = ZoneInfo("Asia/Kolkata")


def _client(client=None):
    database = client or init_supabase_admin()
    if not database:
        raise RuntimeError("Premium offer storage is unavailable")
    return database


def parse_datetime_local(value):
    """Parse a datetime-local field as India Standard Time and return UTC ISO text."""
    if not value:
        return None
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=KOLKATA_TZ)
    return parsed.astimezone(timezone.utc).isoformat()


def format_datetime_local(value):
    if not value:
        return ""
    parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(KOLKATA_TZ).strftime("%Y-%m-%dT%H:%M")


def offer_is_available(offer, now=None):
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    now = now.astimezone(timezone.utc)

    if not offer.get("is_active"):
        return False
    starts_at = datetime.fromisoformat(str(offer["starts_at"]).replace("Z", "+00:00"))
    if starts_at.tzinfo is None:
        starts_at = starts_at.replace(tzinfo=timezone.utc)
    if starts_at.astimezone(timezone.utc) > now:
        return False

    ends_at_value = offer.get("ends_at")
    if ends_at_value:
        ends_at = datetime.fromisoformat(str(ends_at_value).replace("Z", "+00:00"))
        if ends_at.tzinfo is None:
            ends_at = ends_at.replace(tzinfo=timezone.utc)
        if now > ends_at.astimezone(timezone.utc):
            return False
    return True


def get_offer(client=None, slug=None):
    database = _client(client)
    query = database.table("premium_offer_campaigns").select("*")
    if slug:
        query = query.eq("slug", slug)
    else:
        query = query.eq("id", CAMPAIGN_ID)
    result = query.limit(1).execute()
    if not result.data:
        return None
    offer = dict(result.data[0])
    if offer.get("max_claims") != MAX_CLAIMS:
        raise RuntimeError(
            "PGRST204: premium_offer_campaigns.max_claims is unavailable; "
            "apply migration 049_six_month_premium_offer_cap.sql"
        )
    return offer


def get_user_claim(user_id, client=None):
    if not user_id:
        return None
    database = _client(client)
    result = database.table("premium_offer_claims") \
        .select("id, claimed_at, premium_expires_at") \
        .eq("campaign_id", CAMPAIGN_ID) \
        .eq("user_id", user_id) \
        .limit(1) \
        .execute()
    return dict(result.data[0]) if result.data else None


def get_claim_count(client=None):
    database = _client(client)
    result = database.table("premium_offer_claims") \
        .select("id", count="exact") \
        .eq("campaign_id", CAMPAIGN_ID) \
        .execute()
    return int(result.count if result.count is not None else len(result.data or []))


def get_referral_progress(user_id, client=None):
    if not user_id:
        return {"qualified_referrals": 0, "total_referrals": 0}
    database = _client(client)
    result = database.rpc(
        "get_six_month_premium_offer_referral_progress",
        {"p_user_id": user_id},
    ).execute()
    rows = result.data or []
    row = rows[0] if isinstance(rows, list) and rows else rows
    if not isinstance(row, dict):
        raise RuntimeError("Referral progress returned an invalid response")
    return {
        "qualified_referrals": max(0, int(row.get("qualified_referrals") or 0)),
        "total_referrals": max(0, int(row.get("total_referrals") or 0)),
    }


def save_offer(offer, actor_id, client=None):
    database = _client(client)
    payload = {
        "slug": offer["slug"],
        "title": offer["title"],
        "description": offer["description"],
        "is_active": offer["is_active"],
        "starts_at": offer["starts_at"],
        "ends_at": offer["ends_at"],
        "updated_by": actor_id,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    result = database.table("premium_offer_campaigns") \
        .update(payload) \
        .eq("id", CAMPAIGN_ID) \
        .select("*") \
        .execute()
    if not result.data:
        raise RuntimeError("Premium offer settings were not saved")
    return dict(result.data[0])


def validate_offer_form(form):
    slug = (form.get("slug") or "").strip().lower()
    title = (form.get("title") or "").strip()
    description = (form.get("description") or "").strip()
    starts_at_raw = (form.get("starts_at") or "").strip()
    ends_at_raw = (form.get("ends_at") or "").strip()

    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug) or len(slug) > 60:
        raise ValueError("Use a URL slug with lowercase letters, numbers, and single hyphens.")
    if not title or len(title) > 100:
        raise ValueError("The offer title must be between 1 and 100 characters.")
    if not description or len(description) > 2000:
        raise ValueError("The offer description must be between 1 and 2,000 characters.")
    if not starts_at_raw:
        raise ValueError("Choose when the offer starts.")

    try:
        starts_at = parse_datetime_local(starts_at_raw)
        ends_at = parse_datetime_local(ends_at_raw) if ends_at_raw else None
    except ValueError as exc:
        raise ValueError("Enter valid offer start and end dates.") from exc

    if ends_at and datetime.fromisoformat(ends_at) <= datetime.fromisoformat(starts_at):
        raise ValueError("The offer end date must be after its start date.")

    return {
        "slug": slug,
        "title": title,
        "description": description,
        "is_active": form.get("is_active") == "on",
        "starts_at": starts_at,
        "ends_at": ends_at,
    }


def _grant_six_days_claim(user_id, database):
    offer = get_offer(database)
    if not offer or not offer_is_available(offer):
        return {"status": "offer_unavailable", "premium_expires_at": None}

    prof_res = database.table("profiles") \
        .select("id, subscription_tier, subscription_expires_at, created_at") \
        .eq("id", user_id) \
        .limit(1) \
        .execute()
    if not prof_res.data:
        return {"status": "account_not_found", "premium_expires_at": None}

    prof = prof_res.data[0]
    tier = (prof.get("subscription_tier") or "").lower()
    curr_exp_raw = prof.get("subscription_expires_at")
    if tier == "premium" and not curr_exp_raw:
        return {"status": "already_lifetime_premium", "premium_expires_at": None}

    if get_user_claim(user_id, database):
        return {"status": "already_claimed", "premium_expires_at": None}

    progress = get_referral_progress(user_id, database)
    if progress["qualified_referrals"] < 1:
        return {"status": "referrals_required", "premium_expires_at": None}

    if get_claim_count(database) >= int(offer.get("max_claims") or MAX_CLAIMS):
        return {"status": "sold_out", "premium_expires_at": None}

    now = datetime.now(timezone.utc)
    expiry_base = now
    if tier == "premium" and curr_exp_raw:
        curr_exp = datetime.fromisoformat(str(curr_exp_raw).replace("Z", "+00:00"))
        if curr_exp.tzinfo is None:
            curr_exp = curr_exp.replace(tzinfo=timezone.utc)
        if curr_exp > now:
            expiry_base = curr_exp

    new_expires_at = (expiry_base + timedelta(days=OFFER_DAYS)).isoformat()

    try:
        database.table("premium_offer_claims").insert({
            "campaign_id": CAMPAIGN_ID,
            "user_id": user_id,
            "account_created_at": prof.get("created_at") or now.isoformat(),
            "premium_expires_at": new_expires_at,
        }).execute()
    except Exception as exc:
        err_text = str(exc).lower()
        if "23505" in err_text or "duplicate" in err_text or "unique" in err_text:
            return {"status": "already_claimed", "premium_expires_at": None}
        raise

    database.table("profiles").update({
        "subscription_tier": "premium",
        "subscription_expires_at": new_expires_at,
    }).eq("id", user_id).execute()

    return {"status": "success", "premium_expires_at": new_expires_at}


def claim_offer(user_id, client=None):
    if not user_id:
        raise ValueError("A signed-in user is required.")
    database = _client(client)
    result = _grant_six_days_claim(user_id, database)
    if result["status"] == "success":
        from methods.redis_client import cache_delete
        cache_delete(f"user:profile:{user_id}")
        cache_delete(f"user:{user_id}")
        try:
            from cache_manager import get_cache
            l1 = getattr(get_cache(), "l1", None)
            if l1:
                l1.delete(f"user:plan:{user_id}")
        except Exception:
            pass
    return result
