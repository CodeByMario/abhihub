"""Paid file recommender: candidate filtering, scoring, caching, and events."""

from datetime import datetime, timedelta, timezone
import logging
import zlib

from data.entitlements import get_owned_document_ids
from data.pricing import extract_document_pricing
from methods.payment_plans import is_user_premium
from methods.supabase_helper import init_supabase_admin, init_supabase

VALID_EVENTS = {'shown', 'clicked', 'previewed', 'purchased', 'dismissed'}


def _client():
    return init_supabase_admin() or init_supabase()


def is_in_paid_rec_rollout(user_id: str) -> bool:
    """Deterministic 90% rollout / 10% holdout by user_id."""
    return bool(user_id) and (zlib.crc32(str(user_id).encode()) % 10) < 9


def score_candidate(f: dict) -> float:
    """Score a candidate paid document in [0, 1] using exam, interest, quality, peer, freshness."""
    days = f.get('days_to_exam')
    exam = max(0.0, 1.0 - days / 45.0) if days is not None else 0.0
    quality = (f.get('purchases', 0) + 1) / (f.get('previews', 0) + 20)
    quality = min(1.0, quality / 0.15) * (1.0 - min(1.0, f.get('bad_rate', 0.0)))
    return (
        0.35 * exam
        + 0.25 * f.get('interest', 0.0)
        + 0.20 * quality
        + 0.10 * f.get('peer', 0.0)
        + 0.10 * f.get('freshness', 0.0)
    )


def _dismissed_doc_ids(client, user_id: str, days: int = 90) -> set:
    cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    try:
        res = (
            client.table('recommendation_events')
            .select('document_id')
            .eq('user_id', str(user_id))
            .eq('event', 'dismissed')
            .gte('created_at', cutoff)
            .execute()
        )
        return {str(r['document_id']) for r in (res.data or []) if r.get('document_id')}
    except Exception:
        return set()


def _exam_subject_days(user_id: str) -> dict:
    """Return {subject_id: (min_days_to_exam, subject_name)} for exams within 45 days."""
    try:
        from services.recommendation_service import get_exam_based_recommendations
        data = get_exam_based_recommendations(user_id=user_id)
        out = {}
        for ex in (data.get('exams') or []):
            sid = str(ex.get('subject_id') or '')
            days = ex.get('days_until_exam')
            if not sid or days is None or days < 0 or days > 45:
                continue
            name = (ex.get('subjects') or {}).get('name') or 'Subject'
            if sid not in out or days < out[sid][0]:
                out[sid] = (days, name)
        return out
    except Exception:
        return {}


def compute_paid_recommendations(user_id: str, limit: int = 6) -> list:
    """Compute, score, and persist top paid recommendations for user_id."""
    if not user_id:
        return []
    client = _client()
    if not client:
        return []

    try:
        p_res = (
            client.table('profiles')
            .select('id, college_id, department_id, semester, subscription_tier, subscription_expires_at')
            .eq('id', str(user_id))
            .limit(1)
            .execute()
        )
        profile = (p_res.data or [None])[0] or {}
    except Exception:
        profile = {}

    viewer_premium = is_user_premium(profile)[0] if profile else False
    user_college = str(profile.get('college_id') or '')
    owned = get_owned_document_ids(user_id)
    dismissed = _dismissed_doc_ids(client, user_id, days=90)
    exam_days = _exam_subject_days(user_id)
    now = datetime.now(timezone.utc)

    try:
        docs_res = (
            client.table('documents')
            .select('id, title, subject_id, college_id, department_id, uploader_id, is_paid, price, premium_free_access, view_count, file_type, document_category, exam_type, search_year, created_at, subjects(name, subject_code)')
            .eq('status', 'approved')
            .eq('is_paid', True)
            .gt('price', 0)
            .order('created_at', desc=True)
            .limit(200)
            .execute()
        )
        candidates = docs_res.data or []
    except Exception as exc:
        logging.warning("[PaidRecommender] candidate query failed (%s)", type(exc).__name__)
        return []

    scored = []
    for doc in candidates:
        doc_id = str(doc.get('id') or '')
        if not doc_id or doc_id in owned or doc_id in dismissed:
            continue
        if str(doc.get('uploader_id') or '') == str(user_id):
            continue
        pricing = extract_document_pricing(doc)
        price = float(pricing.get('price', 0) or 0)
        if not pricing.get('is_paid') or price <= 0:
            continue

        sid = str(doc.get('subject_id') or '')
        same_college = bool(user_college and str(doc.get('college_id') or '') == user_college)
        in_exam_subject = sid in exam_days
        if not (same_college or in_exam_subject):
            continue

        days_to_exam = exam_days[sid][0] if in_exam_subject else None
        subj_name = (doc.get('subjects') or {}).get('name') or (exam_days[sid][1] if in_exam_subject else 'this subject')

        # ponytail: freshness & baseline signals until purchase/preview aggregates are wired
        freshness = 0.5
        if doc.get('created_at'):
            try:
                created = datetime.fromisoformat(str(doc['created_at']).replace('Z', '+00:00'))
                age_days = max(0, (now - created).days)
                freshness = max(0.0, 1.0 - age_days / 365.0)
            except Exception:
                pass

        views = int(doc.get('view_count') or 0)
        s_val = score_candidate({
            'days_to_exam': days_to_exam,
            'interest': 0.0,
            'purchases': 0,
            'previews': views,
            'bad_rate': 0.0,
            'peer': 1.0 if same_college else 0.0,
            'freshness': freshness,
        })

        if days_to_exam is not None:
            reason = f"{subj_name} exam today" if days_to_exam == 0 else f"{subj_name} exam in {days_to_exam} days"
        else:
            reason = f"Popular in {subj_name}"

        subj_obj = doc.get('subjects') or {}
        cat = str(doc.get('document_category') or 'Notes').strip().capitalize()
        exam_t = str(doc.get('exam_type') or '').strip().upper()
        year_str = str(doc.get('search_year') or (str(doc.get('created_at') or '')[:4]))
        scored.append({
            'document_id': doc_id,
            'title': subj_name,
            'subject_id': sid,
            'subject': subj_name,
            'subject_code': subj_obj.get('subject_code') or '',
            'category': exam_t or cat,
            'file_type': (doc.get('file_type') or 'pdf').upper(),
            'year': year_str,
            'price': price,
            'included_in_plan': bool(viewer_premium and doc.get('premium_free_access')),
            'score': round(s_val, 4),
            'reason': reason,
        })

    scored.sort(key=lambda x: x['score'], reverse=True)

    # Cap at 2 files per subject, keep top `limit`
    picked, per_subj = [], {}
    for item in scored:
        key = item['subject_id'] or item['document_id']
        if per_subj.get(key, 0) >= 2:
            continue
        per_subj[key] = per_subj.get(key, 0) + 1
        picked.append(item)
        if len(picked) >= limit:
            break

    # Attach one free alternative per subject when available
    subj_ids = list({p['subject_id'] for p in picked if p.get('subject_id')})
    free_by_subj = {}
    if subj_ids:
        try:
            f_res = (
                client.table('documents')
                .select('id, title, subject_id')
                .eq('status', 'approved')
                .eq('is_paid', False)
                .in_('subject_id', subj_ids)
                .order('view_count', desc=True)
                .limit(50)
                .execute()
            )
            for fd in (f_res.data or []):
                fsid = str(fd.get('subject_id') or '')
                if fsid and fsid not in free_by_subj:
                    free_by_subj[fsid] = {'id': str(fd['id']), 'title': fd.get('title') or 'Free resource'}
        except Exception:
            pass
    for p in picked:
        p['free_alternative'] = free_by_subj.get(p.get('subject_id'))

    try:
        client.table('user_recommendations').delete().eq('user_id', str(user_id)).execute()
        if picked:
            client.table('user_recommendations').insert([
                {
                    'user_id': str(user_id),
                    'document_id': p['document_id'],
                    'score': p['score'],
                    'reason': p['reason'],
                }
                for p in picked
            ]).execute()
    except Exception:
        pass

    return picked


def get_paid_recommendations(user_id: str, limit: int = 3) -> list:
    """Return top `limit` paid recommendations for user_id (90/10 rollout)."""
    if not is_in_paid_rec_rollout(user_id):
        return []
    return compute_paid_recommendations(user_id, limit=max(1, min(limit, 6)))


def invalidate_user_recommendations(user_id: str) -> None:
    if not user_id:
        return
    client = _client()
    if not client:
        return
    try:
        client.table('user_recommendations').delete().eq('user_id', str(user_id)).execute()
    except Exception:
        pass


def record_recommendation_event(user_id: str, document_id: str, event: str, surface: str = 'home') -> bool:
    """Record a student interaction event on a paid recommendation."""
    if not user_id or not document_id or event not in VALID_EVENTS:
        return False
    client = _client()
    if not client:
        return False
    try:
        client.table('recommendation_events').insert({
            'user_id': str(user_id),
            'document_id': str(document_id),
            'event': event,
            'surface': str(surface or 'home')[:40],
        }).execute()
        return True
    except Exception as exc:
        logging.warning("[PaidRecommender] event insert failed (%s)", type(exc).__name__)
        return False


def recompute_active_users_paid_recommendations(days: int = 30) -> int:
    """Nightly job: recompute paid picks for students active in the last `days` days."""
    client = _client()
    if not client:
        return 0
    cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    try:
        res = (
            client.table('profiles')
            .select('id')
            .gte('updated_at', cutoff)
            .limit(500)
            .execute()
        )
        count = 0
        for row in (res.data or []):
            uid = row.get('id')
            if uid:
                compute_paid_recommendations(str(uid), limit=6)
                count += 1
        return count
    except Exception as exc:
        logging.warning("[PaidRecommender] nightly recompute failed (%s)", type(exc).__name__)
        return 0
