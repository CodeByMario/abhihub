"""
Independent Notification Hub API Blueprint.
Exposes grouped feed, usage event ingestion, friend follows, and preferences.
"""

from flask import Blueprint, jsonify, request, session
from services import notification_hub as hub

notif_hub_bp = Blueprint("notif_hub", __name__)


def _current_user_id():
    user = session.get("user") or {}
    return user.get("uid") or user.get("id")


@notif_hub_bp.route("/api/hub/notifications", methods=["GET"])
def hub_feed():
    uid = _current_user_id()
    if not uid:
        return jsonify({"error": "Authentication required"}), 401
    category = request.args.get("category", "all").strip().lower()
    try:
        limit = max(1, min(100, int(request.args.get("limit", 30))))
    except ValueError:
        limit = 30
    return jsonify(hub.get_feed(uid, category=category, limit=limit))


@notif_hub_bp.route("/api/hub/unread-count", methods=["GET"])
def hub_unread_count():
    uid = _current_user_id()
    if not uid:
        return jsonify({"unread_count": 0})
    feed = hub.get_feed(uid, category="all", limit=50)
    return jsonify({"unread_count": feed.get("unread_count", 0)})


@notif_hub_bp.route("/api/hub/notifications/read", methods=["POST"])
def hub_mark_read():
    uid = _current_user_id()
    if not uid:
        return jsonify({"error": "Authentication required"}), 401
    data = request.get_json(silent=True) or {}
    return jsonify(hub.mark_read(uid, group_id=data.get("id")))


@notif_hub_bp.route("/api/hub/events", methods=["POST"])
def hub_emit_event():
    """
    Client/feature hook to record app usage and optionally trigger social notifications.
    Body: { event_type, subject?, resource_id?, action_url?, notify_peers? }
    """
    uid = _current_user_id()
    if not uid:
        return jsonify({"error": "Authentication required"}), 401
    data = request.get_json(silent=True) or {}
    event_type = str(data.get("event_type") or "").strip()
    if event_type not in hub.EVENT_TEMPLATES:
        return jsonify({"error": "Unsupported event_type"}), 400
    payload = {
        "subject": data.get("subject"),
        "resource_id": data.get("resource_id"),
        "action_url": data.get("action_url"),
        "days": data.get("days"),
        "message": data.get("message"),
    }
    notify_peers = bool(data.get("notify_peers", True))
    if notify_peers:
        return jsonify(hub.emit(event_type, uid, payload=payload))
    return jsonify(hub.record_activity_event(uid, event_type, payload.get("subject"), payload.get("resource_id"), payload))


@notif_hub_bp.route("/api/hub/follows", methods=["POST", "DELETE"])
def hub_follows():
    uid = _current_user_id()
    if not uid:
        return jsonify({"error": "Authentication required"}), 401
    data = request.get_json(silent=True) or {}
    target_id = str(data.get("target_user_id") or "").strip()
    if not target_id:
        return jsonify({"error": "target_user_id is required"}), 400
    follow = request.method == "POST"
    return jsonify(hub.toggle_follow(uid, target_id, follow=follow))


@notif_hub_bp.route("/api/hub/preferences", methods=["GET", "POST"])
def hub_preferences():
    uid = _current_user_id()
    if not uid:
        return jsonify({"error": "Authentication required"}), 401
    if request.method == "GET":
        return jsonify({"success": True, "preferences": hub._get_preferences(uid)})
    data = request.get_json(silent=True) or {}
    return jsonify(hub.update_preferences(uid, data))
