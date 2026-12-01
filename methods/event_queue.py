"""
Lightweight Event-Driven Outbox & Queue Engine.
Uses existing Supabase/PostgreSQL (`event_outbox`) for durability, idempotency,
exponential-backoff retries, dead-letter handling, and batch reconciliation.
"""

import logging
import threading
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Dict, List, Optional

logger = logging.getLogger(__name__)

_HANDLERS: Dict[str, Callable[[Dict[str, Any]], Any]] = {}
_LOCK = threading.Lock()
_PROCESSED_KEYS: set = set()
_DEFAULT_HANDLERS_REGISTERED = False


def register_handler(event_type: str, handler: Callable[[Dict[str, Any]], Any]) -> None:
    """Register a consumer function for an event_type."""
    with _LOCK:
        _HANDLERS[event_type] = handler


def compute_backoff_seconds(attempts: int, base: int = 2, cap: int = 300) -> int:
    """Compute exponential backoff delay in seconds."""
    return min(cap, base ** max(1, attempts))


def _get_db(client=None):
    if client is not None:
        return client
    try:
        from methods.supabase_helper import init_supabase
        return init_supabase()
    except Exception:
        return None


def _ensure_default_handlers() -> None:
    """Lazily register domain event handlers to avoid circular imports."""
    global _DEFAULT_HANDLERS_REGISTERED
    if _DEFAULT_HANDLERS_REGISTERED:
        return
    with _LOCK:
        if _DEFAULT_HANDLERS_REGISTERED:
            return

        def _handle_doc_upsert(payload: Dict[str, Any]) -> bool:
            from methods.indexer import index_single_document
            ok = index_single_document(payload)
            try:
                from jobs.build_search_trie import mark_trie_dirty
                mark_trie_dirty()
            except Exception:
                pass
            try:
                from methods.search_api import invalidate_search_cache
                invalidate_search_cache()
            except Exception:
                pass
            if not ok:
                raise RuntimeError(f"Failed to index document {payload.get('file_id') or payload.get('id')}")
            return True

        def _handle_doc_delete(payload: Dict[str, Any]) -> bool:
            file_id = payload.get('file_id') or payload.get('id')
            db = _get_db()
            if db and file_id:
                db.table('search_documents').delete().eq('file_id', file_id).execute()
            try:
                from jobs.build_search_trie import mark_trie_dirty
                mark_trie_dirty()
            except Exception:
                pass
            try:
                from methods.search_api import invalidate_search_cache
                invalidate_search_cache()
            except Exception:
                pass
            return True

        def _handle_upload_completed(payload: Dict[str, Any]) -> bool:
            from methods.upload_notifier import handle_upload_completed_event
            return handle_upload_completed_event(payload)

        def _handle_notification_dispatch(payload: Dict[str, Any]) -> bool:
            from push_notifications import send_notification
            res = send_notification(
                payload['user_id'],
                payload['title'],
                payload['body'],
                payload.get('url', '/dashboard'),
                payload.get('icon', '/static/images/android-chrome-192x192.png'),
                payload.get('tag', 'abhihub-event'),
                category=payload.get('category', 'general'),
            )
            if isinstance(res, dict) and not res.get('success', True):
                raise RuntimeError(res.get('error', 'Notification dispatch failed'))
            return True

        def _handle_trie_rebuild(payload: Dict[str, Any]) -> bool:
            from jobs.build_search_trie import rebuild_trie_if_dirty
            rebuild_trie_if_dirty(force=bool(payload.get('force', False)))
            return True

        _HANDLERS.setdefault('document.created', _handle_doc_upsert)
        _HANDLERS.setdefault('document.updated', _handle_doc_upsert)
        _HANDLERS.setdefault('document.deleted', _handle_doc_delete)
        _HANDLERS.setdefault('upload.completed', _handle_upload_completed)
        _HANDLERS.setdefault('notification.dispatch', _handle_notification_dispatch)
        _HANDLERS.setdefault('search_trie.rebuild', _handle_trie_rebuild)
        _DEFAULT_HANDLERS_REGISTERED = True


def emit_event(
    event_type: str,
    payload: Optional[Dict[str, Any]] = None,
    idempotency_key: Optional[str] = None,
    event_id: Optional[str] = None,
    dispatch_async: bool = True,
    client=None,
    max_attempts: int = 5,
) -> Dict[str, Any]:
    """
    Persist an event to `event_outbox` (transactional outbox pattern) and dispatch immediately.
    Prevents duplicate processing via `idempotency_key`.
    """
    _ensure_default_handlers()
    payload = dict(payload or {})
    eid = event_id or str(uuid.uuid4())
    ikey = idempotency_key or f"{event_type}:{payload.get('file_id') or payload.get('id') or eid}"
    now_iso = datetime.now(timezone.utc).isoformat()

    record = {
        'event_id': eid,
        'idempotency_key': ikey,
        'event_type': event_type,
        'payload': payload,
        'status': 'pending',
        'attempts': 0,
        'max_attempts': max_attempts,
        'next_retry_at': now_iso,
        'created_at': now_iso,
        'updated_at': now_iso,
    }

    db = _get_db(client)
    persisted = False
    if db is not None:
        try:
            existing = (
                db.table('event_outbox')
                .select('event_id, status')
                .eq('idempotency_key', ikey)
                .limit(1)
                .execute()
            )
            if existing.data:
                return {
                    'queued': True,
                    'duplicate': True,
                    'event_id': existing.data[0].get('event_id', eid),
                    'idempotency_key': ikey,
                }
            db.table('event_outbox').insert(record).execute()
            persisted = True
        except Exception as e:
            msg = str(e).lower()
            if 'duplicate' in msg or 'unique' in msg or '23505' in msg:
                return {'queued': True, 'duplicate': True, 'event_id': eid, 'idempotency_key': ikey}
            logger.debug(f"[EVENT_QUEUE] Outbox DB insert fallback ({type(e).__name__}): {e}")

    if not persisted:
        with _LOCK:
            if ikey in _PROCESSED_KEYS:
                return {'queued': True, 'duplicate': True, 'event_id': eid, 'idempotency_key': ikey}

    if dispatch_async:
        t = threading.Thread(
            target=process_event_record,
            args=(record, client),
            daemon=True,
        )
        t.start()

    return {'queued': True, 'duplicate': False, 'event_id': eid, 'idempotency_key': ikey, 'persisted': persisted}


def process_event_record(record: Dict[str, Any], client=None) -> Dict[str, Any]:
    """
    Idempotently consume a single outbox event with retry + exponential backoff + dead-lettering.
    """
    _ensure_default_handlers()
    event_type = record.get('event_type')
    event_id = record.get('event_id')
    ikey = record.get('idempotency_key') or event_id
    payload = record.get('payload') or {}
    attempts = int(record.get('attempts') or 0)
    max_attempts = int(record.get('max_attempts') or 5)
    current_status = record.get('status') or 'pending'

    if current_status in ('completed', 'dead_letter'):
        return {'status': current_status, 'skipped': True, 'event_id': event_id}

    with _LOCK:
        if ikey in _PROCESSED_KEYS:
            return {'status': 'completed', 'skipped': True, 'event_id': event_id}

    handler = _HANDLERS.get(event_type)
    if handler is None:
        logger.warning(f"[EVENT_QUEUE] No handler registered for {event_type}")
        return {'status': 'failed', 'error': f'Unknown event_type: {event_type}', 'event_id': event_id}

    db = _get_db(client)
    now = datetime.now(timezone.utc)
    now_iso = now.isoformat()

    # Claim row atomically in DB when persisted
    if db is not None and event_id:
        try:
            claim = (
                db.table('event_outbox')
                .update({'status': 'processing', 'updated_at': now_iso})
                .eq('event_id', event_id)
                .in_('status', ['pending', 'failed'])
                .execute()
            )
            if hasattr(claim, 'data') and claim.data is not None and len(claim.data) == 0:
                # Already claimed or completed by another worker
                return {'status': 'skipped', 'skipped': True, 'event_id': event_id}
        except Exception as e:
            logger.debug(f"[EVENT_QUEUE] Claim skipped ({type(e).__name__})")

    try:
        handler(payload)
        with _LOCK:
            _PROCESSED_KEYS.add(ikey)
            if len(_PROCESSED_KEYS) > 10000:
                _PROCESSED_KEYS.clear()

        if db is not None and event_id:
            try:
                db.table('event_outbox').update({
                    'status': 'completed',
                    'processed_at': datetime.now(timezone.utc).isoformat(),
                    'updated_at': datetime.now(timezone.utc).isoformat(),
                    'last_error': None,
                }).eq('event_id', event_id).execute()
            except Exception as e:
                logger.debug(f"[EVENT_QUEUE] Mark completed failed ({type(e).__name__})")

        return {'status': 'completed', 'event_id': event_id}

    except Exception as exc:
        attempts += 1
        err_msg = str(exc)[:500]
        is_dead = attempts >= max_attempts
        next_status = 'dead_letter' if is_dead else 'failed'
        delay_sec = compute_backoff_seconds(attempts)
        next_retry = (datetime.now(timezone.utc) + timedelta(seconds=delay_sec)).isoformat()

        if db is not None and event_id:
            try:
                db.table('event_outbox').update({
                    'status': next_status,
                    'attempts': attempts,
                    'next_retry_at': next_retry,
                    'last_error': err_msg,
                    'updated_at': datetime.now(timezone.utc).isoformat(),
                }).eq('event_id', event_id).execute()
            except Exception as db_err:
                logger.error(f"[EVENT_QUEUE] Failed to persist retry state: {db_err}")

        logger.warning(f"[EVENT_QUEUE] Event {event_type} ({event_id}) -> {next_status} (attempt {attempts}/{max_attempts}): {err_msg}")
        return {'status': next_status, 'attempts': attempts, 'next_retry_at': next_retry, 'error': err_msg, 'event_id': event_id}


def consume_outbox_batch(limit: int = 50, client=None) -> Dict[str, int]:
    """
    Batch-process due pending/failed events from `event_outbox`.
    Used for recovery after worker restarts or transient DB failures.
    """
    db = _get_db(client)
    stats = {'processed': 0, 'completed': 0, 'failed': 0, 'dead_letter': 0, 'skipped': 0}
    if db is None:
        return stats

    now_iso = datetime.now(timezone.utc).isoformat()
    try:
        res = (
            db.table('event_outbox')
            .select('*')
            .in_('status', ['pending', 'failed'])
            .lte('next_retry_at', now_iso)
            .order('created_at', desc=False)
            .limit(limit)
            .execute()
        )
        rows: List[Dict[str, Any]] = res.data or []
        for row in rows:
            stats['processed'] += 1
            out = process_event_record(row, client=db)
            st = out.get('status', 'failed')
            if out.get('skipped'):
                stats['skipped'] += 1
            elif st in stats:
                stats[st] += 1
        return stats
    except Exception as e:
        logger.debug(f"[EVENT_QUEUE] Batch consume skipped ({type(e).__name__}): {e}")
        return stats


def reset_in_memory_state() -> None:
    """Reset in-memory deduplication cache (for tests)."""
    with _LOCK:
        _PROCESSED_KEYS.clear()
