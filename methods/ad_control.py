"""Persistent admin controls for page- and user-level ad overrides."""
import logging
from typing import Optional

from methods.supabase_helper import init_supabase, init_supabase_admin

log = logging.getLogger(__name__)


def _client():
    return init_supabase_admin() or init_supabase()


def get_ad_override(
    user_id: Optional[str] = None,
    email: Optional[str] = None,
    page_path: Optional[str] = None,
):
    """Return the highest-priority active override, or None if unset."""
    try:
        from cache_manager import get_cache
        cache = get_cache()
        c_key = f"ad_override:{user_id or '*'}:{email or '*'}:{page_path or '*'}"
        cached_val, _ = cache.l1.get(c_key)
        if cached_val is not None:
            return None if cached_val == '__NONE__' else cached_val
    except Exception:
        cache = None
        c_key = None

    client = _client()
    if not client:
        return None

    keys = []
    if user_id:
        keys.append(("user", str(user_id).strip()))
    if email:
        keys.append(("user", str(email).strip().lower()))
    if page_path:
        keys.append(("page", str(page_path).strip()))
    keys.append(("global", "*"))

    try:
        scope_keys = [k[1] for k in keys]
        result = client.table("ad_overrides").select(
            "scope_type, scope_key, enabled, note, updated_at"
        ).in_("scope_key", scope_keys).execute()
        if result.data:
            lookup = {(r.get("scope_type"), r.get("scope_key")): r for r in result.data}
            for scope_type, scope_key in keys:
                if (scope_type, scope_key) in lookup:
                    val = lookup[(scope_type, scope_key)]
                    if cache and c_key:
                        cache.l1.set(c_key, val, ttl=300)
                    return val
    except Exception as exc:
        log.warning("[Ads] override lookup unavailable: %s", exc)

    if cache and c_key:
        cache.l1.set(c_key, '__NONE__', ttl=120)
    return None


def apply_ad_override(decision: dict, override):
    if not override:
        return decision
    enabled = bool(override.get("enabled"))
    return {
        **decision,
        "show_ads": enabled,
        "density": decision.get("density") if enabled else "off",
        "override": {
            "scope_type": override.get("scope_type"),
            "scope_key": override.get("scope_key"),
            "enabled": enabled,
            "note": override.get("note"),
        },
    }


def record_ad_view(
    user_id: Optional[str] = None,
    email: Optional[str] = None,
    ad_slot: str = "unknown",
    placement: str = "inline",
    page_path: str = "/",
    ip_address: str = "",
    user_agent: str = "",
    action: str = "view",
) -> bool:
    """Persist an ad impression/interaction to security_audit_logs."""
    client = _client()
    if not client:
        return False
    try:
        from datetime import datetime, timezone
        uid = str(user_id) if (user_id and len(str(user_id)) == 36) else None
        payload = {
            "category": "ad_tracking",
            "ad_slot": str(ad_slot or "unknown")[:40],
            "placement": str(placement or "inline")[:40],
            "page_path": str(page_path or "/")[:200],
            "email": str(email or "")[:120],
            "action": str(action or "view")[:32],
        }
        client.table("security_audit_logs").insert({
            "user_id": uid,
            "event": f"ad:{payload['action']}",
            "ip_address": (ip_address or "127.0.0.1")[:64],
            "user_agent": (user_agent or "")[:250],
            "metadata": payload,
            "detected_at": datetime.now(timezone.utc).isoformat(),
        }).execute()
        return True
    except Exception as exc:
        log.debug("[Ads] record_ad_view skipped: %s", exc)
        return False


def get_ad_views_analytics(limit: int = 100) -> dict:
    """Return aggregated ad impression stats and recent viewer log for Admin -> Ads."""
    client = _client()
    if not client:
        return {"total_views": 0, "by_slot": {}, "by_page": {}, "recent_views": []}
    try:
        res = (
            client.table("security_audit_logs")
            .select("user_id, event, ip_address, user_agent, metadata, detected_at")
            .ilike("event", "ad:%")
            .order("detected_at", desc=True)
            .limit(max(1, min(limit, 300)))
            .execute()
        )
        rows = res.data or []
        user_ids = list({r.get("user_id") for r in rows if r.get("user_id")})
        profiles_map = {}
        if user_ids:
            try:
                p_res = client.table("profiles").select("id, full_name, email").in_("id", user_ids[:100]).execute()
                for p in (p_res.data or []):
                    profiles_map[p["id"]] = p
            except Exception:
                pass

        by_slot = {}
        by_page = {}
        recent_views = []
        for r in rows:
            meta = r.get("metadata") or {}
            slot = meta.get("ad_slot") or "unknown"
            page = meta.get("page_path") or "/"
            by_slot[slot] = by_slot.get(slot, 0) + 1
            by_page[page] = by_page.get(page, 0) + 1

            uid = r.get("user_id")
            prof = profiles_map.get(uid, {}) if uid else {}
            who = prof.get("full_name") or prof.get("email") or meta.get("email") or (uid if uid else "Guest")
            recent_views.append({
                "who": who,
                "email": prof.get("email") or meta.get("email") or "",
                "user_id": uid or "",
                "ad_slot": slot,
                "placement": meta.get("placement") or "inline",
                "page_path": page,
                "action": meta.get("action") or str(r.get("event") or "").replace("ad:", ""),
                "ip": r.get("ip_address") or "—",
                "user_agent": (r.get("user_agent") or "")[:90],
                "detected_at": r.get("detected_at") or "",
            })

        return {
            "total_views": len(rows),
            "by_slot": dict(sorted(by_slot.items(), key=lambda x: x[1], reverse=True)),
            "by_page": dict(sorted(by_page.items(), key=lambda x: x[1], reverse=True)[:15]),
            "recent_views": recent_views,
        }
    except Exception as exc:
        log.warning("[Ads] get_ad_views_analytics failed: %s", exc)
        return {"total_views": 0, "by_slot": {}, "by_page": {}, "recent_views": []}
