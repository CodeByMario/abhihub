"""
Safe Payment Transaction Store backed directly by Supabase credit_transactions.
Zero local JSON storage dependency.
"""

import os
import re
import logging
from datetime import datetime, timezone
from typing import Dict, Any, List

UUID_REGEX = re.compile(r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$', re.I)

def _get_supabase():
    try:
        from methods.supabase_helper import init_supabase_admin, init_supabase
        client = init_supabase_admin() or init_supabase()
        if client:
            return client
    except Exception:
        pass
    try:
        from data.db import get_client
        return get_client()
    except Exception:
        return None


def _clean_payload(order_id: str, record: Dict[str, Any]) -> Dict[str, Any]:
    valid_cols = {
        'user_id', 'order_id', 'amount', 'utr', 'status',
        'client_ip', 'user_agent', 'admin_notes', 'created_at',
        'updated_at', 'payment_id', 'rzp_sig_hash', 'captured_at',
        'refunded_at', 'refund_reason', 'refunded_by',
        'admin_verified_by', 'verified_at', 'rejection_reason'
    }
    payload = {k: v for k, v in record.items() if k in valid_cols and v is not None}
    payload['order_id'] = str(order_id)
    now_iso = datetime.now(timezone.utc).isoformat()
    payload['updated_at'] = now_iso
    if 'created_at' not in payload:
        payload['created_at'] = now_iso

    raw_user_id = payload.get('user_id')
    if raw_user_id and not UUID_REGEX.match(str(raw_user_id).strip()):
        admin_notes = payload.get('admin_notes') or ''
        payload['admin_notes'] = f"{admin_notes};guest_user_id={raw_user_id}".strip(';')
        payload['user_id'] = None

    if 'amount' in payload:
        try:
            payload['amount'] = float(payload['amount'])
        except (ValueError, TypeError):
            payload['amount'] = 0.0

    return payload


def save_transaction_record(order_id: str, record: Dict[str, Any]):
    """Persists transaction directly to Supabase credit_transactions table."""
    if not order_id:
        return

    supabase = _get_supabase()
    if not supabase:
        logging.error("[save_transaction_record] No Supabase client available to save transaction %s", order_id)
        return

    payload = _clean_payload(order_id, record)

    try:
        check = supabase.table('credit_transactions').select('id, admin_notes').eq('order_id', order_id).limit(1).execute()
        if check.data:
            existing = check.data[0]
            if existing.get('admin_notes') and payload.get('admin_notes'):
                prev_parts = set(existing['admin_notes'].split(';'))
                new_parts = payload['admin_notes'].split(';')
                merged_notes = existing['admin_notes'] + ';' + ';'.join(p for p in new_parts if p not in prev_parts)
                payload['admin_notes'] = merged_notes.strip(';')
            supabase.table('credit_transactions').update(payload).eq('order_id', order_id).execute()
        else:
            try:
                supabase.table('credit_transactions').insert(payload).execute()
            except Exception as fk_err:
                if 'foreign key' in str(fk_err).lower() or '23503' in str(fk_err):
                    raw_uid = payload.pop('user_id', None)
                    admin_notes = payload.get('admin_notes') or ''
                    payload['admin_notes'] = f"{admin_notes};unlinked_user_id={raw_uid}".strip(';')
                    supabase.table('credit_transactions').insert(payload).execute()
                else:
                    raise fk_err
    except Exception as e:
        logging.error("[save_transaction_record] Supabase save error for %s: %s", order_id, e)


def get_transaction_record(order_id: str) -> Dict[str, Any]:
    """Retrieves transaction record by order_id from Supabase."""
    if not order_id:
        return {}
    supabase = _get_supabase()
    if not supabase:
        return {}
    try:
        res = supabase.table('credit_transactions').select('*').eq('order_id', order_id).limit(1).execute()
        if res.data:
            return res.data[0]
    except Exception as e:
        logging.warning("[get_transaction_record] Query error for %s: %s", order_id, e)
    return {}


def is_order_completed(order_id: str) -> bool:
    """Checks if order was already completed/verified (idempotency check)."""
    rec = get_transaction_record(order_id)
    return rec.get('status') in ['completed', 'verified']


def get_user_transactions(user_id: str = '', limit: int = 50) -> List[Dict[str, Any]]:
    """Returns sorted list of recent transactions for a given user from Supabase."""
    supabase = _get_supabase()
    if not supabase:
        return []
    try:
        query = supabase.table('credit_transactions').select('*')
        if user_id and UUID_REGEX.match(str(user_id).strip()):
            query = query.eq('user_id', user_id)
        res = query.order('created_at', desc=True).limit(limit).execute()
        return res.data or []
    except Exception as e:
        logging.warning("[get_user_transactions] Query error: %s", e)
        return []
