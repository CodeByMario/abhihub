"""
AbhiHub Webhooks Blueprint.
Handles third-party provider server callbacks and webhooks:
- Cloudinary async upload & post-processing webhook
- PhonePe payment server-to-server webhook & user redirect callback
"""
import os
import logging
from datetime import datetime, timezone
from urllib.parse import urlparse

from flask import (
    Blueprint,
    request,
    jsonify,
    redirect,
    session,
)

webhooks_bp = Blueprint('webhooks', __name__)


# ─── Cloudinary Webhook Helpers & Route ──────────────────────────────────────

def _is_safe_storage_url(url_str: str) -> bool:
    """Validate that a URL is HTTPS and points strictly to trusted media storage CDNs."""
    if not url_str or not isinstance(url_str, str):
        return False
    try:
        parsed = urlparse(url_str)
        return parsed.scheme == 'https' and parsed.hostname in {
            'res.cloudinary.com',
            'storage.googleapis.com',
            'firebasestorage.googleapis.com',
            'abhi-hub.appspot.com',
            'abhihub-b94f6.appspot.com',
            'abhihub-b94f6.firebasestorage.app'
        }
    except Exception:
        return False


def _async_compress_and_update(public_id, secure_url, resource_type, filename):
    """Background worker task: downloads uploaded file, applies compression, and updates storage."""
    try:
        if not _is_safe_storage_url(secure_url):
            rejected_host = urlparse(secure_url).hostname if isinstance(secure_url, str) else None
            logging.warning(
                "[SECURITY] Refusing to fetch unsafe/non-whitelisted storage URL (host=%s)",
                rejected_host or "unknown",
            )
            return

        import requests
        from methods.cloudinary_upload import compress_image, compress_pdf, upload_file_to_cloudinary
        from methods.safe_fetch import safe_get
        resp = safe_get(secure_url, timeout=30)
        if resp.status_code != 200:
            return
        
        file_bytes = resp.content
        ext = filename.rsplit('.', 1)[-1].lower() if '.' in filename else ''
        
        compressed_bytes = file_bytes
        if resource_type == 'image':
            compressed_bytes = compress_image(file_bytes, format='JPEG', quality=80)
        elif ext == 'pdf':
            compressed_bytes = compress_pdf(file_bytes)
            
        if len(compressed_bytes) < len(file_bytes):
            import io
            upload_file_to_cloudinary(
                io.BytesIO(compressed_bytes),
                filename,
                user_id="async_worker",
                folder="uploads",
                compress=False
            )
            logging.info(f"✓ Async background compression complete for {public_id}: {len(file_bytes)} ➔ {len(compressed_bytes)} bytes")
    except Exception as e:
        logging.error(
            "Async post-upload worker failed (error_type=%s)",
            type(e).__name__,
        )


@webhooks_bp.route('/api/webhooks/cloudinary-upload', methods=['POST'])
def webhook_cloudinary_upload():
    """Webhook triggered on storage upload completion to run async background compression."""
    webhook_secret = os.getenv('CLOUDINARY_WEBHOOK_SECRET')
    if not webhook_secret:
        logging.error("[SECURITY] CLOUDINARY_WEBHOOK_SECRET is not configured")
        return jsonify({'success': False, 'message': 'Webhook authentication not configured'}), 503

    import hmac
    auth_hdr = request.headers.get('X-Webhook-Secret') or request.headers.get('Authorization', '')
    token_sent = auth_hdr.replace('Bearer ', '').strip()
    if not hmac.compare_digest(token_sent, webhook_secret.strip()):
        return jsonify({'success': False, 'message': 'Unauthorized webhook call'}), 401

    data = request.get_json(silent=True) or request.form.to_dict()
    public_id = data.get('public_id')
    secure_url = data.get('secure_url') or data.get('url')
    resource_type = data.get('resource_type', 'raw')
    filename = data.get('original_filename') or f"{public_id}.pdf"
    
    if not public_id or not secure_url:
        return jsonify({'success': False, 'message': 'Missing upload payload'}), 400
        
    if not _is_safe_storage_url(secure_url):
        return jsonify({'success': False, 'message': 'Invalid storage URL'}), 400

    from methods.event_queue import register_handler, emit_event
    register_handler(
        'cloudinary.compress',
        lambda p: _async_compress_and_update(
            p['public_id'], p['secure_url'], p.get('resource_type', 'raw'), p.get('filename', '')
        ),
    )
    res = emit_event(
        'cloudinary.compress',
        {
            'public_id': public_id,
            'secure_url': secure_url,
            'resource_type': resource_type,
            'filename': filename,
        },
        idempotency_key=f"cloudinary.compress:{public_id}",
    )

    return jsonify({'success': True, 'message': 'Async compression queued', 'event_id': res.get('event_id'), 'duplicate': res.get('duplicate', False)}), 200


# ─── Razorpay & Order Fulfillment ──────────────────────────────────────────

def fulfill_order_transaction(order_id: str, verified_amount: float, doc_id: str = '', user_id: str = '', source: str = 'razorpay'):
    """
    Secure & Idempotent Order Fulfillment:
    1. Checks if transaction was already completed (prevents replay attacks & duplicate wallet credit).
    2. Persists transaction to safe local store + Supabase sync.
    3. Credits creator wallet via `credit_creator_for_purchase` (guaranteed once).
    4. Records Tea Supporter on public wall if community contribution.
    5. Unlocks doc_id in session if running in request context.
    """
    from data.transactions import save_transaction_record, is_order_completed, get_transaction_record

    is_already_completed = is_order_completed(order_id)
    rec = get_transaction_record(order_id)
    admin_notes_prev = rec.get('admin_notes', '')
    saved_user_id = rec.get('user_id', '')

    eff_uid = user_id or saved_user_id or (session.get('user', {}).get('uid') if session else None) or (session.get('user', {}).get('id') if session else None)

    try:
        client_ip = request.headers.get('X-Forwarded-For', request.remote_addr or '').split(',')[0].strip()
        user_agent = request.headers.get('User-Agent', '')[:255]
    except Exception:
        client_ip = ''
        user_agent = 'Razorpay Webhook'


    save_transaction_record(order_id, {
        'user_id': eff_uid or None,
        'amount': verified_amount,
        'status': 'completed',
        'utr': order_id,
        'client_ip': client_ip,
        'user_agent': user_agent,
        'admin_notes': f"{admin_notes_prev};verified_via={source}".strip(';')
    })

    is_credits = 'Credits-' in admin_notes_prev or 'pack=' in admin_notes_prev or 'credits' in admin_notes_prev.lower()
    is_extension_license = any(
        part.startswith('extension_plan=')
        for part in admin_notes_prev.split(';')
    )
    is_premium_plan = any(
        part.startswith('plan_id=')
        for part in admin_notes_prev.split(';')
    )
    if is_credits:
        if not is_already_completed:
            pack_size = 0
            for part in admin_notes_prev.split(';'):
                if part.startswith('pack='):
                    try: pack_size = int(part.replace('pack=', '').strip())
                    except: pass
                elif part.startswith('purpose=Credits-'):
                    try: pack_size = int(part.replace('purpose=Credits-', '').split('-')[0].strip())
                    except: pass
            if pack_size <= 0:
                pack_size = int(verified_amount / 2) if verified_amount > 0 else 50

            if eff_uid:
                try:
                    from methods.payment_engine import engine
                    from cache_manager import get_cache
                    if not engine.credit_views(
                        eff_uid,
                        pack_size,
                        reason='pack_purchase',
                        source='razorpay',
                        ref_id=order_id
                    ):
                        raise RuntimeError("View credits could not be persisted")
                    new_q = engine.get_view_balance(eff_uid)
                    if session:
                        session['paper_quota'] = {'credits': new_q, 'total_views': 0}
                        session.modified = True
                    cache = get_cache()
                    if cache and hasattr(cache, 'l1'):
                        cache.l1.delete(f"user:quota:{eff_uid}")
                    logging.info("[PHONEPE] Credit pack applied")
                except Exception as cred_err:
                    logging.error(
                        "[PHONEPE] Error applying credit pack (error_type=%s)",
                        type(cred_err).__name__,
                    )
    elif not doc_id and not is_credits and not is_extension_license and not is_premium_plan:
        try:
            from data.tea_supporters import add_tea_supporter
            s_name = ''
            s_msg = ''
            for part in admin_notes_prev.split(';'):
                if part.startswith('name='):
                    s_name = part.replace('name=', '').strip()
                elif part.startswith('msg='):
                    s_msg = part.replace('msg=', '').strip()

            if not s_name and session and 'user' in session:
                s_name = session.get('user', {}).get('name', '')

            add_tea_supporter(order_id, s_name or 'Generous Friend', verified_amount, s_msg, user_id=eff_uid)
        except Exception as e:
            logging.warning("[_fulfill_phonepe_transaction] Tea supporter recording failed (error_type=%s)", type(e).__name__)

    if doc_id and not is_already_completed:
        try:
            from methods.payment_engine import engine
            engine.credit_creator(order_id, doc_id, verified_amount, customer_id=eff_uid)
        except Exception as e:
            logging.error("[_fulfill_phonepe_transaction] Creator credit failed (error_type=%s)", type(e).__name__)

    return True



@webhooks_bp.route('/api/payments/webhook', methods=['POST'])
@webhooks_bp.route('/api/webhooks/razorpay', methods=['POST'])
def razorpay_webhook():
    """Webhook callback endpoint for Razorpay server-to-server notifications."""
    from methods.payment_plans import verify_razorpay_signature, fulfill_premium_subscription
    from data.transactions import get_transaction_record, save_transaction_record

    signature = request.headers.get('X-Razorpay-Signature', '')
    raw_payload_bytes = request.get_data()

    if not verify_razorpay_signature(raw_payload_bytes, signature):
        logging.warning('[RZP WEBHOOK] Invalid signature — rejected')
        return jsonify({'error': 'Invalid signature'}), 400

    payload = request.get_json(silent=True) or {}
    event = payload.get('event')
    payment_entity = payload.get('payload', {}).get('payment', {}).get('entity', {})
    order_id = payment_entity.get('order_id')
    payment_id = payment_entity.get('id')

    if event == 'payment.captured' and payment_id:
        amount = (payment_entity.get('amount') or 0) / 100.0
        notes = payment_entity.get('notes') or {}
        plan_id = notes.get('plan_id') or ''
        premium_tier = str(notes.get('premium_tier') or '').strip().lower()
        try:
            premium_months = int(notes.get('premium_months') or 0)
        except (TypeError, ValueError):
            premium_months = 0
        extension_plan = notes.get('extension_plan', '')
        user_id = notes.get('user_id')

        rec = get_transaction_record(order_id) if order_id else {}
        if not plan_id:
            for part in str(rec.get('admin_notes', '')).split(';'):
                if part.startswith('plan_id='):
                    plan_id = part.split('=', 1)[1].strip()
        if not extension_plan:
            for part in str(rec.get('admin_notes', '')).split(';'):
                if part.startswith('extension_plan='):
                    extension_plan = part.split('=', 1)[1].strip()
        if not user_id:
            user_id = rec.get('user_id', '')

        if not premium_tier or not premium_months:
            for part in str(rec.get('admin_notes', '')).split(';'):
                if part.startswith('premium_tier='):
                    premium_tier = part.split('=', 1)[1].strip().lower()
                elif part.startswith('premium_months='):
                    try:
                        premium_months = int(part.split('=', 1)[1].strip())
                    except ValueError:
                        premium_months = 0

        if premium_tier and premium_months and not extension_plan:
            from services.plans import activate_subscription
            if not user_id:
                return jsonify({'error': 'Premium payment user is unavailable'}), 500
            fulfilled, fulfillment_status = activate_subscription(
                user_id, premium_tier, premium_months, payment_id, order_id,
            )
            if not fulfilled:
                logging.error('[RZP WEBHOOK] Premium term fulfillment pending (status=%s)', fulfillment_status)
                return jsonify({'error': 'Premium fulfillment pending'}), 500

        if plan_id and not extension_plan:
            if not user_id:
                logging.error("[RZP WEBHOOK] Premium payment has no associated user")
                return jsonify({'error': 'Premium payment user is unavailable'}), 500
            fulfilled, fulfillment_status = fulfill_premium_subscription(
                payment_id=payment_id,
                user_id=user_id,
                plan_id=plan_id,
                order_id=order_id,
            )
            if not fulfilled:
                logging.error(
                    "[RZP WEBHOOK] Premium fulfillment pending (status=%s)",
                    fulfillment_status,
                )
                return jsonify({'error': 'Premium fulfillment pending'}), 500

        # Legacy doc-purchase fulfillment fallback
        doc_id = rec.get('doc_id', '')
        if not doc_id:
            admin_notes = rec.get('admin_notes', '')
            for part in admin_notes.split(';'):
                if part.startswith('doc_id='):
                    doc_id = part.replace('doc_id=', '').strip()
        if order_id:
            fulfill_order_transaction(order_id, amount, doc_id=doc_id, user_id=user_id, source="razorpay_webhook")
            save_transaction_record(order_id, {
                'payment_id': payment_id,
                'captured_at': datetime.now(timezone.utc).isoformat(),
            })
        if extension_plan and user_id:
            from methods.extension_licenses import create_extension_license
            create_extension_license(payment_id, user_id, extension_plan, amount)
        logging.info(f'[RZP WEBHOOK] Captured order: {order_id} (pay_id={payment_id}, plan={plan_id})')

    elif event == 'payment.failed' and order_id:
        save_transaction_record(order_id, {
            'status': 'failed',
            'admin_notes': f"failed_payment_id={payment_id}"
        })
        logging.info(f'[RZP WEBHOOK] Payment failed for order: {order_id}')

    return jsonify({'status': 'ok'}), 200
