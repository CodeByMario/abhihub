"""
Follow-Up & Pending Work REST API Blueprint.
"""

import hmac
import logging
import os
import uuid
from flask import Blueprint, jsonify, request, session
from routes.auth import auth_required
from services.followup_service import (
    dismiss_pending_task,
    get_user_pending_tasks,
    handle_delivery_webhook,
    record_event,
    snooze_pending_task,
    unsubscribe_user,
)

logger = logging.getLogger(__name__)
followup_bp = Blueprint("followup", __name__)

ALLOWED_EVENTS = {"task.started", "task.progress", "task.completed", "task.cancelled"}


def _session_uid() -> str:
    return str((session.get("user") or {}).get("uid") or "").strip()


def _is_valid_uuid(val: str) -> bool:
    try:
        uuid.UUID(str(val))
        return True
    except (ValueError, TypeError, AttributeError):
        return False


def _verify_secret(header_name: str, env_var: str) -> bool:
    expected = (os.getenv(env_var) or "").strip()
    provided = (request.headers.get(header_name) or "").strip()
    if not expected or not provided:
        return False
    return hmac.compare_digest(expected, provided)


@followup_bp.route("/events", methods=["POST"])
@followup_bp.route("/api/followup/events", methods=["POST"])
def ingest_followup_event():
    """Ingest task.started, task.progress, task.completed, task.cancelled events."""
    session_uid = _session_uid()
    is_internal = _verify_secret("X-Followup-Secret", "FOLLOWUP_INTERNAL_SECRET")
    if not session_uid and not is_internal:
        return jsonify({"success": False, "error": "Authentication required"}), 401

    data = request.get_json(silent=True) or {}
    event_type = str(data.get("event_type") or "").strip().lower()
    task_type = str(data.get("task_type") or "").strip().upper()
    if event_type not in ALLOWED_EVENTS or not task_type or len(task_type) > 64:
        return jsonify({"success": False, "error": "Invalid event_type or task_type"}), 400

    # Derive user_id from authenticated session unless called by trusted internal worker/admin
    is_admin = bool((session.get("user") or {}).get("is_admin"))
    if is_internal or is_admin:
        user_id = str(data.get("user_id") or session_uid).strip()
    else:
        user_id = session_uid
    if not user_id:
        return jsonify({"success": False, "error": "user_id is required"}), 400

    step_reached = data.get("step_reached")
    if step_reached is not None:
        step_reached = str(step_reached).strip()[:64]

    res = record_event(
        event_type=event_type,
        user_id=user_id,
        task_type=task_type,
        reference_id=data.get("reference_id"),
        step_reached=step_reached,
        metadata=data.get("metadata") if isinstance(data.get("metadata"), dict) else None,
    )
    return jsonify(res), (200 if res.get("success") else 400)


@followup_bp.route("/users/<user_id>/pending-tasks", methods=["GET"])
@followup_bp.route("/api/followup/pending-tasks", methods=["GET"])
@auth_required
def list_pending_tasks(user_id=None):
    """Fetch active pending tasks for 'Continue where you left off' UI."""
    uid = _session_uid()
    target_uid = str(user_id or uid).strip()
    if not uid or (target_uid != uid and not (session.get("user") or {}).get("is_admin")):
        return jsonify({"success": False, "error": "Forbidden"}), 403
    tasks = get_user_pending_tasks(target_uid)
    return jsonify({"success": True, "tasks": tasks}), 200


@followup_bp.route("/pending-tasks/<task_id>/snooze", methods=["POST"])
@followup_bp.route("/api/followup/pending-tasks/<task_id>/snooze", methods=["POST"])
@auth_required
def snooze_task(task_id):
    if not _is_valid_uuid(task_id):
        return jsonify({"success": False, "error": "Invalid task_id"}), 400
    data = request.get_json(silent=True) or {}
    try:
        hours = int(data.get("hours", 24) or 24)
    except (TypeError, ValueError):
        return jsonify({"success": False, "error": "hours must be an integer"}), 400
    res = snooze_pending_task(task_id=task_id, hours=hours, user_id=_session_uid())
    return jsonify(res), (200 if res.get("success") else 404)


@followup_bp.route("/pending-tasks/<task_id>/dismiss", methods=["POST"])
@followup_bp.route("/api/followup/pending-tasks/<task_id>/dismiss", methods=["POST"])
@auth_required
def dismiss_task(task_id):
    if not _is_valid_uuid(task_id):
        return jsonify({"success": False, "error": "Invalid task_id"}), 400
    res = dismiss_pending_task(task_id=task_id, user_id=_session_uid())
    return jsonify(res), (200 if res.get("success") else 404)


@followup_bp.route("/unsubscribe", methods=["POST"])
@followup_bp.route("/api/followup/unsubscribe", methods=["POST"])
@auth_required
def unsubscribe_followup():
    data = request.get_json(silent=True) or {}
    user_id = _session_uid()
    res = unsubscribe_user(
        user_id=user_id,
        channel=data.get("channel"),
        unsubscribe_all=bool(data.get("unsubscribe_all", False)),
    )
    return jsonify(res), (200 if res.get("success") else 400)


@followup_bp.route("/webhooks/delivery", methods=["POST"])
def delivery_webhook():
    if not _verify_secret("X-Webhook-Secret", "FOLLOWUP_WEBHOOK_SECRET"):
        return jsonify({"success": False, "error": "Invalid or missing webhook secret"}), 401
    data = request.get_json(silent=True) or {}
    provider_message_id = str(data.get("provider_message_id") or "").strip()
    status = str(data.get("status") or "").strip()
    res = handle_delivery_webhook(
        provider_message_id=provider_message_id,
        status=status,
        error_message=data.get("error_message"),
    )
    return jsonify(res), (200 if res.get("success") else 400)
