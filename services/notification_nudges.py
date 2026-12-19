"""
Usage-based notification nudge engine for AbhiHub.
Computes study streaks and comeback nudges from user_activity_events
and dispatches through the independent Notification Hub.
"""

from collections import defaultdict
from datetime import datetime, timedelta, timezone
import logging
from typing import Any, Dict, List, Set

from data.db import get_client
from services import notification_hub as hub

logger = logging.getLogger(__name__)


def compute_streak_days(active_dates: Set[str], today: datetime) -> int:
    """Count consecutive UTC days ending today or yesterday."""
    d = today.date()
    if d.isoformat() not in active_dates:
        d = d - timedelta(days=1)
    streak = 0
    while d.isoformat() in active_dates:
        streak += 1
        d = d - timedelta(days=1)
    return streak


def run_usage_nudges(lookback_days: int = 10, limit: int = 500) -> Dict[str, Any]:
    """
    Scan recent user_activity_events and emit:
      - study_streak (streak >= 2 days)
      - usage_comeback (inactive >= 2 days with a known last subject)
    """
    client = get_client()
    if not client:
        return {"success": False, "streaks": 0, "comebacks": 0}

    now = datetime.now(timezone.utc)
    since = (now - timedelta(days=lookback_days)).isoformat()
    try:
        res = (
            client.table("user_activity_events")
            .select("user_id, event_type, subject, created_at")
            .gte("created_at", since)
            .order("created_at", desc=True)
            .limit(limit)
            .execute()
        )
        rows: List[Dict[str, Any]] = list(res.data or [])
    except Exception as e:
        logger.warning(f"[NOTIF_NUDGES] Failed to read activity events: {e}")
        return {"success": False, "streaks": 0, "comebacks": 0, "error": str(e)}

    by_user_dates: Dict[str, Set[str]] = defaultdict(set)
    last_seen: Dict[str, datetime] = {}
    last_subject: Dict[str, str] = {}

    for r in rows:
        uid = str(r.get("user_id") or "")
        ts_raw = r.get("created_at")
        if not uid or not ts_raw:
            continue
        if r.get("event_type") in ("study_streak", "usage_comeback"):
            continue
        try:
            dt = datetime.fromisoformat(str(ts_raw).replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
        except Exception:
            continue
        by_user_dates[uid].add(dt.date().isoformat())
        if uid not in last_seen or dt > last_seen[uid]:
            last_seen[uid] = dt
            if r.get("subject"):
                last_subject[uid] = str(r["subject"])

    streaks = 0
    comebacks = 0
    for uid, dates in by_user_dates.items():
        streak = compute_streak_days(dates, now)
        if streak >= 2:
            hub.emit(
                "study_streak",
                uid,
                payload={"days": streak, "subject": "streak", "action_url": "/dashboard"},
                recipients=[uid],
            )
            streaks += 1
        elif uid in last_seen and (now - last_seen[uid]) >= timedelta(days=2):
            subj = last_subject.get(uid) or "your notes"
            hub.emit(
                "usage_comeback",
                uid,
                payload={"subject": subj, "action_url": "/dashboard"},
                recipients=[uid],
            )
            comebacks += 1

    return {"success": True, "streaks": streaks, "comebacks": comebacks, "users_scanned": len(by_user_dates)}
