"""
routes/premium.py — /premium page + payment API
Endpoints:
  GET  /premium                  — pricing page
  GET  /premium/success          — post-payment success page
  POST /api/premium/order        — create Razorpay order (server-side price)
  POST /api/premium/verify       — verify HMAC + activate subscription
  POST /api/premium/webhook      — Razorpay webhook (idempotent activation)
  GET  /api/premium/status       — poll subscription status
"""
import os
import json
import logging
import time
import secrets
from datetime import datetime, timezone

from flask import (
    Blueprint, render_template, session, request,
    redirect, url_for, jsonify
)
from routes.auth import auth_required

premium_bp = Blueprint("premium", __name__)
logger = logging.getLogger("premium")


# ── Page routes ───────────────────────────────────────────────────────────────

@premium_bp.route("/premium")
def premium_page():
    from services.plans import plans_json, get_user_plan
    user = session.get("user", {})
    user_id = user.get("uid") or user.get("id")

    plan = get_user_plan(user_id) if user_id else {"tier": "free", "status": "free", "is_active": False}
    if plan.get("is_active") and plan.get("ends_at"):
        try:
            ends_dt = datetime.fromisoformat(str(plan["ends_at"]).replace("Z", "+00:00"))
            plan["days_left"] = max(0, (ends_dt.date() - datetime.now(timezone.utc).date()).days)
        except Exception:
            plan["days_left"] = None
    config = plans_json()

    # Pre-select plan from query params (e.g. from upgrade popup)
    preselect_months = request.args.get("months", type=int)
    preselect_tier   = request.args.get("plan", "premium")
    src              = request.args.get("src", "")

    user_name = (user.get("name") or user.get("display_name") or "").strip()
    user_email = (user.get("email") or "").strip()
    user_phone = ""
    if user_id:
        try:
            from methods.supabase_helper import init_supabase_admin, init_supabase
            client = init_supabase_admin() or init_supabase()
            if client:
                p_res = client.table("profiles").select("full_name, email, phone_number").eq("id", str(user_id)).limit(1).execute()
                if p_res.data:
                    prof = p_res.data[0]
                    user_name = (prof.get("full_name") or user_name).strip()
                    user_email = (prof.get("email") or user_email).strip()
                    user_phone = (prof.get("phone_number") or "").strip()
        except Exception:
            pass

    return render_template(
        "premium.html",
        plan_config=config,
        plan_config_json=json.dumps(config),
        user_plan=plan,
        is_premium=plan.get("is_active", False),
        is_logged_in=bool(user_id),
        user_name=user_name,
        user_email=user_email,
        user_phone=user_phone,
        preselect_months=preselect_months,
        preselect_tier=preselect_tier,
        src=src,
        seo_title="AbhiHub Premium — Unlimited Study Access",
        seo_description="Skip the queue, unlock every note and PYQ, and study without limits. Plans from ₹19.",
        disable_ads=True,
        hide_popups=True,
    )


@premium_bp.route("/premium/success")
@auth_required
def premium_success():
    order_id = request.args.get("order_id", "").strip()
    return render_template(
        "premium_success.html",
        order_id=order_id,
        disable_ads=True,
        hide_popups=True,
    )


# ── API: create order ─────────────────────────────────────────────────────────

@premium_bp.route("/api/premium/order", methods=["POST"])
@auth_required
def create_premium_order():
    from services.plans import sale_price, MONTH_DAYS, VALID_TIERS
    from methods.razorpay_service import create_order

    user    = session.get("user", {})
    user_id = (user.get("uid") or user.get("id") or "").strip()
    data    = request.get_json(silent=True) or {}

    tier   = str(data.get("tier", "premium")).strip().lower()
    months = int(data.get("months", 0))
    email  = str(data.get("email", user.get("email", ""))).strip()

    # Server-side validation — never trust client price
    if tier not in VALID_TIERS:
        return jsonify({"success": False, "error": "Ultra is coming soon and cannot be purchased yet."}), 400

    price = sale_price(tier, months)
    if price is None:
        return jsonify({"success": False, "error": "This plan is not available right now."}), 400

    if not email:
        return jsonify({"success": False, "error": "Email is required."}), 400

    receipt_id = f"PRM_{int(time.time())}_{secrets.token_hex(2).upper()}"[:40]

    try:
        order = create_order(
            amount_inr=float(price),
            receipt_id=receipt_id,
            notes={
                "user_id": user_id,
                "tier":    tier,
                "months":  str(months),
                "email":   email,
                "purpose": f"premium_{tier}_{months}m",
            },
        )
    except ValueError as exc:
        logger.error("[premium] order creation failed: %s", exc)
        return jsonify({"success": False, "error": str(exc)}), 503
    except Exception as exc:
        logger.error("[premium] order creation error (%s)", type(exc).__name__)
        return jsonify({"success": False, "error": "Payment provider unavailable."}), 503

    # Persist order record
    try:
        from methods.supabase_helper import init_supabase_admin, init_supabase
        client = init_supabase_admin() or init_supabase()
        if client:
            client.schema("abhihub").table("payment_orders").insert({
                "user_id":         user_id,
                "tier":            tier,
                "months":          months,
                "amount_paise":    order["amount"],
                "email":           email,
                "gateway_order_id": order["id"],
                "status":          "created",
            }).execute()
    except Exception as exc:
        logger.warning("[premium] could not persist order (%s)", type(exc).__name__)

    user_name  = (user.get("name") or user.get("display_name") or "").strip()
    user_phone = ""
    try:
        from methods.supabase_helper import init_supabase_admin, init_supabase
        c = init_supabase_admin() or init_supabase()
        if c:
            p = c.table("profiles").select("phone_number, full_name").eq("id", user_id).limit(1).execute()
            if p.data:
                user_phone = p.data[0].get("phone_number") or ""
                user_name  = p.data[0].get("full_name") or user_name
    except Exception:
        pass

    return jsonify({
        "success":  True,
        "key_id":   os.getenv("RAZORPAY_KEY_ID", ""),
        "order_id": order["id"],
        "amount":   order["amount"],
        "currency": order.get("currency", "INR"),
        "app_name": os.getenv("APP_NAME", "AbhiHub"),
        "prefill":  {"name": user_name, "email": email, "contact": user_phone},
    })


# ── API: verify payment ───────────────────────────────────────────────────────

@premium_bp.route("/api/premium/verify", methods=["POST"])
@auth_required
def verify_premium_payment():
    from methods.razorpay_service import verify_payment_signature
    from services.plans import activate_subscription

    user    = session.get("user", {})
    user_id = (user.get("uid") or user.get("id") or "").strip()
    data    = request.get_json(silent=True) or {}

    rzp_order_id   = str(data.get("razorpay_order_id",  "")).strip()
    rzp_payment_id = str(data.get("razorpay_payment_id","")).strip()
    rzp_signature  = str(data.get("razorpay_signature", "")).strip()

    if not all([rzp_order_id, rzp_payment_id, rzp_signature]):
        return jsonify({"success": False, "error": "Missing payment fields."}), 400

    if not verify_payment_signature(rzp_order_id, rzp_payment_id, rzp_signature):
        logger.error("[premium] signature mismatch order=%s pay=%s", rzp_order_id, rzp_payment_id)
        return jsonify({"success": False, "error": "Signature verification failed."}), 400

    # Fetch order from DB to get tier/months (never trust client)
    tier, months = _fetch_order_meta(rzp_order_id, user_id)
    if not tier:
        return jsonify({"success": False, "error": "Order not found or does not belong to this user."}), 404

    # Mark order paid
    _mark_order_paid(rzp_order_id, rzp_payment_id)

    ok, status = activate_subscription(user_id, tier, months, rzp_payment_id, rzp_order_id)
    if not ok:
        logger.error("[premium] activation failed status=%s", status)
        return jsonify({
            "success": False,
            "error": "Payment received but activation is pending. Do not pay again.",
        }), 503

    # Update session
    if isinstance(session.get("user"), dict):
        session["user"]["is_premium"] = True
        session["user"]["tier"] = tier
        session.modified = True

    _send_receipt_email(user_id, tier, months, rzp_payment_id)

    return jsonify({
        "success":      True,
        "redirect_url": url_for("premium.premium_success", order_id=rzp_order_id),
    })


# ── API: webhook ──────────────────────────────────────────────────────────────

@premium_bp.route("/api/premium/webhook", methods=["POST"])
def premium_webhook():
    """
    Razorpay webhook — source of truth for activation.
    Handles: payment.captured, order.paid
    """
    from methods.razorpay_service import verify_webhook_signature
    from services.plans import activate_subscription

    payload_bytes = request.get_data()
    signature     = request.headers.get("X-Razorpay-Signature", "")

    if not verify_webhook_signature(payload_bytes.decode("utf-8"), signature):
        logger.warning("[premium/webhook] invalid signature")
        return jsonify({"success": False}), 400

    try:
        event = json.loads(payload_bytes)
    except Exception:
        return jsonify({"success": False}), 400

    event_type = event.get("event", "")
    if event_type not in ("payment.captured", "order.paid"):
        return jsonify({"success": True, "skipped": True}), 200

    try:
        payload = event.get("payload", {})
        payment = (payload.get("payment") or {}).get("entity", {})
        order   = (payload.get("order")   or {}).get("entity", {})

        rzp_payment_id = payment.get("id", "")
        rzp_order_id   = payment.get("order_id") or order.get("id", "")
        notes          = payment.get("notes") or order.get("notes") or {}

        user_id = str(notes.get("user_id", "")).strip()
        tier    = str(notes.get("tier", "premium")).strip()
        months  = int(notes.get("months", 1))

        if not user_id or not rzp_payment_id:
            logger.warning("[premium/webhook] missing user_id or payment_id")
            return jsonify({"success": False}), 400

        _mark_order_paid(rzp_order_id, rzp_payment_id)
        ok, status = activate_subscription(user_id, tier, months, rzp_payment_id, rzp_order_id)
        if not ok and status != "db_error":
            logger.info("[premium/webhook] idempotent skip status=%s", status)

        return jsonify({"success": True}), 200

    except Exception as exc:
        logger.error("[premium/webhook] processing error (%s)", type(exc).__name__)
        return jsonify({"success": False}), 500


# ── API: status poll ──────────────────────────────────────────────────────────

@premium_bp.route("/api/premium/status", methods=["GET"])
@auth_required
def premium_status():
    from services.plans import get_user_plan
    user    = session.get("user", {})
    user_id = user.get("uid") or user.get("id")
    plan    = get_user_plan(user_id)
    return jsonify({
        "success":   True,
        "is_active": plan["is_active"],
        "tier":      plan.get("tier", "free"),
        "ends_at":   plan.get("ends_at"),
    })


# ── Helpers ───────────────────────────────────────────────────────────────────

def _fetch_order_meta(gateway_order_id: str, user_id: str):
    """Return (tier, months) from abhihub.payment_orders, or (None, None)."""
    try:
        from methods.supabase_helper import init_supabase_admin, init_supabase
        client = init_supabase_admin() or init_supabase()
        if not client:
            return None, None
        res = client.schema("abhihub").table("payment_orders") \
            .select("tier, months, user_id") \
            .eq("gateway_order_id", gateway_order_id) \
            .limit(1).execute()
        if not res.data:
            return None, None
        row = res.data[0]
        if str(row.get("user_id")) != str(user_id):
            return None, None
        return row["tier"], int(row["months"])
    except Exception as exc:
        logger.warning("[premium] _fetch_order_meta failed (%s)", type(exc).__name__)
        return None, None


def _mark_order_paid(gateway_order_id: str, gateway_payment_id: str):
    try:
        from methods.supabase_helper import init_supabase_admin, init_supabase
        client = init_supabase_admin() or init_supabase()
        if client:
            client.schema("abhihub").table("payment_orders").update({
                "status":            "paid",
                "gateway_payment_id": gateway_payment_id,
            }).eq("gateway_order_id", gateway_order_id).execute()
    except Exception as exc:
        logger.warning("[premium] _mark_order_paid failed (%s)", type(exc).__name__)


def _send_receipt_email(user_id: str, tier: str, months: int, payment_id: str):
    """
    Send a receipt email using the project's existing email setup.
    Currently a stub — wire up to your email provider (e.g. Resend, SendGrid)
    by setting RECEIPT_EMAIL_ENABLED=true and implementing send_email() in
    methods/email_service.py.
    """
    if os.getenv("RECEIPT_EMAIL_ENABLED", "false").lower() not in ("1", "true", "yes"):
        return
    try:
        from methods.email_service import send_email  # type: ignore
        from methods.supabase_helper import init_supabase_admin, init_supabase
        client = init_supabase_admin() or init_supabase()
        email = ""
        if client:
            p = client.table("profiles").select("email, full_name").eq("id", user_id).limit(1).execute()
            if p.data:
                email = p.data[0].get("email", "")
        if email:
            send_email(
                to=email,
                subject=f"Your AbhiHub {tier.capitalize()} receipt",
                body=(
                    f"Thank you for upgrading to AbhiHub {tier.capitalize()}!\n"
                    f"Plan: {months} month(s)\n"
                    f"Payment ID: {payment_id}\n"
                    f"No auto-renew. Enjoy unlimited access."
                ),
            )
    except Exception as exc:
        logger.warning("[premium] receipt email failed (%s)", type(exc).__name__)
