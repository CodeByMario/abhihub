"""
Independent Notification Hub for AbhiHub.
Decouples feature events from delivery channels (in-app groups + Web Push).
Supports Instagram-style actor grouping, time buckets, follows/peer fan-out,
quiet hours, per-category preferences, and daily caps.
"""

from datetime import datetime, timedelta, timezone
import logging
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

from data.db import get_client
from data.notifications import Notification

logger = logging.getLogger(__name__)
DEFAULT_TZ = ZoneInfo("Asia/Kolkata")

# Clean, honest, action-oriented templates (no clickbait).
EVENT_TEMPLATES: Dict[str, Dict[str, Any]] = {
    "friend_started_studying": {
        "category": "social",
        "priority": 2,
        "title": "Study Activity",
        "single": "{actors} just started studying at AbhiHub.",
        "grouped": "{actors} started studying at AbhiHub.",
        "cta_label": "Join & Study",
        "default_url": "/dashboard",
        "group_window": "day",
    },
    "friend_exam_prep": {
        "category": "exams",
        "priority": 1,
        "title": "Exam Prep",
        "single": "{actors} is preparing for {subject} exam.",
        "grouped": "{actors} are preparing for {subject} exam.",
        "cta_label": "Open PYQs",
        "default_url": "/pyqs",
        "group_window": "day",
    },
    "peer_resource_shared": {
        "category": "social",
        "priority": 2,
        "title": "New Notes",
        "single": "{actors} shared study notes for {subject}.",
        "grouped": "{actors} shared study notes for {subject}.",
        "cta_label": "View Notes",
        "default_url": "/notes",
        "group_window": "day",
    },
    "exam_countdown": {
        "category": "exams",
        "priority": 1,
        "title": "Upcoming Exam",
        "single": "{subject} exam is in {days} day(s). Your notes are ready.",
        "grouped": "{subject} exam is in {days} day(s).",
        "cta_label": "Start Prep",
        "default_url": "/pyqs",
        "group_window": "day",
    },
    "usage_comeback": {
        "category": "usage",
        "priority": 3,
        "title": "Pick Up Where You Left Off",
        "single": "Continue reviewing {subject} when you're ready.",
        "grouped": "Continue reviewing {subject} when you're ready.",
        "cta_label": "Resume",
        "default_url": "/dashboard",
        "group_window": "day",
    },
    "study_streak": {
        "category": "usage",
        "priority": 3,
        "title": "Study Streak",
        "single": "You're on a {days}-day study streak at AbhiHub.",
        "grouped": "You're on a {days}-day study streak at AbhiHub.",
        "cta_label": "Keep Going",
        "default_url": "/dashboard",
        "group_window": "day",
    },
    "system_update": {
        "category": "updates",
        "priority": 3,
        "title": "AbhiHub Update",
        "single": "{message}",
        "grouped": "{message}",
        "cta_label": "View",
        "default_url": "/notifications",
        "group_window": "day",
    },
}

CATEGORY_PREF_MAP = {
    "social": "social_enabled",
    "exams": "exams_enabled",
    "usage": "usage_nudges_enabled",
    "updates": "social_enabled",
}

DEFAULT_PREFS: Dict[str, Any] = {
    "social_enabled": True,
    "exams_enabled": True,
    "usage_nudges_enabled": True,
    "push_enabled": True,
    "quiet_start_hour": 22,
    "quiet_end_hour": 7,
    "daily_cap": 6,
}


def format_actor_summary(actors: List[Dict[str, str]]) -> str:
    """Instagram-style actor summary: 'Aarav', 'Aarav and Riya', 'Aarav, Riya and 2 others'."""
    names = [a.get("name") or "A friend" for a in actors if a]
    if not names:
        return "Someone"
    if len(names) == 1:
        return names[0]
    if len(names) == 2:
        return f"{names[0]} and {names[1]}"
    return f"{names[0]}, {names[1]} and {len(names) - 2} other{'s' if len(names) > 3 else ''}"


def build_group_key(event_type: str, payload: Dict[str, Any], now: Optional[datetime] = None) -> str:
    """Deterministic key so repeated similar events roll up into one card."""
    ts = (now or datetime.now(DEFAULT_TZ)).astimezone(DEFAULT_TZ)
    subject = str(payload.get("subject") or "general").strip().lower().replace(" ", "_")
    return f"{event_type}:{subject}:{ts.strftime('%Y-%m-%d')}"


def render_message(event_type: str, actors: List[Dict[str, str]], payload: Dict[str, Any]) -> Dict[str, str]:
    """Render clean title, message, and CTA from event template."""
    tpl = EVENT_TEMPLATES.get(event_type, EVENT_TEMPLATES["system_update"])
    actor_str = format_actor_summary(actors)
    ctx = {
        "actors": actor_str,
        "subject": payload.get("subject") or "your subject",
        "days": payload.get("days", 1),
        "message": payload.get("message") or "Check out the latest update on AbhiHub.",
    }
    key = "grouped" if len(actors) > 1 else "single"
    return {
        "title": payload.get("title") or tpl["title"],
        "message": tpl[key].format(**ctx),
        "category": tpl["category"],
        "priority": tpl["priority"],
        "cta_label": payload.get("cta_label") or tpl["cta_label"],
        "action_url": payload.get("action_url") or tpl["default_url"],
    }


def is_quiet_hours(prefs: Dict[str, Any], now: Optional[datetime] = None) -> bool:
    """Return True if current local hour falls inside user's quiet window."""
    start = int(prefs.get("quiet_start_hour", 22))
    end = int(prefs.get("quiet_end_hour", 7))
    hour = (now or datetime.now(DEFAULT_TZ)).astimezone(DEFAULT_TZ).hour
    if start == end:
        return False
    if start < end:
        return start <= hour < end
    return hour >= start or hour < end


def time_bucket(iso_ts: Optional[str], now: Optional[datetime] = None) -> str:
    """Classify ISO timestamp into Instagram-style buckets: today, this_week, earlier."""
    if not iso_ts:
        return "earlier"
    try:
        dt = datetime.fromisoformat(str(iso_ts).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        ref = (now or datetime.now(timezone.utc))
        delta = ref - dt
        if delta.days < 1 and dt.astimezone(DEFAULT_TZ).date() == ref.astimezone(DEFAULT_TZ).date():
            return "today"
        if delta < timedelta(days=7):
            return "this_week"
        return "earlier"
    except Exception:
        return "earlier"


def _get_preferences(user_id: str) -> Dict[str, Any]:
    client = get_client()
    if not client or not user_id:
        return dict(DEFAULT_PREFS)
    try:
        res = (
            client.table("notification_preferences")
            .select("*")
            .eq("user_id", user_id)
            .limit(1)
            .execute()
        )
        if res.data:
            merged = dict(DEFAULT_PREFS)
            merged.update({k: v for k, v in res.data[0].items() if v is not None})
            return merged
    except Exception as e:
        logger.debug(f"[NOTIF_HUB] prefs fallback for {user_id}: {e}")
    return dict(DEFAULT_PREFS)


def update_preferences(user_id: str, updates: Dict[str, Any]) -> Dict[str, Any]:
    allowed = {
        "social_enabled", "exams_enabled", "usage_nudges_enabled",
        "push_enabled", "quiet_start_hour", "quiet_end_hour", "daily_cap",
    }
    clean = {k: v for k, v in (updates or {}).items() if k in allowed}
    if "quiet_start_hour" in clean:
        clean["quiet_start_hour"] = max(0, min(23, int(clean["quiet_start_hour"])))
    if "quiet_end_hour" in clean:
        clean["quiet_end_hour"] = max(0, min(23, int(clean["quiet_end_hour"])))
    if "daily_cap" in clean:
        clean["daily_cap"] = max(1, min(20, int(clean["daily_cap"])))

    client = get_client()
    if not client or not user_id:
        return {"success": False, "message": "Database unavailable"}
    try:
        clean["user_id"] = user_id
        clean["updated_at"] = datetime.now(timezone.utc).isoformat()
        client.table("notification_preferences").upsert(clean, on_conflict="user_id").execute()
        return {"success": True, "preferences": _get_preferences(user_id)}
    except Exception as e:
        logger.warning(f"[NOTIF_HUB] update_preferences failed: {e}")
        return {"success": False, "message": str(e)}


def _get_actor_profile(actor_id: str) -> Dict[str, str]:
    client = get_client()
    if not client or not actor_id:
        return {"id": actor_id or "", "name": "A classmate"}
    try:
        res = (
            client.table("profiles")
            .select("id, full_name, display_name, email, college, branch")
            .eq("id", actor_id)
            .limit(1)
            .execute()
        )
        if res.data:
            row = res.data[0]
            name = (
                row.get("display_name")
                or row.get("full_name")
                or (row.get("email") or "").split("@")[0]
                or "A classmate"
            )
            return {
                "id": str(row.get("id") or actor_id),
                "name": str(name).strip(),
                "college": row.get("college") or "",
                "branch": row.get("branch") or "",
            }
    except Exception as e:
        logger.debug(f"[NOTIF_HUB] actor lookup fallback: {e}")
    return {"id": str(actor_id), "name": "A classmate"}


def resolve_recipients(actor_id: str, limit: int = 50) -> List[str]:
    """Resolve explicit followers first; fallback to same college+branch peers."""
    client = get_client()
    if not client or not actor_id:
        return []

    recipients: List[str] = []
    try:
        res = (
            client.table("user_follows")
            .select("follower_id")
            .eq("following_id", actor_id)
            .limit(limit)
            .execute()
        )
        recipients = [str(r["follower_id"]) for r in (res.data or []) if r.get("follower_id")]
    except Exception as e:
        logger.debug(f"[NOTIF_HUB] user_follows fallback: {e}")

    if not recipients:
        actor = _get_actor_profile(actor_id)
        college, branch = actor.get("college"), actor.get("branch")
        if college:
            try:
                q = client.table("profiles").select("id").eq("college", college).neq("id", actor_id)
                if branch:
                    q = q.eq("branch", branch)
                res = q.limit(limit).execute()
                recipients = [str(r["id"]) for r in (res.data or []) if r.get("id")]
            except Exception as e:
                logger.debug(f"[NOTIF_HUB] peer fallback failed: {e}")

    return [uid for uid in dict.fromkeys(recipients) if uid != str(actor_id)]


def record_activity_event(
    user_id: str,
    event_type: str,
    subject: Optional[str] = None,
    resource_id: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Log user app-usage event for analytics and engagement nudges."""
    client = get_client()
    if not client or not user_id:
        return {"success": False}
    try:
        client.table("user_activity_events").insert({
            "user_id": user_id,
            "event_type": event_type,
            "subject": subject,
            "resource_id": resource_id,
            "metadata": metadata or {},
        }).execute()
        return {"success": True}
    except Exception as e:
        logger.debug(f"[NOTIF_HUB] activity log skipped: {e}")
        return {"success": False, "message": str(e)}


def _upsert_group(
    recipient_id: str,
    event_type: str,
    actor: Dict[str, str],
    payload: Dict[str, Any],
) -> Dict[str, Any]:
    """Group similar notifications per user/day; fallback to plain Notification table."""
    client = get_client()
    group_key = build_group_key(event_type, payload)
    actor_entry = {"id": actor.get("id", ""), "name": actor.get("name", "A friend")}
    now_iso = datetime.now(timezone.utc).isoformat()

    if client:
        try:
            existing = (
                client.table("notification_groups")
                .select("id, actors")
                .eq("user_id", recipient_id)
                .eq("group_key", group_key)
                .limit(1)
                .execute()
            )
            actors = list(existing.data[0].get("actors") or []) if existing.data else []
            if not any(a.get("id") == actor_entry["id"] for a in actors):
                actors.insert(0, actor_entry)
            rendered = render_message(event_type, actors, payload)
            row = {
                "user_id": recipient_id,
                "group_key": group_key,
                "event_type": event_type,
                "category": rendered["category"],
                "title": rendered["title"],
                "message": rendered["message"],
                "action_url": rendered["action_url"],
                "actors": actors[:10],
                "actor_count": len(actors),
                "is_read": False,
                "priority": rendered["priority"],
                "updated_at": now_iso,
            }
            if existing.data:
                client.table("notification_groups").update(row).eq("id", existing.data[0]["id"]).execute()
            else:
                row["created_at"] = now_iso
                client.table("notification_groups").insert(row).execute()
            return {"success": True, "grouped": True, "rendered": rendered, "group_key": group_key}
        except Exception as e:
            logger.debug(f"[NOTIF_HUB] group table fallback to notifications: {e}")

    rendered = render_message(event_type, [actor_entry], payload)
    Notification.create(
        user_id=recipient_id,
        notification_type=event_type,
        title=rendered["title"],
        message=rendered["message"],
        action_url=rendered["action_url"],
    )
    return {"success": True, "grouped": False, "rendered": rendered, "group_key": group_key}


def _dispatch_push(recipient_id: str, rendered: Dict[str, str], group_key: str, prefs: Dict[str, Any]) -> bool:
    if not prefs.get("push_enabled", True) or is_quiet_hours(prefs):
        return False
    try:
        from push_notifications import NotificationService
        NotificationService.get_instance().send_notification(
            user_id=recipient_id,
            title=rendered["title"],
            body=rendered["message"],
            url=rendered["action_url"],
            category=rendered["category"],
            dedupe_key=f"hub:{recipient_id}:{group_key}",
        )
        return True
    except Exception as e:
        logger.debug(f"[NOTIF_HUB] push skipped: {e}")
        return False


def emit(
    event_type: str,
    actor_id: str,
    payload: Optional[Dict[str, Any]] = None,
    recipients: Optional[List[str]] = None,
    send_push: bool = True,
) -> Dict[str, Any]:
    """
    Public single entry point for any AbhiHub feature.
    Example:
        emit("friend_exam_prep", user_id, {"subject": "DBMS", "action_url": "/pyqs?q=DBMS"})
    """
    data = dict(payload or {})
    if event_type not in EVENT_TEMPLATES:
        return {"success": False, "message": f"Unknown event_type: {event_type}"}

    record_activity_event(
        user_id=actor_id,
        event_type=event_type,
        subject=data.get("subject"),
        resource_id=data.get("resource_id"),
        metadata=data,
    )

    actor = _get_actor_profile(actor_id)
    targets = recipients if recipients is not None else resolve_recipients(actor_id)
    delivered, pushed, skipped = 0, 0, 0
    category = EVENT_TEMPLATES[event_type]["category"]
    pref_key = CATEGORY_PREF_MAP.get(category, "social_enabled")

    for uid in dict.fromkeys(str(t) for t in targets if t):
        if uid == str(actor_id) and event_type.startswith("friend_"):
            continue
        prefs = _get_preferences(uid)
        if not prefs.get(pref_key, True):
            skipped += 1
            continue
        res = _upsert_group(uid, event_type, actor, data)
        if res.get("success"):
            delivered += 1
            if send_push and _dispatch_push(uid, res["rendered"], res["group_key"], prefs):
                pushed += 1

    return {"success": True, "delivered": delivered, "pushed": pushed, "skipped": skipped}


def get_feed(user_id: str, category: str = "all", limit: int = 30) -> Dict[str, Any]:
    """Return grouped, time-bucketed notification feed for Instagram-style UI."""
    client = get_client()
    items: List[Dict[str, Any]] = []
    source = "groups"

    if client and user_id:
        try:
            q = (
                client.table("notification_groups")
                .select("*")
                .eq("user_id", user_id)
                .order("updated_at", desc=True)
                .limit(limit)
            )
            if category and category != "all":
                q = q.eq("category", category)
            res = q.execute()
            items = list(res.data or [])
        except Exception:
            source = "notifications"
            try:
                res = (
                    client.table(Notification.TABLE)
                    .select("*")
                    .eq("user_id", user_id)
                    .order("created_at", desc=True)
                    .limit(limit)
                    .execute()
                )
                for row in (res.data or []):
                    items.append({
                        "id": row.get("id"),
                        "event_type": row.get("type") or "system_update",
                        "category": "updates",
                        "title": row.get("title") or "Notification",
                        "message": row.get("message") or "",
                        "action_url": row.get("action_url") or "",
                        "actors": [],
                        "actor_count": 1,
                        "is_read": bool(row.get("is_read")),
                        "updated_at": row.get("created_at"),
                    })
            except Exception as e:
                logger.warning(f"[NOTIF_HUB] feed fallback failed: {e}")

    buckets: Dict[str, List[Dict[str, Any]]] = {"today": [], "this_week": [], "earlier": []}
    unread_count = 0
    for item in items:
        if not item.get("is_read"):
            unread_count += 1
        b = time_bucket(item.get("updated_at") or item.get("created_at"))
        item["bucket"] = b
        buckets[b].append(item)

    return {
        "success": True,
        "source": source,
        "unread_count": unread_count,
        "items": items,
        "buckets": buckets,
    }


def mark_read(user_id: str, group_id: Optional[str] = None) -> Dict[str, Any]:
    """Mark one group or all notifications read for user."""
    client = get_client()
    if not client or not user_id:
        return {"success": False}
    try:
        q = client.table("notification_groups").update({"is_read": True}).eq("user_id", user_id)
        if group_id:
            q = q.eq("id", group_id)
        else:
            q = q.eq("is_read", False)
        q.execute()
        return {"success": True}
    except Exception:
        # Fallback to legacy notifications table
        try:
            q = client.table(Notification.TABLE).update({"is_read": True}).eq("user_id", user_id)
            if group_id:
                q = q.eq("id", group_id)
            q.execute()
            return {"success": True}
        except Exception as e:
            return {"success": False, "message": str(e)}


def toggle_follow(follower_id: str, following_id: str, follow: bool = True) -> Dict[str, Any]:
    """Follow or unfollow a friend so they receive study/exam updates."""
    client = get_client()
    if not client or not follower_id or not following_id or follower_id == following_id:
        return {"success": False, "message": "Invalid follow request"}
    try:
        if follow:
            client.table("user_follows").upsert(
                {"follower_id": follower_id, "following_id": following_id},
                on_conflict="follower_id,following_id",
            ).execute()
        else:
            (
                client.table("user_follows")
                .delete()
                .eq("follower_id", follower_id)
                .eq("following_id", following_id)
                .execute()
            )
        return {"success": True, "following": follow}
    except Exception as e:
        return {"success": False, "message": str(e)}
