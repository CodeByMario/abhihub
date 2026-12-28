"""Entitlements store for paid document ownership."""

from datetime import datetime, timezone
import logging

from methods.supabase_helper import init_supabase_admin, init_supabase


def _client():
    return init_supabase_admin() or init_supabase()


def grant_entitlement(user_id: str, document_id: str, order_id: str = None) -> bool:
    """Grant or restore a user's entitlement to a paid document."""
    if not user_id or not document_id:
        return False
    client = _client()
    if not client:
        return False
    try:
        client.table('entitlements').upsert({
            'user_id': str(user_id),
            'document_id': str(document_id),
            'order_id': order_id,
            'revoked_at': None,
        }, on_conflict='user_id,document_id').execute()
        return True
    except Exception as exc:
        logging.warning("[Entitlements] grant failed (%s)", type(exc).__name__)
        return False


def revoke_entitlement(user_id: str, document_id: str) -> bool:
    """Revoke a user's entitlement (e.g. on refund)."""
    if not user_id or not document_id:
        return False
    client = _client()
    if not client:
        return False
    try:
        client.table('entitlements').update({
            'revoked_at': datetime.now(timezone.utc).isoformat(),
        }).eq('user_id', str(user_id)).eq('document_id', str(document_id)).execute()
        return True
    except Exception as exc:
        logging.warning("[Entitlements] revoke failed (%s)", type(exc).__name__)
        return False


def has_entitlement(user_id: str, document_id: str) -> bool:
    """Return True if user holds an active (unrevoked) entitlement for document_id."""
    if not user_id or not document_id:
        return False
    client = _client()
    if not client:
        return False
    try:
        res = (
            client.table('entitlements')
            .select('document_id')
            .eq('user_id', str(user_id))
            .eq('document_id', str(document_id))
            .is_('revoked_at', 'null')
            .limit(1)
            .execute()
        )
        return bool(res.data)
    except Exception:
        return False


def get_owned_document_ids(user_id: str) -> set:
    """Return set of document IDs actively owned by user_id."""
    if not user_id:
        return set()
    client = _client()
    if not client:
        return set()
    try:
        res = (
            client.table('entitlements')
            .select('document_id')
            .eq('user_id', str(user_id))
            .is_('revoked_at', 'null')
            .execute()
        )
        return {str(r['document_id']) for r in (res.data or []) if r.get('document_id')}
    except Exception:
        return set()
