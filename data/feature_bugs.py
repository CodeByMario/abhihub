"""JSON-backed store for user-submitted feature bug reports & public open-source bug list."""

import json
import os
import threading
import uuid
from datetime import datetime, timezone

_LOCK = threading.Lock()
_STORE_PATH = os.path.join(os.path.dirname(__file__), 'feature_bugs.json')
VALID_STATUSES = ('pending', 'published', 'fixed', 'rejected')
OPEN_SOURCE_REPO_URL = 'https://github.com/AbhiHub-Edu/AbhiHub'


def _read_all():
    if not os.path.exists(_STORE_PATH):
        return []
    try:
        with open(_STORE_PATH, 'r', encoding='utf-8') as f:
            data = json.load(f)
            return data if isinstance(data, list) else []
    except Exception:
        return []


def _write_all(rows):
    with open(_STORE_PATH, 'w', encoding='utf-8') as f:
        json.dump(rows, f, indent=2, ensure_ascii=False)


def list_feature_bugs(published_only=False, feature_slug=None):
    with _LOCK:
        rows = _read_all()
    if published_only:
        rows = [r for r in rows if r.get('status') in ('published', 'fixed')]
    if feature_slug:
        rows = [r for r in rows if r.get('feature_slug') == feature_slug]
    rows.sort(key=lambda r: r.get('created_at', ''), reverse=True)
    return rows


def create_feature_bug(feature_slug, feature_title, title, description, error_details='', reporter='Guest'):
    bug = {
        'id': f"BUG-{uuid.uuid4().hex[:8].upper()}",
        'feature_slug': (feature_slug or 'general').strip()[:80],
        'feature_title': (feature_title or 'General').strip()[:120],
        'title': (title or '').strip()[:160],
        'description': (description or '').strip()[:1500],
        'error_details': (error_details or '').strip()[:1500],
        'reporter': (reporter or 'Guest').strip()[:80],
        'status': 'pending',
        'created_at': datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC'),
    }
    with _LOCK:
        rows = _read_all()
        rows.append(bug)
        _write_all(rows)
    return bug


def update_feature_bug_status(bug_id, status):
    if status not in VALID_STATUSES:
        return False, 'Invalid bug status'
    with _LOCK:
        rows = _read_all()
        for r in rows:
            if r.get('id') == bug_id:
                r['status'] = status
                r['updated_at'] = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
                _write_all(rows)
                return True, f'Bug {bug_id} marked as {status}.'
    return False, 'Bug report not found'
