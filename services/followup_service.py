"""
Pending Work & Follow-Up System Service.
Tracks unfinished user tasks (uploads, purchases, onboarding), enforces
quiet hours / daily caps / consent, verifies completion before sending,
and dispatches idempotent follow-ups across push, in-app, and email.
"""

import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

logger = logging.getLogger(__name__)

TERMINAL_STATUSES = {"COMPLETED", "EXPIRED", "CANCELLED", "SUPPRESSED"}
VALID_CHANNELS = ("push", "in_app", "email", "whatsapp", "sms")

DEFAULT_POLICIES: Dict[str, Dict[str, Any]] = {
    "UPLOAD": {
        "delays_minutes": [60, 1440, 4320],
        "channels": ["push", "email", "in_app"],
        "max_followups": 3,
        "expire_after_hours": 168,
        "daily_cap_per_user": 1,
    },
    "PREMIUM_PURCHASE": {
        "delays_minutes": [30, 1440, 4320],
        "channels": ["push", "email", "in_app"],
        "max_followups": 3,
        "expire_after_hours": 168,
        "daily_cap_per_user": 1,
    },
    "FILE_PURCHASE": {
        "delays_minutes": [30, 1440, 7200],
        "channels": ["push", "email", "in_app"],
        "max_followups": 3,
        "expire_after_hours": 168,
        "daily_cap_per_user": 1,
    },
    "PROFILE_ONBOARDING": {
        "delays_minutes": [1440, 4320],
        "channels": ["push", "in_app"],
        "max_followups": 2,
        "expire_after_hours": 168,
        "daily_cap_per_user": 1,
    },
}

DEFAULT_TEMPLATES: Dict[str, Dict[str, str]] = {
    "UPLOAD": {
        "title": "Finish your upload (+25 XP)",
        "body": "Your draft \"{title}\" is saved. Publish it in seconds to help your campus.",
        "cta_url": "/upload",
    },
    "PREMIUM_PURCHASE": {
        "title": "Complete your Premium upgrade",
        "body": "Your AbhiHub Premium checkout is ready whenever you are.",
        "cta_url": "/payment",
    },
    "FILE_PURCHASE": {
        "title": "Complete your document unlock",
        "body": "Your checkout for \"{title}\" is still pending.",
        "cta_url": "/library",
    },
    "PROFILE_ONBOARDING": {
        "title": "Finish setting up your profile",
        "body": "Add your college and branch to get tailored notes and PYQs.",
        "cta_url": "/onboarding",
    },
}


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _parse_dt(val: Any) -> Optional[datetime]:
    if isinstance(val, datetime):
        return val if val.tzinfo else val.replace(tzinfo=timezone.utc)
    if not val:
        return None
    try:
        s = str(val).replace("Z", "+00:00")
        dt = datetime.fromisoformat(s)
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except Exception:
        return None


def _get_db(client=None):
    if client is not None:
        return client
    try:
        from methods.supabase_helper import init_supabase, init_supabase_admin
        return init_supabase_admin() or init_supabase()
    except Exception:
        return None


def _table(client, name: str):
    """Query a follow-up table in the `abhihub` schema when supported."""
    if hasattr(client, "schema"):
        return client.schema("abhihub").table(name)
    return client.table(name)


def get_policy(task_type: str, db=None) -> Dict[str, Any]:
    """Return active follow-up policy for a task_type, falling back to defaults."""
    key = (task_type or "").strip().upper()
    fallback = DEFAULT_POLICIES.get(key, DEFAULT_POLICIES["UPLOAD"])
    client = _get_db(db)
    if client:
        try:
            res = (
                _table(client, "followup_policies")
                .select("*")
                .eq("task_type", key)
                .eq("is_active", True)
                .limit(1)
                .execute()
            )
            if res.data:
                return res.data[0]
        except Exception as exc:
            logger.debug("[FOLLOWUP] policy lookup fallback for %s: %s", key, exc)
    return {"task_type": key, **fallback}


def get_user_prefs(user_id: str, db=None) -> Dict[str, Any]:
    """Fetch user notification preferences and quiet hours with safe defaults."""
    defaults = {
        "user_id": user_id,
        "push_enabled": True,
        "in_app_enabled": True,
        "email_enabled": True,
        "whatsapp_enabled": False,
        "sms_enabled": False,
        "quiet_start_hour": 22,
        "quiet_end_hour": 8,
        "timezone": "Asia/Kolkata",
        "unsubscribed_all": False,
    }
    client = _get_db(db)
    if not client or not user_id:
        return defaults
    try:
        res = (
            _table(client, "user_contact_prefs")
            .select("*")
            .eq("user_id", user_id)
            .limit(1)
            .execute()
        )
        if res.data:
            return {**defaults, **res.data[0]}
    except Exception as exc:
        logger.debug("[FOLLOWUP] prefs fallback for %s: %s", user_id, exc)
    return defaults


def is_in_quiet_hours(dt_utc: datetime, prefs: Dict[str, Any]) -> Tuple[bool, datetime]:
    """Check if dt_utc falls in user's quiet hours; return (in_quiet, next_allowed_utc)."""
    tz_name = prefs.get("timezone") or "Asia/Kolkata"
    try:
        tz = ZoneInfo(tz_name)
    except Exception:
        tz = ZoneInfo("Asia/Kolkata")
    local_dt = dt_utc.astimezone(tz)
    start_h = int(prefs.get("quiet_start_hour", 22))
    end_h = int(prefs.get("quiet_end_hour", 8))
    hour = local_dt.hour

    if start_h == end_h:
        return False, dt_utc
    if start_h > end_h:
        in_quiet = hour >= start_h or hour < end_h
        if not in_quiet:
            return False, dt_utc
        target_date = local_dt.date() if hour < end_h else (local_dt + timedelta(days=1)).date()
    else:
        in_quiet = start_h <= hour < end_h
        if not in_quiet:
            return False, dt_utc
        target_date = local_dt.date()

    next_local = datetime(
        target_date.year, target_date.month, target_date.day, end_h, 0, 0, tzinfo=tz
    )
    return True, next_local.astimezone(timezone.utc)


def _compute_next_followup(
    base_time: datetime, step_no: int, policy: Dict[str, Any], prefs: Dict[str, Any]
) -> Optional[datetime]:
    delays = policy.get("delays_minutes") or [60, 1440, 4320]
    max_followups = int(policy.get("max_followups", len(delays)))
    if step_no >= max_followups or step_no >= len(delays):
        return None
    candidate = base_time + timedelta(minutes=int(delays[step_no]))
    in_quiet, shifted = is_in_quiet_hours(candidate, prefs)
    return shifted if in_quiet else candidate


def _daily_cap_reached(user_id: str, cap: int, db=None) -> bool:
    if cap <= 0:
        return True
    client = _get_db(db)
    if not client:
        return False
    since = (_now_utc() - timedelta(hours=24)).isoformat()
    try:
        res = (
            _table(client, "followup_attempts")
            .select("id")
            .eq("user_id", user_id)
            .in_("status", ["SENT", "DELIVERED", "OPENED", "CLICKED"])
            .gte("sent_at", since)
            .limit(cap)
            .execute()
        )
        return len(res.data or []) >= cap
    except Exception as exc:
        logger.debug("[FOLLOWUP] daily cap check note: %s", exc)
        return False


def _choose_channel(step_no: int, policy: Dict[str, Any], prefs: Dict[str, Any]) -> Optional[str]:
    if prefs.get("unsubscribed_all"):
        return None
    channels = policy.get("channels") or ["push", "in_app"]
    ordered = channels[step_no:] + channels[:step_no] if step_no < len(channels) else channels
    for ch in ordered:
        if ch in VALID_CHANNELS and prefs.get(f"{ch}_enabled", ch == "in_app"):
            return ch
    return None


def is_task_completed_in_source(task: Dict[str, Any], db=None) -> bool:
    """Pre-send verification against source tables to prevent stale reminders."""
    client = _get_db(db)
    if not client:
        return False
    task_type = (task.get("task_type") or "").upper()
    user_id = task.get("user_id")
    ref_id = str(task.get("reference_id") or "").strip()
    meta = task.get("metadata") or {}
    try:
        if task_type == "UPLOAD":
            doc_id = meta.get("doc_id") or (ref_id if ref_id and not ref_id.startswith("draft_") else None)
            if doc_id:
                res = client.table("documents").select("id").eq("id", doc_id).limit(1).execute()
                return bool(res.data)
        elif task_type in ("PREMIUM_PURCHASE", "FILE_PURCHASE"):
            if ref_id:
                res = (
                    client.table("credit_transactions")
                    .select("status")
                    .eq("order_id", ref_id)
                    .limit(1)
                    .execute()
                )
                if res.data and str(res.data[0].get("status", "")).lower() in ("completed", "paid", "captured"):
                    return True
            if task_type == "PREMIUM_PURCHASE" and user_id:
                res = (
                    client.table("profiles")
                    .select("subscription_tier")
                    .eq("id", user_id)
                    .limit(1)
                    .execute()
                )
                if res.data and str(res.data[0].get("subscription_tier") or "").lower() == "premium":
                    return True
        elif task_type == "PROFILE_ONBOARDING" and user_id:
            res = (
                client.table("profiles")
                .select("college_id, department_id")
                .eq("id", user_id)
                .limit(1)
                .execute()
            )
            if res.data and res.data[0].get("college_id") and res.data[0].get("department_id"):
                return True
    except Exception as exc:
        logger.debug("[FOLLOWUP] source check note: %s", exc)
    return False


def _render_message(task: Dict[str, Any], channel: str, step_no: int) -> Dict[str, str]:
    task_type = (task.get("task_type") or "UPLOAD").upper()
    meta = task.get("metadata") or {}
    tpl = DEFAULT_TEMPLATES.get(task_type, DEFAULT_TEMPLATES["UPLOAD"])
    title_val = meta.get("title") or meta.get("doc_title") or meta.get("subject") or "your document"
    body = tpl["body"].format(title=title_val)
    cta_url = meta.get("resume_url") or tpl["cta_url"]
    return {
        "template_key": f"{task_type.lower()}_step_{step_no + 1}_{channel}",
        "title": tpl["title"],
        "body": body,
        "cta_url": cta_url,
    }


def _dispatch_channel(task: Dict[str, Any], channel: str, msg: Dict[str, str], step_no: int, db=None) -> Tuple[bool, Optional[str], Optional[str]]:
    """Send message over the selected channel. Returns (ok, provider_id, error)."""
    user_id = task["user_id"]
    task_id = task["id"]
    dedupe_key = f"followup:{task_id}:{step_no + 1}"

    if channel == "push":
        try:
            from push_notifications import send_notification
            res = send_notification(
                user_id=user_id,
                title=msg["title"],
                body=msg["body"],
                url=msg["cta_url"],
                tag=f"followup-{task.get('task_type', 'task').lower()}",
                category="followup",
                dedupe_key=dedupe_key,
            )
            sent_count = int((res or {}).get("sent", 0) or 0)
            if (res or {}).get("success") or sent_count > 0:
                return True, dedupe_key, None
            return False, None, (res or {}).get("error") or "No active push subscription"
        except Exception as exc:
            return False, None, str(exc)

    if channel == "in_app":
        client = _get_db(db)
        if not client:
            return True, dedupe_key, None
        try:
            client.table("notifications").insert({
                "user_id": user_id,
                "title": msg["title"],
                "message": msg["body"],
                "type": "followup",
                "action_url": msg["cta_url"],
                "is_read": False,
            }).execute()
            return True, dedupe_key, None
        except Exception as exc:
            return False, None, str(exc)

    if channel == "email":
        try:
            from services import email_service  # optional if configured
            send_fn = getattr(email_service, "send_followup_email", None)
            if callable(send_fn):
                ok = send_fn(user_id=user_id, subject=msg["title"], body=msg["body"], cta_url=msg["cta_url"])
                return bool(ok), dedupe_key if ok else None, None if ok else "Email send failed"
        except ImportError:
            pass
        return False, None, "Email channel not configured"

    return False, None, f"Unsupported channel: {channel}"


def record_event(
    event_type: str,
    user_id: str,
    task_type: str,
    reference_id: Optional[str] = None,
    step_reached: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None,
    db=None,
) -> Dict[str, Any]:
    """Handle task.started, task.progress, task.completed, and task.cancelled events."""
    if not user_id or not task_type:
        return {"success": False, "error": "user_id and task_type are required"}

    ev = (event_type or "").strip().lower()
    t_type = task_type.strip().upper()
    ref = str(reference_id or "").strip()
    now = _now_utc()
    client = _get_db(db)
    if not client:
        return {"success": False, "error": "Database unavailable"}

    try:
        existing_res = (
            _table(client, "pending_tasks")
            .select("*")
            .eq("user_id", user_id)
            .eq("task_type", t_type)
            .eq("reference_id", ref)
            .limit(1)
            .execute()
        )
        existing = existing_res.data[0] if existing_res.data else None
    except Exception as exc:
        logger.warning("[FOLLOWUP] pending_tasks lookup failed: %s", exc)
        return {"success": False, "error": str(exc)}

    if ev in ("task.completed", "task.cancelled"):
        target_status = "COMPLETED" if ev == "task.completed" else "CANCELLED"
        if not existing:
            return {"success": True, "status": target_status, "updated": False}
        if existing.get("status") in TERMINAL_STATUSES:
            return {"success": True, "task": existing, "updated": False}
        patch: Dict[str, Any] = {
            "status": target_status,
            "next_followup_at": None,
            "updated_at": now.isoformat(),
        }
        if target_status == "COMPLETED":
            patch["completed_at"] = now.isoformat()
        if metadata:
            patch["metadata"] = {**(existing.get("metadata") or {}), **metadata}
        res = _table(client, "pending_tasks").update(patch).eq("id", existing["id"]).execute()
        return {"success": True, "task": (res.data or [existing])[0], "updated": True}

    policy = get_policy(t_type, db=client)
    prefs = get_user_prefs(user_id, db=client)
    next_at = _compute_next_followup(now, existing.get("followup_count", 0) if existing else 0, policy, prefs)
    expires_at = now + timedelta(hours=int(policy.get("expire_after_hours", 168)))

    if existing:
        if existing.get("status") in TERMINAL_STATUSES:
            return {"success": True, "task": existing, "ignored": "terminal_status"}
        patch = {
            "last_activity_at": now.isoformat(),
            "next_followup_at": next_at.isoformat() if next_at else None,
            "updated_at": now.isoformat(),
        }
        if step_reached:
            patch["step_reached"] = step_reached
        if metadata:
            patch["metadata"] = {**(existing.get("metadata") or {}), **metadata}
        res = _table(client, "pending_tasks").update(patch).eq("id", existing["id"]).execute()
        return {"success": True, "task": (res.data or [existing])[0], "created": False}

    row = {
        "id": str(uuid.uuid4()),
        "user_id": user_id,
        "task_type": t_type,
        "reference_id": ref,
        "status": "PENDING",
        "step_reached": step_reached or "started",
        "metadata": metadata or {},
        "started_at": now.isoformat(),
        "last_activity_at": now.isoformat(),
        "next_followup_at": next_at.isoformat() if next_at else None,
        "followup_count": 0,
        "max_followups": int(policy.get("max_followups", 3)),
        "expires_at": expires_at.isoformat(),
    }
    res = _table(client, "pending_tasks").insert(row).execute()
    return {"success": True, "task": (res.data or [row])[0], "created": True}


def get_user_pending_tasks(user_id: str, db=None) -> List[Dict[str, Any]]:
    """Return active PENDING tasks for a user ('Continue where you left off')."""
    client = _get_db(db)
    if not client or not user_id:
        return []
    try:
        res = (
            _table(client, "pending_tasks")
            .select("*")
            .eq("user_id", user_id)
            .eq("status", "PENDING")
            .order("last_activity_at", desc=True)
            .limit(10)
            .execute()
        )
        return res.data or []
    except Exception as exc:
        logger.debug("[FOLLOWUP] list pending tasks error: %s", exc)
        return []


def snooze_pending_task(task_id: str, hours: int = 24, user_id: Optional[str] = None, db=None) -> Dict[str, Any]:
    client = _get_db(db)
    if not client:
        return {"success": False, "error": "Database unavailable"}
    hours = max(1, min(int(hours or 24), 168))
    next_at = (_now_utc() + timedelta(hours=hours)).isoformat()
    q = _table(client, "pending_tasks").update({"next_followup_at": next_at, "updated_at": _now_utc().isoformat()}).eq("id", task_id).eq("status", "PENDING")
    if user_id:
        q = q.eq("user_id", user_id)
    res = q.execute()
    if not res.data:
        return {"success": False, "error": "Pending task not found"}
    return {"success": True, "task": res.data[0]}


def dismiss_pending_task(task_id: str, user_id: Optional[str] = None, db=None) -> Dict[str, Any]:
    client = _get_db(db)
    if not client:
        return {"success": False, "error": "Database unavailable"}
    now = _now_utc().isoformat()
    q = _table(client, "pending_tasks").update({"status": "SUPPRESSED", "next_followup_at": None, "updated_at": now}).eq("id", task_id).eq("status", "PENDING")
    if user_id:
        q = q.eq("user_id", user_id)
    res = q.execute()
    if not res.data:
        return {"success": False, "error": "Pending task not found"}
    return {"success": True, "task": res.data[0]}


def unsubscribe_user(user_id: str, channel: Optional[str] = None, unsubscribe_all: bool = False, db=None) -> Dict[str, Any]:
    client = _get_db(db)
    if not client or not user_id:
        return {"success": False, "error": "Invalid request"}
    patch: Dict[str, Any] = {"user_id": user_id, "updated_at": _now_utc().isoformat()}
    if unsubscribe_all or not channel:
        patch["unsubscribed_all"] = True
    elif channel in VALID_CHANNELS:
        patch[f"{channel}_enabled"] = False
    else:
        return {"success": False, "error": f"Unknown channel: {channel}"}
    res = _table(client, "user_contact_prefs").upsert(patch, on_conflict="user_id").execute()
    return {"success": True, "prefs": (res.data or [patch])[0]}


def handle_delivery_webhook(provider_message_id: str, status: str, error_message: Optional[str] = None, db=None) -> Dict[str, Any]:
    client = _get_db(db)
    if not client or not provider_message_id:
        return {"success": False, "error": "provider_message_id is required"}
    normalized = (status or "").strip().upper()
    if normalized not in ("DELIVERED", "OPENED", "CLICKED", "FAILED"):
        return {"success": False, "error": f"Invalid status: {status}"}
    patch: Dict[str, Any] = {"status": normalized}
    if error_message:
        patch["error_message"] = str(error_message)[:500]
    res = (
        _table(client, "followup_attempts")
        .update(patch)
        .eq("provider_message_id", provider_message_id)
        .execute()
    )
    return {"success": True, "updated": len(res.data or [])}


def process_due_followups(limit: int = 50, db=None) -> Dict[str, int]:
    """Process PENDING tasks whose next_followup_at <= now."""
    stats = {"checked": 0, "sent": 0, "completed": 0, "expired": 0, "deferred": 0, "skipped": 0}
    client = _get_db(db)
    if not client:
        return stats

    now = _now_utc()
    try:
        res = (
            _table(client, "pending_tasks")
            .select("*")
            .eq("status", "PENDING")
            .lte("next_followup_at", now.isoformat())
            .order("next_followup_at")
            .limit(limit)
            .execute()
        )
        tasks = res.data or []
    except Exception as exc:
        logger.debug("[FOLLOWUP] due-task query skipped: %s", exc)
        return stats

    for task in tasks:
        stats["checked"] += 1
        task_id = task["id"]
        user_id = task["user_id"]
        expires_at = _parse_dt(task.get("expires_at"))

        if expires_at and now >= expires_at:
            _table(client, "pending_tasks").update({"status": "EXPIRED", "next_followup_at": None, "updated_at": now.isoformat()}).eq("id", task_id).execute()
            stats["expired"] += 1
            continue

        if is_task_completed_in_source(task, db=client):
            _table(client, "pending_tasks").update({"status": "COMPLETED", "completed_at": now.isoformat(), "next_followup_at": None, "updated_at": now.isoformat()}).eq("id", task_id).execute()
            stats["completed"] += 1
            continue

        policy = get_policy(task["task_type"], db=client)
        prefs = get_user_prefs(user_id, db=client)
        if prefs.get("unsubscribed_all"):
            _table(client, "pending_tasks").update({"status": "SUPPRESSED", "next_followup_at": None, "updated_at": now.isoformat()}).eq("id", task_id).execute()
            stats["skipped"] += 1
            continue

        in_quiet, next_allowed = is_in_quiet_hours(now, prefs)
        if in_quiet:
            _table(client, "pending_tasks").update({"next_followup_at": next_allowed.isoformat(), "updated_at": now.isoformat()}).eq("id", task_id).execute()
            stats["deferred"] += 1
            continue

        if _daily_cap_reached(user_id, int(policy.get("daily_cap_per_user", 1)), db=client):
            defer_to = (now + timedelta(hours=24)).isoformat()
            _table(client, "pending_tasks").update({"next_followup_at": defer_to, "updated_at": now.isoformat()}).eq("id", task_id).execute()
            stats["deferred"] += 1
            continue

        step_no = int(task.get("followup_count", 0))
        channel = _choose_channel(step_no, policy, prefs)
        if not channel:
            _table(client, "pending_tasks").update({"status": "SUPPRESSED", "next_followup_at": None, "updated_at": now.isoformat()}).eq("id", task_id).execute()
            stats["skipped"] += 1
            continue

        # Idempotency check for (pending_task_id, step_no + 1)
        dup = (
            _table(client, "followup_attempts")
            .select("id")
            .eq("pending_task_id", task_id)
            .eq("step_no", step_no + 1)
            .limit(1)
            .execute()
        )
        if dup.data:
            stats["skipped"] += 1
            continue

        msg = _render_message(task, channel, step_no)
        ok, provider_id, err = _dispatch_channel(task, channel, msg, step_no, db=client)
        attempt_row = {
            "id": str(uuid.uuid4()),
            "pending_task_id": task_id,
            "user_id": user_id,
            "step_no": step_no + 1,
            "channel": channel,
            "template_key": msg["template_key"],
            "scheduled_for": task.get("next_followup_at"),
            "sent_at": now.isoformat() if ok else None,
            "status": "SENT" if ok else "FAILED",
            "provider_message_id": provider_id,
            "error_message": err,
        }
        _table(client, "followup_attempts").insert(attempt_row).execute()

        new_count = step_no + 1
        next_at = _compute_next_followup(now, new_count, policy, prefs)
        new_status = "PENDING" if next_at else "EXPIRED"
        _table(client, "pending_tasks").update({
            "followup_count": new_count,
            "next_followup_at": next_at.isoformat() if next_at else None,
            "status": new_status,
            "updated_at": now.isoformat(),
        }).eq("id", task_id).execute()

        if ok:
            stats["sent"] += 1
        else:
            stats["skipped"] += 1

    return stats


def reconcile_pending_tasks(limit: int = 200, db=None) -> Dict[str, int]:
    """Reconciliation sweep: close completed or expired tasks missed by events."""
    stats = {"checked": 0, "completed": 0, "expired": 0}
    client = _get_db(db)
    if not client:
        return stats
    now = _now_utc()
    try:
        res = (
            _table(client, "pending_tasks")
            .select("*")
            .eq("status", "PENDING")
            .order("last_activity_at")
            .limit(limit)
            .execute()
        )
        tasks = res.data or []
    except Exception as exc:
        logger.debug("[FOLLOWUP] reconciliation skipped: %s", exc)
        return stats

    for task in tasks:
        stats["checked"] += 1
        expires_at = _parse_dt(task.get("expires_at"))
        if expires_at and now >= expires_at:
            _table(client, "pending_tasks").update({"status": "EXPIRED", "next_followup_at": None, "updated_at": now.isoformat()}).eq("id", task["id"]).execute()
            stats["expired"] += 1
        elif is_task_completed_in_source(task, db=client):
            _table(client, "pending_tasks").update({"status": "COMPLETED", "completed_at": now.isoformat(), "next_followup_at": None, "updated_at": now.isoformat()}).eq("id", task["id"]).execute()
            stats["completed"] += 1
    return stats
