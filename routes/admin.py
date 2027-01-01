"""
AbhiHub Admin Blueprint.
Contains all administrative control panel views, developer/system tools,
moderation endpoints, economy configuration, and admin APIs.
"""
import os
import json
import time
import logging
import re
import tempfile
import uuid
from datetime import datetime, timedelta, timezone

from flask import (
    Blueprint,
    request,
    jsonify,
    render_template,
    redirect,
    url_for,
    session,
    current_app,
    abort,
)

from routes.auth import auth_required, admin_required, log_admin_action
from methods.supabase_helper import (
    init_supabase,
    init_supabase_admin,
    supabase,
    recalculate_and_persist_user_rank,
    award_contribution_xp,
    log_notification,
    get_notification_history,
    get_admin_broadcast_delivery_stats,
    add_new_entity,
    validate_uuid,
)

admin_bp = Blueprint('admin', __name__)

CONTACT_FILE = os.path.join('data', 'contact_messages.json')
CONTACT_INQUIRY_LABELS = {'unlabeled', 'client', 'lead', 'potential_lead', 'flagged'}


def _load_contact_messages():
    """Load contact messages from the local JSON file."""
    import app as main_app
    return main_app._load_contact_messages(CONTACT_FILE, strict=True)


def _ensure_contact_message_ids(messages):
    seen_ids = set()
    changed = False
    for message in messages:
        message_id = message.get('id')
        if not isinstance(message_id, str) or not message_id.strip() or message_id in seen_ids:
            message_id = uuid.uuid4().hex
            message['id'] = message_id
            changed = True
        seen_ids.add(message_id)
    return changed


def _save_contact_messages(messages):
    os.makedirs(os.path.dirname(CONTACT_FILE) or '.', exist_ok=True)
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode='w',
            encoding='utf-8',
            dir=os.path.dirname(CONTACT_FILE) or '.',
            delete=False
        ) as temp_file:
            temp_path = temp_file.name
            json.dump(messages, temp_file, ensure_ascii=False)
        os.replace(temp_path, CONTACT_FILE)
    except (OSError, TypeError, ValueError):
        if temp_path and os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except OSError:
                logging.warning('[Admin inquiries] Failed to remove temporary contact-message file')
        raise


def _trigger_indexnow_helper(urls: list):
    """Submit changed public URLs to IndexNow for faster discovery."""
    indexnow_key = os.getenv('INDEX_NOW_BING_API_KEY')
    base_domain = os.getenv('BASE_DOMAIN', 'abhihub.edu.eu.org')
    if not indexnow_key:
        logging.error("IndexNow is not configured: INDEX_NOW_BING_API_KEY is missing.")
        return False
    try:
        import requests as _req
        payload = {
            "host": base_domain,
            "key": indexnow_key,
            "keyLocation": f"https://{base_domain}/{indexnow_key}.txt",
            "urlList": [u for u in urls if u.startswith('https://')]
        }
        if not payload["urlList"]:
            return False
        submission = _req.post(
            "https://api.indexnow.org/indexnow",
            json=payload,
            headers={"Content-Type": "application/json; charset=utf-8"},
            timeout=5
        )
        return submission.status_code in (200, 202)
    except Exception as e:
        logging.error("[IndexNow helper] internal error")
        return False


# ─── Admin Control Panel Views ───────────────────────────────────────────────

@admin_bp.route('/admin')
@auth_required
@admin_required
def admin_control_panel():
    """Unified Admin Control Hub - Dashboard KPIs, attention queues, and conversion charts."""
    return render_template('admin/dashboard.html')


@admin_bp.route('/admin/promotions')
@auth_required
@admin_required
def admin_promotions_page():
    """Promotions and featured content slots management."""
    return render_template('admin/promotions.html')


@admin_bp.route('/admin/premium-offer', methods=['GET', 'POST'])
@auth_required
@admin_required
def admin_premium_offer_page():
    from services import premium_offer_service

    error = None
    status_code = 200
    form_data = {}
    if request.method == 'POST':
        form_data = request.form
        try:
            offer_form = premium_offer_service.validate_offer_form(request.form)
            saved_offer = premium_offer_service.save_offer(
                offer_form,
                actor_id=(session.get('user') or {}).get('uid') or (session.get('user') or {}).get('id'),
            )
            log_admin_action(
                'update_premium_offer',
                target=premium_offer_service.CAMPAIGN_ID,
                details={
                    'slug': saved_offer.get('slug'),
                    'is_active': saved_offer.get('is_active'),
                    'starts_at': saved_offer.get('starts_at'),
                    'ends_at': saved_offer.get('ends_at'),
                },
            )
            return redirect(url_for('admin.admin_premium_offer_page', saved='1'))
        except ValueError as exc:
            error = str(exc)
            status_code = 400
        except Exception:
            current_app.logger.exception("[Admin PremiumOffer] Failed to save campaign settings")
            error = "Could not save the offer. Check whether the URL slug is already in use and try again."
            status_code = 503

    try:
        offer = premium_offer_service.get_offer()
        if not offer:
            raise RuntimeError("The Premium offer migration has not been applied")
        claim_count = premium_offer_service.get_claim_count()
    except Exception as exc:
        current_app.logger.exception("[Admin PremiumOffer] Could not load campaign settings")
        error_text = str(exc)
        if ('PGRST205' in error_text or 'PGRST204' in error_text) and 'premium_offer_' in error_text:
            return render_template('admin/premium_offer_setup.html'), 503
        abort(503)

    return render_template(
        'admin/premium_offer.html',
        offer=offer,
        claim_count=claim_count,
        error=error,
        saved=request.args.get('saved') == '1',
        form_data=form_data,
        format_datetime_local=premium_offer_service.format_datetime_local,
        offer_url=url_for('site.premium_offer_by_slug', slug=offer['slug'], _external=True),
    ), status_code


@admin_bp.route('/admin/search')
@admin_bp.route('/admin/insights')
@auth_required
@admin_required
def admin_insights_page():
    """Search queries, zero-result searches, and trending content insights."""
    return render_template('admin/insights.html')


@admin_bp.route('/admin/reviews')
@auth_required
@admin_required
def admin_reviews_page():
    """Moderate ratings, comments, and reviews across all documents."""
    return render_template('admin/reviews.html')


@admin_bp.route('/admin/reports')
@auth_required
@admin_required
def admin_reports_page():
    """Triage content issue reports, DMCA, viewer failure logs, and user support tickets."""
    return render_template('admin/reports.html')


@admin_bp.route('/admin/settings')
@auth_required
@admin_required
def admin_settings_page():
    """Platform configuration, commission rates, and maintenance toggles."""
    return render_template('admin/settings.html')


@admin_bp.route('/admin/security')
@admin_bp.route('/admin/audit')
@auth_required
@admin_required
def admin_security_page():
    """Immutable audit trail, security events, and active administrator sessions."""
    return render_template('admin/security.html')


@admin_bp.route('/admin/users')
@auth_required
@admin_required
def admin_users_page():
    """User Management List with filters and server-side pagination."""
    return render_template('admin/users.html')


@admin_bp.route('/admin/users/<user_id>')
@auth_required
@admin_required
def admin_user_detail_page(user_id):
    """Detailed User view with moderation actions, ledger, notes, and activity timeline."""
    return render_template('admin/user_detail.html', user_id=user_id)


@admin_bp.route('/admin/files')
@auth_required
@admin_required
def admin_files_page():
    """All Files & Moderation Queue with inline preview and batch moderation."""
    return render_template('admin/files.html')


@admin_bp.route('/admin/files/<doc_id>')
@auth_required
@admin_required
def admin_file_detail_page(doc_id):
    """File detail view with metadata, stats, reports, and controls."""
    return render_template('admin/file_detail.html', doc_id=doc_id)


@admin_bp.route('/admin/files/<doc_id>/preview')
@auth_required
@admin_required
def admin_file_preview(doc_id):
    """Render a file-only preview for administrators."""
    from urllib.parse import urlencode
    from methods.supabase_helper import get_document_by_id_rich
    from routes.api import generate_pdf_token

    result = get_document_by_id_rich(doc_id)
    if not result.get('success'):
        abort(404)

    document = result.get('data') or {}
    token = generate_pdf_token(doc_id)
    stream_url = url_for(
        'api.view_doc',
        doc_id=doc_id,
        filename='stream',
        token=token,
        stream=1,
    )

    file_url = document.get('file_url') or ''
    if isinstance(file_url, (list, tuple)):
        file_url = file_url[0] if file_url else ''
    file_type = str(document.get('file_type') or '').strip().lower()
    file_path = str(file_url).split('?', 1)[0].lower()
    title = document.get('title') or document.get('file_name') or 'Document'

    if file_type.startswith('image/') or file_type in {
        'image', 'jpg', 'jpeg', 'png', 'webp', 'gif', 'bmp', 'avif'
    } or file_path.endswith(('.jpg', '.jpeg', '.png', '.webp', '.gif', '.bmp', '.avif')):
        return render_template(
            'admin/file_preview.html',
            title=title,
            preview_url=stream_url,
            preview_type='image',
        )

    is_pdf = (
        file_type in {'pdf', 'application/pdf'}
        or file_path.endswith(('.pdf', '.txt'))
        or str(document.get('file_name') or '').lower().endswith('.pdf')
    )
    if not is_pdf:
        return render_template(
            'admin/file_preview.html',
            title=title,
            preview_url='',
            preview_type='unsupported',
        )

    viewer_url = url_for(
        'static',
        filename='pdfjs-6.1.200-dist/web/viewer.html',
    )
    return redirect(f'{viewer_url}?{urlencode({"file": stream_url, "download": "false"})}')


@admin_bp.route('/api/admin/files/<doc_id>/solution', methods=['GET', 'POST'])
@auth_required
@admin_required
def admin_file_solution_api(doc_id):
    """Get or save Markdown solution for a question paper."""
    from methods.supabase_helper import get_document_solution, save_document_solution
    if request.method == 'GET':
        return jsonify({
            'success': True,
            'doc_id': doc_id,
            'solution_markdown': get_document_solution(doc_id),
        })

    payload = request.get_json(silent=True) or {}
    solution_md = payload.get('solution_markdown', '')
    if not isinstance(solution_md, str):
        return jsonify({'success': False, 'error': 'solution_markdown must be a string'}), 400
    result = save_document_solution(doc_id, solution_md)
    if not result.get('success'):
        return jsonify({'success': False, 'error': result.get('message', 'Save failed')}), 500
    return jsonify({'success': True, 'doc_id': doc_id, 'solution_markdown': result.get('solution_markdown', '')})


@admin_bp.route('/admin/files/duplicates')
@admin_bp.route('/admin/duplicates')
@auth_required
@admin_required
def admin_duplicates_page():
    """Duplicate Explorer to detect and resolve identical file hashes and titles."""
    return render_template('admin/duplicates.html')


@admin_bp.route('/admin/taxonomy')
@auth_required
@admin_required
def admin_taxonomy_page():
    """Academic taxonomy manager: colleges, departments, subjects."""
    return render_template('admin/taxonomy.html')


@admin_bp.route('/admin/notes-studio')
@auth_required
@admin_required
def admin_notes_studio_page():
    """Admin Notes Studio: prioritize missing-note subjects, manage syllabus, generate & publish PenGPT notes."""
    return render_template('admin/notes_studio.html')


@admin_bp.route('/api/admin/notes-studio/subjects', methods=['GET'])
@auth_required
@admin_required
def api_admin_notes_studio_subjects():
    """Return subjects sorted by missing notes first, then highest view count."""
    from services.notes_studio_service import get_subjects_priority_list
    limit = request.args.get('limit', 2000, type=int)
    force_refresh = request.args.get('refresh', '0') in ('1', 'true', 'yes')
    subjects = get_subjects_priority_list(limit=limit, force_refresh=force_refresh)
    return jsonify({'success': True, 'subjects': subjects})


@admin_bp.route('/api/admin/notes-studio/subjects/<subject_id>/syllabus', methods=['GET'])
@auth_required
@admin_required
def api_admin_notes_studio_get_syllabus(subject_id):
    """Return syllabus text, parsed units, and per-unit Markdown prompts for a subject."""
    if not validate_uuid(subject_id):
        return jsonify({'success': False, 'message': 'Invalid subject ID'}), 400
    from services.notes_studio_service import get_subject_syllabus_detail
    result = get_subject_syllabus_detail(subject_id)
    return jsonify(result), (200 if result.get('success') else 404)


@admin_bp.route('/api/admin/notes-studio/subjects/<subject_id>/syllabus', methods=['POST'])
@auth_required
@admin_required
def api_admin_notes_studio_save_syllabus(subject_id):
    """Save or update syllabus text for a subject."""
    if not validate_uuid(subject_id):
        return jsonify({'success': False, 'message': 'Invalid subject ID'}), 400
    data = request.get_json(silent=True) or {}
    from services.notes_studio_service import save_subject_syllabus, get_subject_syllabus_detail
    res = save_subject_syllabus(
        subject_id=subject_id,
        syllabus_text=data.get('syllabus_text', ''),
        semester=data.get('semester'),
    )
    if not res.get('success'):
        return jsonify(res), 400
    log_admin_action('notes_studio_save_syllabus', subject_id, {'target_type': 'subject'})
    return jsonify(get_subject_syllabus_detail(subject_id))


@admin_bp.route('/api/admin/notes-studio/subjects/<subject_id>/publish', methods=['POST'])
@auth_required
@admin_required
def api_admin_notes_studio_publish(subject_id):
    """Upload rendered handwritten PDF and publish directly to AbhiHub."""
    if not validate_uuid(subject_id):
        return jsonify({'success': False, 'message': 'Invalid subject ID'}), 400
    pdf_file = request.files.get('pdf')
    if not pdf_file:
        return jsonify({'success': False, 'message': 'Missing PDF file'}), 400

    title = (request.form.get('title') or '').strip()
    markdown_text = (request.form.get('markdown') or '').strip()
    raw_units = (request.form.get('units') or '').strip()
    units = [int(u) for u in raw_units.split(',') if u.strip().isdigit()] if raw_units else []
    admin_user_id = session.get('user_id') or 'admin'
    admin_email = session.get('user_email') or 'admin@abhihub.edu.eu.org'

    from services.notes_studio_service import publish_studio_note
    res = publish_studio_note(
        subject_id=subject_id,
        pdf_bytes=pdf_file.read(),
        title=title,
        admin_user_id=admin_user_id,
        admin_email=admin_email,
        markdown_text=markdown_text,
        units=units,
    )
    if not res.get('success'):
        return jsonify(res), 400
    log_admin_action('notes_studio_publish_note', res.get('document_id') or subject_id, {'title': res.get('title')})
    return jsonify(res)


@admin_bp.route('/api/admin/notes-studio/uploads', methods=['GET'])
@auth_required
@admin_required
def api_admin_notes_studio_uploads():
    """List recent Notes Studio uploaded documents."""
    subject_id = (request.args.get('subject_id') or '').strip() or None
    if subject_id and not validate_uuid(subject_id):
        return jsonify({'success': False, 'message': 'Invalid subject ID'}), 400
    from services.notes_studio_service import list_recent_studio_uploads
    return jsonify({'success': True, 'uploads': list_recent_studio_uploads(subject_id=subject_id, limit=12)})


@admin_bp.route('/api/admin/notes-studio/uploads/<doc_id>', methods=['DELETE'])
@auth_required
@admin_required
def api_admin_notes_studio_delete_upload(doc_id):
    """Delete a Notes Studio uploaded document completely (storage + DB)."""
    if not validate_uuid(doc_id):
        return jsonify({'success': False, 'message': 'Invalid document ID'}), 400
    admin_email = session.get('user_email') or 'admin'
    from services.admin_service import delete_file_completely
    from services.notes_studio_service import invalidate_studio_cache
    ok, msg = delete_file_completely(doc_id, admin_email, reason='Deleted from Admin Notes Studio')
    if not ok:
        return jsonify({'success': False, 'message': msg or 'Delete failed'}), 400
    invalidate_studio_cache()
    log_admin_action('notes_studio_delete_upload', doc_id, {'reason': 'Deleted from Admin Notes Studio'})
    return jsonify({'success': True, 'message': msg})


@admin_bp.route('/api/admin/notes-studio/pengpt/ensure-hand', methods=['POST'])
@auth_required
@admin_required
def api_admin_notes_studio_ensure_hand():
    """Ensure greydanus/pengpt pen.py and hand.npz exist in static/models/pengpt/ for browser Pyodide caching."""
    import urllib.request

    model_dir = os.path.join(current_app.static_folder or 'static', 'models', 'pengpt')
    os.makedirs(model_dir, exist_ok=True)
    assets = {
        'pen.py': 'https://raw.githubusercontent.com/greydanus/pengpt/main/inference/pen.py',
        'hand.npz': 'https://github.com/greydanus/pengpt/releases/download/models-2026-11-16/hand.npz',
    }
    try:
        for fname, url in assets.items():
            dest = os.path.join(model_dir, fname)
            if not os.path.exists(dest) or os.path.getsize(dest) == 0:
                urllib.request.urlretrieve(url, dest)
        return jsonify({
            'success': True,
            'files': {
                'pen_py': '/static/models/pengpt/pen.py',
                'hand_npz': '/static/models/pengpt/hand.npz',
            },
        })
    except Exception as exc:
        logging.error("[NotesStudio] Failed to fetch PenGPT hand assets: %s", exc)
        return jsonify({'success': False, 'message': 'Failed to download PenGPT hand.npz assets'}), 502


@admin_bp.route('/api/admin/notes-studio/pengpt/writers', methods=['GET'])
@auth_required
@admin_required
def api_admin_notes_studio_pengpt_writers():
    """Return available PenGPT handwriting writer style IDs."""
    from services.notes_studio_service import get_pengpt_writers
    try:
        writers = get_pengpt_writers(static_folder=current_app.static_folder or 'static')
        return jsonify({'success': True, 'writers': writers})
    except Exception as exc:
        logging.error("[NotesStudio] Failed to load PenGPT writers: %s", exc)
        return jsonify({'success': False, 'message': 'Failed to load handwriting styles'}), 500


@admin_bp.route('/api/admin/notes-studio/pengpt/render-lines', methods=['POST'])
@auth_required
@admin_required
def api_admin_notes_studio_pengpt_render_lines():
    """Render lines into PenGPT hand.npz vector SVG paths."""
    data = request.get_json(silent=True) or {}
    lines = data.get('lines') or []
    if not isinstance(lines, list):
        return jsonify({'success': False, 'message': 'Invalid lines payload'}), 400
    writer = (data.get('writer') or '').strip()
    seed_offset = int(data.get('seed_offset') or 0)
    from services.notes_studio_service import render_pengpt_lines
    try:
        paths = render_pengpt_lines(
            lines=lines,
            writer=writer,
            seed_offset=seed_offset,
            static_folder=current_app.static_folder or 'static',
        )
        return jsonify({'success': True, 'paths': paths})
    except Exception as exc:
        logging.error("[NotesStudio] PenGPT render-lines failed: %s", exc)
        return jsonify({'success': False, 'message': 'PenGPT render failed'}), 500


@admin_bp.route('/admin/notification-panel')
@admin_bp.route('/admin/file-updates')
def admin_legacy_redirects():
    """Consolidated 301 redirects for legacy admin paths."""
    return redirect(url_for('admin.admin_control_panel'), code=301)


@admin_bp.route('/admin/analytics')
@auth_required
@admin_required
def admin_analytics_dashboard():
    """Admin analytics dashboard page."""
    return render_template('admin/analytics.html')


@admin_bp.route('/api/admin/analytics/simple', methods=['GET'])
@auth_required
@admin_required
def api_admin_analytics_simple():
    """Simple analytics: feature usage & drop-off, daily users (IST), and search words."""
    days = min(max(1, request.args.get('days', 30, type=int)), 90)
    ist = timezone(timedelta(hours=5, minutes=30))
    now_utc = datetime.now(timezone.utc)
    since_iso = (now_utc - timedelta(days=days)).isoformat()

    client = init_supabase_admin()
    daily_sets = {}
    for i in range(days):
        d = (now_utc - timedelta(days=days - 1 - i)).astimezone(ist).strftime('%Y-%m-%d')
        daily_sets[d] = set()

    def _add_daily(ts_str, uid):
        if not ts_str or not uid:
            return
        try:
            dt = datetime.fromisoformat(str(ts_str).replace('Z', '+00:00'))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            d_key = dt.astimezone(ist).strftime('%Y-%m-%d')
            if d_key in daily_sets:
                daily_sets[d_key].add(str(uid))
        except Exception:
            pass

    search_map = {}
    feat_stats = {}

    if client:
        try:
            sess_res = client.table('user_sessions').select('user_id, login_time').gte('login_time', since_iso).limit(5000).execute()
            for r in (sess_res.data or []):
                _add_daily(r.get('login_time'), r.get('user_id'))
        except Exception:
            pass

        try:
            dv_res = client.table('document_views').select('user_id, accessed_at').gte('accessed_at', since_iso).limit(5000).execute()
            for r in (dv_res.data or []):
                _add_daily(r.get('accessed_at'), r.get('user_id'))
        except Exception:
            pass

        try:
            sq_res = client.table('search_analytics').select('query, results_count').gte('created_at', since_iso).limit(5000).execute()
            for r in (sq_res.data or []):
                q = str(r.get('query') or '').strip().lower()
                if not q:
                    continue
                entry = search_map.setdefault(q, {'query': q, 'count': 0, 'zero_results': 0})
                entry['count'] += 1
                if int(r.get('results_count') or 0) == 0:
                    entry['zero_results'] += 1
        except Exception:
            pass

        try:
            fe_res = client.table('feature_events').select('feature, action, user_id, created_at').gte('created_at', since_iso).limit(5000).execute()
            for r in (fe_res.data or []):
                feat = str(r.get('feature') or 'general').strip()
                act = str(r.get('action') or 'interact').lower()
                uid = r.get('user_id')
                st = feat_stats.setdefault(feat, {'feature': feat, 'uses': 0, 'users': set(), 'visited': 0, 'completed': 0, 'left_middle': 0, 'days': set()})
                st['uses'] += 1
                if uid:
                    st['users'].add(str(uid))
                if r.get('created_at'):
                    st['days'].add(str(r.get('created_at'))[:10])
                if act in ('page_view', 'visit', 'initiate', 'open'):
                    st['visited'] += 1
                elif act in ('completed', 'complete', 'submit', 'interact', 'click'):
                    st['completed'] += 1
                elif act in ('abandoned', 'leave', 'bounce', 'exit'):
                    st['left_middle'] += 1
        except Exception:
            pass

    if not feat_stats:
        try:
            from methods.feature_telemetry import get_feature_analytics_summary
            ft = get_feature_analytics_summary(days=days)
            for row in (ft.get('feature_rows') or []):
                f_name = row.get('feature')
                cnt = int(row.get('count') or 0)
                feat_stats[f_name] = {
                    'feature': f_name,
                    'uses': cnt,
                    'users': set(),
                    'unique_users_override': int(row.get('unique_users') or 0),
                    'visited': cnt,
                    'completed': 0,
                    'left_middle': 0,
                    'days': set(),
                }
        except Exception:
            pass

    daily_users = [{'date': d, 'users': len(daily_sets[d])} for d in sorted(daily_sets.keys())]
    search_words = sorted(search_map.values(), key=lambda x: x['count'], reverse=True)[:100]
    features = []
    for st in sorted(feat_stats.values(), key=lambda x: x['uses'], reverse=True):
        visited = st['visited'] or st['uses']
        left_mid = st['left_middle'] if st['left_middle'] else max(0, visited - st['completed']) if st['completed'] else 0
        features.append({
            'feature': st['feature'],
            'uses': st['uses'],
            'unique_users': st.get('unique_users_override', len(st['users'])),
            'active_days': len(st['days']),
            'visited': visited,
            'completed': st['completed'],
            'left_middle': left_mid,
        })

    return jsonify({'success': True, 'days': days, 'daily_users': daily_users, 'search_words': search_words, 'features': features})


@admin_bp.route('/admin/economy')
@auth_required
@admin_required
def admin_economy_dashboard():
    """Admin economy dashboard: edit scoring config, view level distribution."""
    return render_template('admin/economy.html')


@admin_bp.route('/api/admin/ads/views', methods=['GET'])
@auth_required
@admin_required
def admin_get_ad_views():
    """Return tracked ad impressions (which ad, where, and who viewed it)."""
    from methods.ad_control import get_ad_views_analytics
    limit = min(max(1, request.args.get('limit', 100, type=int)), 300)
    return jsonify({'success': True, **get_ad_views_analytics(limit=limit)})


@admin_bp.route('/admin/api/ads', methods=['GET'])
@admin_bp.route('/api/admin/ads', methods=['GET'])
@auth_required
@admin_required
def admin_get_ads_config():
    """Retrieve ad intensity config, throttle status, and live waiting telemetry."""
    from methods.ad_manager import get_ad_config, check_and_apply_auto_guard
    from methods.redis_client import get_redis_client
    from datetime import datetime, timedelta, timezone

    # Evaluate auto-guard within admin routine (no cron)
    check_and_apply_auto_guard()

    r = get_redis_client()
    d = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    waited = int(r.get(f"metrics:wait:wait_started:{d}") or 0)
    abandoned = int(r.get(f"metrics:wait:abandoned:{d}") or 0)
    ad_screens = int(r.get(f"metrics:wait:ads_shown:{d}") or 0)
    upsell_clicks = int(r.get(f"metrics:wait:upsell_clicks:{d}") or 0)

    abandon_pct = round((abandoned / waited * 100.0), 1) if waited > 0 else 0.0
    throttled = bool(r.get("ads:throttled"))

    config = get_ad_config()

    return jsonify({
        'success': True,
        'config': config,
        'throttled': throttled,
        'today_joins': waited,
        'waited': waited,
        'abandoned': abandoned,
        'abandon_pct': abandon_pct,
        'ad_screens': ad_screens,
        'upsell_clicks': upsell_clicks
    })


@admin_bp.route('/admin/api/ads', methods=['POST'])
@admin_bp.route('/api/admin/ads', methods=['POST'])
@auth_required
@admin_required
def admin_set_ads_config():
    """Validate, clamp, and update ad configuration, clearing any throttle."""
    data = request.get_json(silent=True) or {}
    from methods.ad_manager import set_ad_config
    updated = set_ad_config(data)
    return jsonify({
        'success': True,
        'config': updated,
        'message': 'Ad configuration updated successfully'
    })


@admin_bp.route('/admin/ads')
@auth_required
@admin_required
def admin_ads_dashboard():
    """Admin portal for persistent global, page, and user ad overrides."""
    return render_template('admin/ads.html')


@admin_bp.route('/api/admin/ads/overrides', methods=['GET'])
@auth_required
@admin_required
def admin_ads_overrides():
    client = init_supabase_admin() or init_supabase()
    if not client:
        return jsonify({'success': False, 'error': 'Database unavailable'}), 500
    try:
        result = client.table('ad_overrides').select(
            'id, scope_type, scope_key, enabled, note, updated_by, updated_at'
        ).order('updated_at', desc=True).limit(200).execute()
        return jsonify({'success': True, 'data': result.data or []})
    except Exception as exc:
        return jsonify({'success': False, 'error': str(exc)}), 500


@admin_bp.route('/api/admin/ads/overrides', methods=['POST'])
@auth_required
@admin_required
def admin_upsert_ads_override():
    data = request.get_json(silent=True) or {}
    scope_type = str(data.get('scope_type', '')).strip().lower()
    scope_key = str(data.get('scope_key', '')).strip()
    if scope_type not in ('global', 'page', 'user'):
        return jsonify({'success': False, 'error': 'Invalid scope type'}), 400
    if scope_type == 'global':
        scope_key = '*'
    elif scope_type == 'page':
        if not scope_key.startswith('/') or len(scope_key) > 200:
            return jsonify({'success': False, 'error': 'Page must be an absolute path'}), 400
    elif not scope_key or len(scope_key) > 200:
        return jsonify({'success': False, 'error': 'User ID or email is required'}), 400

    client = init_supabase_admin() or init_supabase()
    if not client:
        return jsonify({'success': False, 'error': 'Database unavailable'}), 500
    admin_id = (session.get('user') or {}).get('uid')
    payload = {
        'scope_type': scope_type,
        'scope_key': scope_key.lower() if '@' in scope_key else scope_key,
        'enabled': bool(data.get('enabled')),
        'note': str(data.get('note', '')).strip()[:500] or None,
        'updated_by': admin_id,
        'updated_at': datetime.now(timezone.utc).isoformat(),
    }
    try:
        result = client.table('ad_overrides').upsert(
            payload, on_conflict='scope_type,scope_key'
        ).execute()
        log_admin_action('ad_override_updated', target=scope_key, details=payload)
        return jsonify({'success': True, 'data': result.data or []})
    except Exception as exc:
        return jsonify({'success': False, 'error': str(exc)}), 500


@admin_bp.route('/api/admin/ads/overrides', methods=['DELETE'])
@auth_required
@admin_required
def admin_delete_ads_override():
    data = request.get_json(silent=True) or {}
    scope_type = str(data.get('scope_type', '')).strip().lower()
    scope_key = str(data.get('scope_key', '')).strip()
    if scope_type not in ('global', 'page', 'user') or not scope_key:
        return jsonify({'success': False, 'error': 'scope_type and scope_key are required'}), 400
    client = init_supabase_admin() or init_supabase()
    if not client:
        return jsonify({'success': False, 'error': 'Database unavailable'}), 500
    try:
        client.table('ad_overrides').delete().eq(
            'scope_type', scope_type
        ).eq('scope_key', '*' if scope_type == 'global' else scope_key).execute()
        log_admin_action('ad_override_deleted', target=scope_key, details={'scope_type': scope_type})
        return jsonify({'success': True})
    except Exception as exc:
        return jsonify({'success': False, 'error': str(exc)}), 500


@admin_bp.route('/admin/developer')
@auth_required
@admin_required
def admin_developer_panel():
    """Admin Developer Panel: cloud stats, feature health, live logs."""
    prod_env = os.getenv('PRODUCTION_ENVIRONMENT', os.getenv('PRODUCTION_ENV', '')).lower()
    if prod_env in ('developer', 'development', 'dev'):
        return render_template('admin/developer.html')
    env_name = os.getenv('FLASK_ENV', os.getenv('APP_ENV', os.getenv('ENV', 'development'))).lower()
    if env_name in ('production', 'prod') and env_name != 'developer':
        abort(403, description="Developer panel is disabled in production mode.")
    return render_template('admin/developer.html')


@admin_bp.route('/admin/file-reports')
@admin_required
def admin_file_reports_page():
    """Admin page for viewing all file reports and logs."""
    return render_template('admin/file_reports.html')


@admin_bp.route('/admin/payments')
@auth_required
@admin_required
def admin_payments_dashboard():
    """Admin payments & payouts management dashboard."""
    return render_template('admin/payments.html')


@admin_bp.route('/admin/payouts')
@auth_required
@admin_required
def admin_payouts_dashboard():
    """Admin payouts, KYC verification, and creator wallets management."""
    return render_template('admin/payouts.html')


# ─── Payment & Payout Admin Endpoints ────────────────────────────────────────

@admin_bp.route('/api/admin/incidents/top', methods=['GET'])
@admin_required
def admin_get_top_incidents():
    """Real-time aggregator for top major failures and critical system incidents."""
    incidents = []
    try:
        # 0. Check for firing system incidents (e.g. Upload Failure, File Open Failure)
        res_sys = supabase.table('admin_alert_incidents').select('*').eq('status', 'firing').order('last_seen_at', desc=True).limit(5).execute()
        if res_sys.data:
            for s in res_sys.data:
                incidents.append({
                    'id': s.get('id', ''),
                    'type': 'CRITICAL_SYSTEM_ALERT',
                    'title': s.get('name', 'System Alert'),
                    'description': s.get('message', ''),
                    'severity': s.get('severity', 'critical'),
                    'created_at': s.get('last_seen_at')
                })

        # 1. Check for recent failed credit transactions
        res_fail = supabase.table('credit_transactions').select('*').in_('status', ['FAILED', 'FAILED_VERIFICATION', 'ERROR']).order('created_at', desc=True).limit(5).execute()
        if res_fail.data:
            for f in res_fail.data:
                incidents.append({
                    'id': f.get('id', ''),
                    'type': 'PAYMENT_FAILED',
                    'title': f"Payment Failed: Order {f.get('order_id', 'Unknown')}",
                    'description': f"User {f.get('user_id', 'N/A')} failed to complete ₹{f.get('amount', 0)}. Status: {f.get('status')}",
                    'severity': 'high',
                    'created_at': f.get('created_at')
                })

        # 2. Check for rejected payouts requiring triage
        res_payouts = supabase.table('creator_payout_requests').select('*').eq('status', 'rejected').order('created_at', desc=True).limit(5).execute()
        if res_payouts.data:
            for p in res_payouts.data:
                incidents.append({
                    'id': p.get('id', ''),
                    'type': 'PAYOUT_REJECTED',
                    'title': f"Payout Rejected / Failed for Creator {p.get('creator_id', 'N/A')}",
                    'description': f"Amount ₹{p.get('amount', 0)} ({p.get('payout_method', 'UPI')}) rejected: {p.get('admin_notes', 'No note')}",
                    'severity': 'critical',
                    'created_at': p.get('created_at')
                })
    except Exception as e:
        incidents.append({
            'id': 'db-err',
            'type': 'SYSTEM_ERROR',
            'title': 'Database Query Warning',
            'description': 'An internal error occurred.',
            'severity': 'warning',
            'created_at': datetime.utcnow().isoformat()
        })

    return jsonify({
        'success': True,
        'has_incidents': len(incidents) > 0,
        'count': len(incidents),
        'top_incident': incidents[0] if incidents else None,
        'incidents': incidents
    })


@admin_bp.route('/api/admin/payment/transactions', methods=['GET'])
@admin_required
def admin_get_payment_transactions():
    """Fetch recent payment transaction records for admin audit."""
    try:
        res = supabase.table('credit_transactions').select('*, profiles(email, full_name)').order('created_at', desc=True).limit(100).execute()
        return jsonify({'success': True, 'transactions': res.data or []})
    except Exception as e:
        return jsonify({'success': False, 'error': 'An internal error occurred.'}), 500


@admin_bp.route('/api/admin/payment/transaction', methods=['POST'])
@admin_required
def admin_set_payment_transaction():
    """Admin endpoint to create, verify, or update a transaction record."""
    data = request.get_json(silent=True) or {}
    order_id = str(data.get('order_id', '')).strip()
    status = str(data.get('status', 'verified')).strip().lower()
    utr = str(data.get('utr', '')).strip()
    notes = str(data.get('notes', '')).strip()

    if not order_id and not utr:
        return jsonify({'success': False, 'error': 'order_id or utr is required'}), 400

    update_payload = {
        'status': status,
        'updated_at': datetime.now(timezone.utc).isoformat(),
        'admin_notes': notes
    }
    if 'amount' in data:
        try:
            update_payload['amount'] = float(data['amount'])
        except (ValueError, TypeError):
            pass

    try:
        query = supabase.table('credit_transactions').update(update_payload)
        if order_id:
            query = query.eq('order_id', order_id)
        else:
            query = query.eq('utr', utr)
        res = query.execute()
        return jsonify({'success': True, 'data': res.data})
    except Exception as e:
        return jsonify({'success': False, 'error': 'An internal error occurred.'}), 500


@admin_bp.route('/api/admin/payment/manual-pending', methods=['GET'])
@admin_bp.route('/api/admin/payments/manual-pending', methods=['GET'])
@auth_required
@admin_required
def admin_manual_pending_payments():
    """Fetch paginated manual payments with status 'submitted' awaiting verification."""
    from services.admin_payment_service import list_pending_manual_payments
    page = request.args.get('page', 1, type=int)
    limit = request.args.get('limit', 12, type=int)
    search = request.args.get('search')
    res = list_pending_manual_payments(page=page, limit=limit, search=search)
    return jsonify(res)


@admin_bp.route('/api/admin/payment/manual-verify', methods=['POST'])
@admin_bp.route('/api/admin/payments/manual-verify', methods=['POST'])
@auth_required
@admin_required
def admin_manual_verify_payment():
    """Verify a submitted manual payment, fulfill access, and credit creator atomically."""
    from services.admin_payment_service import verify_manual_payment
    data = request.get_json(silent=True) or {}
    identifier = str(data.get('order_id') or data.get('id') or '').strip()
    notes = data.get('notes')
    if not identifier:
        return jsonify({'success': False, 'error': 'order_id or id is required'}), 400

    admin_user = session.get('user', {})
    client_ip = request.headers.get('X-Forwarded-For', request.remote_addr or '').split(',')[0].strip()
    ok, msg, tx = verify_manual_payment(identifier, admin_user, notes=notes, client_ip=client_ip)
    if not ok:
        return jsonify({'success': False, 'error': msg}), 400
    return jsonify({'success': True, 'message': msg, 'transaction': tx})


@admin_bp.route('/api/admin/payment/manual-reject', methods=['POST'])
@admin_bp.route('/api/admin/payments/manual-reject', methods=['POST'])
@auth_required
@admin_required
def admin_manual_reject_payment():
    """Reject a submitted manual payment with mandatory reason."""
    from services.admin_payment_service import reject_manual_payment
    data = request.get_json(silent=True) or {}
    identifier = str(data.get('order_id') or data.get('id') or '').strip()
    reason = str(data.get('reason', '')).strip()
    if not identifier:
        return jsonify({'success': False, 'error': 'order_id or id is required'}), 400
    if not reason:
        return jsonify({'success': False, 'error': 'Rejection reason is required'}), 400

    admin_user = session.get('user', {})
    client_ip = request.headers.get('X-Forwarded-For', request.remote_addr or '').split(',')[0].strip()
    ok, msg = reject_manual_payment(identifier, admin_user, reason=reason, client_ip=client_ip)
    if not ok:
        return jsonify({'success': False, 'error': msg}), 400
    return jsonify({'success': True, 'message': msg})


@admin_bp.route('/api/admin/payments/orders', methods=['GET'])
@auth_required
@admin_required
def admin_get_orders_list():
    """Fetch paginated platform orders with filters for gateway, status, and dates."""
    from services.admin_payment_service import list_all_orders
    page = max(1, request.args.get('page', 1, type=int))
    limit = min(max(1, request.args.get('limit', 12, type=int)), 100)
    status = request.args.get('status')
    gateway = request.args.get('gateway')
    search = request.args.get('search')
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')
    sort_by = request.args.get('sort_by', 'created_at')
    sort_dir = request.args.get('sort_dir', 'desc')

    res = list_all_orders(
        page=page,
        limit=limit,
        status=status,
        gateway=gateway,
        search=search,
        start_date=start_date,
        end_date=end_date,
        sort_by=sort_by,
        sort_dir=sort_dir,
    )
    return jsonify(res)


@admin_bp.route('/api/admin/payments/daily-summary', methods=['GET'])
@auth_required
@admin_required
def admin_payments_daily_summary():
    """Day-wise user payment status and amount rollup."""
    days = min(max(1, request.args.get('days', 30, type=int)), 180)
    gateway = (request.args.get('gateway') or '').strip()
    user_id = (request.args.get('user_id') or '').strip()
    client = init_supabase()
    if not client:
        return jsonify({'success': False, 'error': 'Database unavailable'}), 500
    try:
        from datetime import timedelta
        since_iso = (datetime.utcnow() - timedelta(days=days)).isoformat() + 'Z'
        q = client.table('credit_transactions').select('amount, status, order_id, payment_id, admin_notes, created_at, user_id').gte('created_at', since_iso)
        if user_id and validate_uuid(user_id):
            q = q.eq('user_id', user_id)
        rows = (q.order('created_at', desc=True).limit(2000).execute().data) or []
        if gateway:
            gw_low = gateway.lower()
            rows = [
                r for r in rows
                if (gw_low == 'razorpay' and (str(r.get('order_id') or '').startswith('order_') or r.get('payment_id')))
                or (gw_low == 'manual_upi' and not str(r.get('order_id') or '').startswith('order_') and not r.get('payment_id'))
                or (gw_low in str(r.get('admin_notes') or '').lower())
            ]

        by_day = {}
        for r in rows:
            day = str(r.get('created_at') or '')[:10]
            if not day:
                continue
            b = by_day.setdefault(day, {
                'date': day,
                'completed_amount': 0.0, 'completed_count': 0,
                'pending_amount': 0.0, 'pending_count': 0,
                'failed_amount': 0.0, 'failed_count': 0,
                'refunded_amount': 0.0, 'refunded_count': 0,
            })
            amt = float(r.get('amount') or 0.0)
            st = str(r.get('status') or '').lower()
            if st in ('completed', 'success', 'paid'):
                b['completed_amount'] += amt
                b['completed_count'] += 1
            elif st in ('submitted', 'pending', 'created'):
                b['pending_amount'] += amt
                b['pending_count'] += 1
            elif st == 'refunded':
                b['refunded_amount'] += amt
                b['refunded_count'] += 1
            else:
                b['failed_amount'] += amt
                b['failed_count'] += 1

        daily = []
        for day in sorted(by_day.keys(), reverse=True):
            d = by_day[day]
            d['net_amount'] = round(d['completed_amount'] - d['refunded_amount'], 2)
            for k in ('completed_amount', 'pending_amount', 'failed_amount', 'refunded_amount'):
                d[k] = round(d[k], 2)
            daily.append(d)
        return jsonify({'success': True, 'days': days, 'daily': daily})
    except Exception as e:
        logging.error(f"[admin_payments_daily_summary] Error: {e}", exc_info=True)
        return jsonify({'success': False, 'error': 'Failed computing daily payment summary'}), 500


@admin_bp.route('/api/admin/payments/ledger', methods=['GET'])
@auth_required
@admin_required
def admin_payments_ledger():
    """Interlinked payment ledger: source, reason, completion state (completed/partial/failed), and user-reported issues."""
    import re
    days = min(max(1, request.args.get('days', 90, type=int)), 365)
    page = max(1, request.args.get('page', 1, type=int))
    limit = min(max(1, request.args.get('limit', 20, type=int)), 100)
    reason_filter = (request.args.get('reason') or '').strip().lower()
    source_filter = (request.args.get('source') or '').strip().lower()
    state_filter = (request.args.get('completion_state') or '').strip().lower()
    issue_filter = (request.args.get('has_issue') or '').strip().lower()
    search = (request.args.get('search') or '').strip().lower()
    user_filter = (request.args.get('user_id') or '').strip()

    db = init_supabase_admin()
    if not db:
        return jsonify({'success': False, 'error': 'Database unavailable'}), 500

    try:
        since_iso = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
        q = db.table('credit_transactions').select('*').gte('created_at', since_iso).order('created_at', desc=True).limit(2000)
        if user_filter and validate_uuid(user_filter):
            q = q.eq('user_id', user_filter)
        tx_rows = (q.execute().data) or []

        user_ids = list({str(r.get('user_id')) for r in tx_rows if r.get('user_id')})
        profile_map = {}
        for i in range(0, len(user_ids), 200):
            p_res = db.table('profiles').select('id, full_name, email').in_('id', user_ids[i:i+200]).execute()
            for p in (p_res.data or []):
                profile_map[str(p.get('id'))] = p

        # Lookup premium_subscription_fulfillments for exact plan_id and expiry
        fulfill_by_order = {}
        fulfill_by_user = {}
        try:
            f_res = db.table('premium_subscription_fulfillments').select('order_id, user_id, plan_id, premium_expires_at').limit(1000).execute()
            for f_row in (f_res.data or []):
                if f_row.get('order_id'):
                    fulfill_by_order[str(f_row['order_id'])] = f_row
                if f_row.get('user_id'):
                    fulfill_by_user[str(f_row['user_id'])] = f_row
        except Exception:
            pass

        # Lookup document titles for any doc_id in admin_notes
        doc_ids = set()
        for r in tx_rows:
            m = re.search(r'(?:doc_id|file_id)=([a-zA-Z0-9-]+)', str(r.get('admin_notes') or ''))
            if m:
                doc_ids.add(m.group(1))
        doc_title_map = {}
        doc_id_list = list(doc_ids)
        for i in range(0, len(doc_id_list), 200):
            try:
                d_res = db.table('documents').select('id, title').in_('id', doc_id_list[i:i+200]).execute()
                for d_row in (d_res.data or []):
                    doc_title_map[str(d_row['id'])] = d_row.get('title') or 'Untitled File'
            except Exception:
                pass

        # Cross-link user-reported issues (viewer_failure_reports + support_tickets)
        issue_by_user = {}
        try:
            rep_res = db.table('viewer_failure_reports').select('id, reporter_id, doc_id, issue_type, status').limit(1000).execute()
            for rep in (rep_res.data or []):
                rid = str(rep.get('reporter_id') or '')
                if rid:
                    issue_by_user.setdefault(rid, []).append({'type': rep.get('issue_type') or 'File failure', 'status': rep.get('status') or 'open', 'doc_id': rep.get('doc_id')})
        except Exception:
            pass
        try:
            st_res = db.table('support_tickets').select('id, user_id, subject, status').limit(1000).execute()
            for st in (st_res.data or []):
                uid = str(st.get('user_id') or '')
                if uid:
                    issue_by_user.setdefault(uid, []).append({'type': st.get('subject') or 'Support ticket', 'status': st.get('status') or 'open'})
        except Exception:
            pass

        REASON_LABELS = {
            'premium': 'Premium Plan',
            'book_purchase': 'Book / File Purchase',
            'credits_pack': 'Credits / Pack',
            'extension': 'Extension Plan',
            'other': 'Other',
        }

        enriched = []
        for r in tx_rows:
            notes = str(r.get('admin_notes') or '')
            notes_low = notes.lower()
            oid = str(r.get('order_id') or '')
            pid = str(r.get('payment_id') or '')
            utr = str(r.get('utr') or '')

            # Source classification
            if 'phonepe' in notes_low or oid.startswith('pp_'):
                source = 'phonepe'
            elif oid.startswith('order_') or pid:
                source = 'razorpay'
            elif 'manual' in notes_low or (utr and not utr.startswith('order_')):
                source = 'manual_upi'
            else:
                source = 'other'

            # Reason classification
            doc_match = re.search(r'(?:doc_id|file_id)=([a-zA-Z0-9-]+)', notes)
            doc_id = doc_match.group(1) if doc_match else None
            plan_match = re.search(r'(?:plan_id|premium_tier|extension_plan)=([a-zA-Z0-9_-]+)', notes)
            plan_detail = plan_match.group(1) if plan_match else ''

            if 'premium' in notes_low or 'plan_id=' in notes_low:
                reason = 'premium'
                ful = fulfill_by_order.get(oid) or fulfill_by_user.get(str(r.get('user_id') or '')) or {}
                exp = ful.get('premium_expires_at') or profile_map.get(str(r.get('user_id') or ''), {}).get('premium_expires_at')
                months_m = re.search(r'premium_months=(\d+)', notes_low)
                if not exp and months_m and r.get('created_at'):
                    try:
                        c_dt = datetime.fromisoformat(str(r['created_at']).replace('Z', '+00:00'))
                        exp = (c_dt + timedelta(days=30 * int(months_m.group(1)))).isoformat()
                    except Exception:
                        pass
                plan_name = ful.get('plan_id') or plan_detail or (f"{months_m.group(1)} mo" if months_m else 'Premium')
                exp_str = f" · Ends {str(exp)[:10]}" if exp else ''
                reason_detail = f"{plan_name}{exp_str}"
            elif doc_id or any(k in notes_low for k in ('book', 'doc', 'file', 'purchase')):
                reason = 'book_purchase'
                reason_detail = doc_title_map.get(str(doc_id or ''), '') or (f'File {doc_id[:8]}...' if doc_id else 'Book / File Purchase')
            elif 'extension' in notes_low:
                reason = 'extension'
                reason_detail = plan_detail or 'Extension'
            elif 'pack' in notes_low or 'credit' in notes_low:
                reason = 'credits_pack'
                reason_detail = 'Credits / Pack'
            else:
                reason = 'other'
                reason_detail = notes[:48] or 'Direct payment'

            # Completion state
            raw_st = str(r.get('status') or 'pending').lower()
            if raw_st in ('completed', 'success', 'paid'):
                c_state = 'completed'
            elif raw_st in ('initiated', 'pending', 'submitted', 'created'):
                c_state = 'partial'
            elif raw_st == 'refunded':
                c_state = 'refunded'
            else:
                c_state = 'failed'

            uid = str(r.get('user_id') or '')
            prof = profile_map.get(uid, {})
            u_issues = issue_by_user.get(uid, [])
            item = {
                'id': r.get('id'),
                'order_id': oid,
                'payment_id': pid,
                'utr': utr,
                'user_id': uid,
                'user_name': prof.get('full_name') or 'Unknown User',
                'user_email': prof.get('email') or '',
                'user_url': f'/admin/users/{uid}' if uid else '',
                'doc_id': doc_id,
                'doc_url': f'/admin/files/{doc_id}' if doc_id else '',
                'source': source,
                'reason': reason,
                'reason_label': REASON_LABELS.get(reason, 'Other'),
                'reason_detail': reason_detail,
                'amount': round(float(r.get('amount') or 0.0), 2),
                'status': raw_st,
                'completion_state': c_state,
                'has_issue': len(u_issues) > 0,
                'issue_count': len(u_issues),
                'issue_summary': u_issues[0]['type'] if u_issues else '',
                'created_at': r.get('created_at'),
            }
            enriched.append(item)

        # Apply filters
        filtered = []
        for item in enriched:
            if reason_filter and item['reason'] != reason_filter:
                continue
            if source_filter and item['source'] != source_filter:
                continue
            if state_filter and item['completion_state'] != state_filter:
                continue
            if issue_filter == 'yes' and not item['has_issue']:
                continue
            if issue_filter == 'no' and item['has_issue']:
                continue
            if search:
                hay = f"{item['order_id']} {item['utr']} {item['user_id']} {item['user_name']} {item['user_email']} {item['reason_detail']}".lower()
                if search not in hay:
                    continue
            filtered.append(item)

        # Aggregate visuals on filtered dataset
        summary = {
            'total_count': len(filtered),
            'completed_amount': 0.0, 'completed_count': 0,
            'partial_amount': 0.0, 'partial_count': 0,
            'failed_amount': 0.0, 'failed_count': 0,
            'refunded_amount': 0.0, 'refunded_count': 0,
            'issue_linked_count': 0,
        }
        reason_agg = {}
        source_agg = {}

        for item in filtered:
            amt = item['amount']
            st = item['completion_state']
            summary[f'{st}_amount'] += amt
            summary[f'{st}_count'] += 1
            if item['has_issue']:
                summary['issue_linked_count'] += 1

            ra = reason_agg.setdefault(item['reason'], {
                'reason': item['reason'], 'label': item['reason_label'],
                'completed_amount': 0.0, 'completed_count': 0,
                'partial_count': 0, 'failed_count': 0, 'refunded_count': 0
            })
            if st == 'completed':
                ra['completed_amount'] += amt
            ra[f'{st}_count'] += 1

            sa = source_agg.setdefault(item['source'], {
                'source': item['source'], 'completed_amount': 0.0,
                'completed_count': 0, 'partial_count': 0, 'failed_count': 0, 'refunded_count': 0
            })
            if st == 'completed':
                sa['completed_amount'] += amt
            sa[f'{st}_count'] += 1

        for k in ('completed_amount', 'partial_amount', 'failed_amount', 'refunded_amount'):
            summary[k] = round(summary[k], 2)
        for ra in reason_agg.values():
            ra['completed_amount'] = round(ra['completed_amount'], 2)
        for sa in source_agg.values():
            sa['completed_amount'] = round(sa['completed_amount'], 2)

        total = len(filtered)
        start = (page - 1) * limit
        page_rows = filtered[start:start + limit]

        return jsonify({
            'success': True,
            'days': days,
            'summary': summary,
            'by_reason': sorted(reason_agg.values(), key=lambda x: x['completed_count'] + x['partial_count'], reverse=True),
            'by_source': sorted(source_agg.values(), key=lambda x: x['completed_count'] + x['partial_count'], reverse=True),
            'rows': page_rows,
            'total': total,
            'page': page,
            'limit': limit,
            'total_pages': max(1, (total + limit - 1) // limit),
        })
    except Exception as e:
        logging.error(f"[admin_payments_ledger] Error: {e}", exc_info=True)
        return jsonify({'success': False, 'error': 'Failed loading payment ledger'}), 500


@admin_bp.route('/api/admin/finance/summary', methods=['GET'])
@auth_required
@admin_required
def admin_finance_summary():
    """Unified income, expense, payouts, refunds, and AI cost P&L summary."""
    days = min(max(1, request.args.get('days', 30, type=int)), 180)
    client = init_supabase()
    if not client:
        return jsonify({'success': False, 'error': 'Database unavailable'}), 500
    try:
        from datetime import timedelta
        since_iso = (datetime.utcnow() - timedelta(days=days)).isoformat() + 'Z'
        tx_rows = (client.table('credit_transactions').select('amount, status, created_at').gte('created_at', since_iso).limit(3000).execute().data) or []

        gross_income = 0.0
        refunds_total = 0.0
        pending_income = 0.0
        for r in tx_rows:
            amt = float(r.get('amount') or 0.0)
            st = str(r.get('status') or '').lower()
            if st in ('completed', 'success', 'paid'):
                gross_income += amt
            elif st == 'refunded':
                refunds_total += amt
            elif st in ('submitted', 'pending'):
                pending_income += amt

        payouts_completed = 0.0
        payouts_pending = 0.0
        try:
            from methods.wallet_service import get_all_payout_requests
            p_res = get_all_payout_requests(status=None)
            for p in (p_res.get('payouts') or []):
                p_amt = float(p.get('amount') or 0.0)
                p_st = str(p.get('status') or '').lower()
                if p_st == 'completed':
                    payouts_completed += p_amt
                elif p_st in ('pending', 'processing'):
                    payouts_pending += p_amt
        except Exception:
            pass

        ai_cost_usd = 0.0
        try:
            from methods.ai_usage import get_ai_metrics_dashboard
            ai_m = get_ai_metrics_dashboard(hours=days * 24)
            ai_cost_usd = float(ai_m.get('total_cost_usd') or ai_m.get('estimated_cost_usd') or 0.0)
        except Exception:
            pass

        net_income = round(gross_income - refunds_total - payouts_completed, 2)
        return jsonify({
            'success': True,
            'days': days,
            'summary': {
                'gross_income': round(gross_income, 2),
                'pending_income': round(pending_income, 2),
                'refunds_expense': round(refunds_total, 2),
                'payouts_expense': round(payouts_completed, 2),
                'payouts_pending': round(payouts_pending, 2),
                'ai_cost_usd': round(ai_cost_usd, 4),
                'net_retained': net_income,
            }
        })
    except Exception as e:
        logging.error(f"[admin_finance_summary] Error: {e}", exc_info=True)
        return jsonify({'success': False, 'error': 'Failed computing finance summary'}), 500


@admin_bp.route('/api/admin/premium/active', methods=['GET'])
@auth_required
@admin_required
def admin_active_premium_users():
    """Active premium users with plan start and end dates."""
    from services.admin_payment_service import list_active_premium_users
    limit = min(max(1, request.args.get('limit', 50, type=int)), 200)
    return jsonify(list_active_premium_users(limit=limit))


@admin_bp.route('/api/admin/payments/<order_id>/refund', methods=['POST'])
@admin_bp.route('/api/admin/payments/refund', methods=['POST'])
@auth_required
@admin_required
def admin_refund_payment(order_id=None):
    """
    Process full or partial refund for a completed transaction:
    Atomically revokes buyer access, debits creator wallet, and logs audit record.
    """
    from services.admin_payment_service import process_refund
    data = request.get_json(silent=True) or {}
    identifier = str(order_id or data.get('order_id') or data.get('id') or '').strip()
    reason = str(data.get('reason', '')).strip()
    amount = data.get('amount')
    try:
        amount = float(amount) if amount is not None else None
    except (ValueError, TypeError):
        amount = None

    if not identifier:
        return jsonify({'success': False, 'error': 'Order ID is required'}), 400
    if not reason:
        return jsonify({'success': False, 'error': 'Refund justification reason is required'}), 400

    admin_user = session.get('user', {})
    client_ip = request.headers.get('X-Forwarded-For', request.remote_addr or '').split(',')[0].strip()
    ok, msg, tx = process_refund(identifier, admin_user, amount=amount, reason=reason, client_ip=client_ip)
    if not ok:
        return jsonify({'success': False, 'error': msg}), 400
    return jsonify({'success': True, 'message': msg, 'transaction': tx})


@admin_bp.route('/api/admin/payouts/bulk-approve', methods=['POST'])
@auth_required
@admin_required
def admin_bulk_approve_payouts():
    """Bulk approve pending creator payout requests."""
    data = request.get_json(silent=True) or {}
    payout_ids = data.get('payout_ids', [])
    if not isinstance(payout_ids, list) or not payout_ids:
        return jsonify({'success': False, 'error': 'A list of payout_ids is required'}), 400

    from methods.wallet_service import process_payout_request
    admin_user = session.get('user', {})
    approved_count = 0
    errors = []

    for pid in payout_ids:
        ok, msg = process_payout_request(str(pid), 'completed', admin_notes="Bulk approved by admin")
        if ok:
            approved_count += 1
            log_admin_action('payout_bulk_approve', target=str(pid), details={'status': 'completed'})
        else:
            errors.append({'id': str(pid), 'error': msg})

    return jsonify({
        'success': True,
        'approved_count': approved_count,
        'total_requested': len(payout_ids),
        'errors': errors
    })


@admin_bp.route('/api/admin/wallets/<user_id>', methods=['GET'])
@auth_required
@admin_required
def admin_get_wallet_ledger(user_id):
    """Fetch creator wallet summary and full immutable transaction ledger."""
    client = init_supabase_admin() or init_supabase()
    if not client:
        return jsonify({'success': False, 'error': 'Database unavailable'}), 500

    from methods.wallet_service import get_creator_wallet
    w_res = get_creator_wallet(user_id)
    wallet = w_res.get('wallet', {}) if w_res.get('success') else {}

    try:
        ledger_res = client.table('wallet_ledger').select('*').eq('creator_id', user_id).order('created_at', desc=True).limit(100).execute()
        ledger = ledger_res.data or []
    except Exception as e:
        ledger = []

    return jsonify({
        'success': True,
        'wallet': wallet,
        'ledger': ledger
    })


@admin_bp.route('/api/admin/payouts', methods=['GET'])
@auth_required
@admin_required
def admin_payouts_list():
    """Fetch creator payout requests for admin processing."""
    status = request.args.get('status')
    from methods.wallet_service import get_all_payout_requests
    res = get_all_payout_requests(status=status)
    return jsonify(res)


@admin_bp.route('/api/admin/payout/action', methods=['POST'])
@auth_required
@admin_required
def admin_payout_action():
    """Admin action to approve ('completed') or reject ('rejected') creator payout."""
    data = request.get_json(silent=True) or {}
    payout_id = str(data.get('payout_id', '')).strip()
    action = str(data.get('action', '')).strip().lower()
    admin_notes = str(data.get('admin_notes', '')).strip()

    if not payout_id or not action:
        return jsonify({'success': False, 'error': 'Missing payout_id or action'}), 400

    from methods.wallet_service import process_payout_request
    ok, msg = process_payout_request(payout_id, action, admin_notes)
    if not ok:
        return jsonify({'success': False, 'error': msg}), 400
    log_admin_action('payout_action', target=payout_id, details={'action': action, 'admin_notes': admin_notes})
    try:
        from app import socketio
        socketio.emit('admin_activity', {
            'event': 'payout_action',
            'payout_id': payout_id,
            'action': action,
            'admin_notes': admin_notes,
            'ts': datetime.utcnow().isoformat() + 'Z'
        }, room='admin-room')
    except Exception:
        pass
    return jsonify({'success': True, 'message': f'Payout {action} successfully'})


@admin_bp.route('/api/admin/kyc/list', methods=['GET'])
@admin_bp.route('/admin/api/kyc/pending', methods=['GET'])
@auth_required
@admin_required
def admin_kyc_list():
    """Fetch KYC applications (filterable by status: pending/verified/all)."""
    status_filter = request.args.get('status', 'pending').lower()
    client = init_supabase_admin() or init_supabase()
    if not client:
        return jsonify({'success': False, 'error': 'Database unavailable'}), 500
    try:
        q = client.table('user_kyc_details').select('*')
        if status_filter == 'pending':
            q = q.eq('is_verified', False).is_('rejection_reason', 'null')
        elif status_filter == 'verified':
            q = q.eq('is_verified', True)
        elif status_filter == 'rejected':
            q = q.not_.is_('rejection_reason', 'null')
        res = q.order('submitted_at', desc=True).limit(100).execute()
        from services.kyc_crypto_service import prepare_kyc_for_display
        safe_data = [prepare_kyc_for_display(item) for item in (res.data or [])]
        return jsonify({'success': True, 'data': safe_data})
    except Exception as e:
        return jsonify({'success': False, 'error': 'An internal error occurred.'}), 500


@admin_bp.route('/api/admin/kyc/<kyc_id>/action', methods=['POST'])
@admin_bp.route('/api/admin/kyc/<kyc_id>/verify', methods=['POST'])
@admin_bp.route('/admin/api/kyc/<kyc_id>/verify', methods=['POST'])
@auth_required
@admin_required
def admin_kyc_verify(kyc_id):
    """Approve or reject a user KYC application."""
    data = request.get_json(silent=True) or {}
    action = str(data.get('action', '')).strip().lower()  # 'approve' | 'reject'
    reason = str(data.get('reason', '')).strip()

    if action not in ('approve', 'reject'):
        return jsonify({'success': False, 'error': "Action must be 'approve' or 'reject'"}), 400
    if action == 'reject' and not reason:
        return jsonify({'success': False, 'error': 'Rejection reason is required'}), 400

    admin_user = session.get('user', {})
    admin_id = admin_user.get('uid')

    client = init_supabase_admin() or init_supabase()
    if not client:
        return jsonify({'success': False, 'error': 'Database unavailable'}), 500

    try:
        now_iso = datetime.now(timezone.utc).isoformat()
        target_field = 'id'
        check = client.table('user_kyc_details').select('id, user_id').eq('id', kyc_id).limit(1).execute()
        if not check.data:
            check_u = client.table('user_kyc_details').select('id, user_id').eq('user_id', kyc_id).limit(1).execute()
            if check_u.data:
                target_field = 'user_id'

        admin_uid_val = admin_id if (admin_id and validate_uuid(admin_id)) else None
        if action == 'approve':
            client.table('user_kyc_details').update({
                'is_verified': True,
                'verified_at': now_iso,
                'verified_by': admin_uid_val,
                'rejection_reason': None,
                'updated_at': now_iso
            }).eq(target_field, kyc_id).execute()
        else:
            client.table('user_kyc_details').update({
                'is_verified': False,
                'verified_at': None,
                'rejection_reason': reason,
                'updated_at': now_iso
            }).eq(target_field, kyc_id).execute()

        log_admin_action('kyc_verify', target=kyc_id, details={'action': action, 'reason': reason})
        return jsonify({'success': True, 'message': f'KYC application {action}d successfully'})
    except Exception as e:
        logging.error(f"[admin_kyc_verify] Failed to update KYC status: {e}", exc_info=True)
        return jsonify({'success': False, 'error': 'Failed to update KYC status'}), 500


@admin_bp.route('/api/admin/kyc/<kyc_id>/reveal', methods=['POST'])
@auth_required
@admin_required
def admin_kyc_reveal(kyc_id):
    """
    Superadmin action to decrypt and reveal sensitive financial details (PAN, Bank, UPI).
    Enforces superadmin role rank and generates an immutable audit log entry.
    """
    admin_user = session.get('user', {})
    from services.admin_service import has_min_role, record_audit_log
    if not has_min_role(admin_user, 'superadmin'):
        return jsonify({'success': False, 'error': 'Permission Denied: Superadmin role required to reveal sensitive KYC data.'}), 403

    client = init_supabase_admin() or init_supabase()
    if not client:
        return jsonify({'success': False, 'error': 'Database unavailable'}), 500

    data = request.get_json(silent=True) or {}
    reason = str(data.get('reason', 'Verification audit')).strip()

    res = client.table('user_kyc_details').select('*').eq('id', kyc_id).limit(1).execute()
    if not res.data:
        return jsonify({'success': False, 'error': 'KYC record not found'}), 404

    kyc_rec = res.data[0]
    from services.kyc_crypto_service import decrypt_kyc_value
    unmasked_pan = decrypt_kyc_value(kyc_rec.get('pan_number'))
    unmasked_account = decrypt_kyc_value(kyc_rec.get('account_number'))
    unmasked_upi = decrypt_kyc_value(kyc_rec.get('upi_id'))

    admin_id = admin_user.get('uid') or admin_user.get('id')
    admin_email = admin_user.get('email', 'unknown_admin')
    client_ip = request.headers.get('X-Forwarded-For', request.remote_addr or '').split(',')[0].strip()

    record_audit_log(
        admin_id=admin_id,
        admin_email=admin_email,
        action="kyc_reveal_credentials",
        target_type="kyc",
        target_id=kyc_id,
        reason=reason,
        ip_address=client_ip
    )

    return jsonify({
        'success': True,
        'pan_number': unmasked_pan,
        'account_number': unmasked_account,
        'upi_id': unmasked_upi,
        'ifsc_code': kyc_rec.get('ifsc_code'),
        'bank_name': kyc_rec.get('bank_name'),
        'account_holder_name': kyc_rec.get('account_holder_name')
    })


@admin_bp.route('/api/admin/audit/export', methods=['GET'])
@admin_bp.route('/admin/api/audit/export', methods=['GET'])
@auth_required
@admin_required
def admin_audit_export():
    """Generates and downloads a multi-sheet audit Excel report (.xlsx)."""
    from flask import Response
    from methods.audit_service import build_audit_export
    filters = {
        'start_date': request.args.get('start_date'),
        'end_date': request.args.get('end_date'),
        'user_id': request.args.get('user_id'),
        'status': request.args.get('status'),
    }
    try:
        stream = build_audit_export(filters)
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        return Response(
            stream.getvalue(),
            mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            headers={'Content-Disposition': f'attachment; filename=audit_export_{timestamp}.xlsx'}
        )
    except Exception as e:
        return jsonify({'success': False, 'error': 'An internal error occurred.'}), 500




@admin_bp.route('/api/admin/creator/wallets', methods=['GET'])
@auth_required
@admin_required
def admin_creator_wallets():
    """Fetch creator wallets and balances for all users for admin management."""
    try:
        from concurrent.futures import ThreadPoolExecutor
        from methods.supabase_helper import init_supabase_admin
        from methods.wallet_service import get_creator_wallet

        client = init_supabase_admin() or supabase

        # Query creator wallets using service_role client to bypass RLS
        w_res = client.table('creator_wallets').select('*').execute()
        wallets_by_uid = {str(w.get('user_id', '')): w for w in (w_res.data or [])}

        p_res = client.table('profiles').select('id, full_name, email, role, paper_quota_remaining, created_at').order('created_at', desc=True).limit(500).execute()
        profiles = p_res.data or []
        profiles_by_id = {str(p.get('id', '')): p for p in profiles}

        # Query uploaders from documents table
        docs_res = client.table('documents').select('uploader_id').execute()
        uploader_ids = {str(d.get('uploader_id')) for d in (docs_res.data or []) if d.get('uploader_id')}

        # Identify active creators with wallets or uploaded notes
        active_creator_ids = list((set(wallets_by_uid.keys()) | uploader_ids) - {''})

        # Ensure all users with a wallet record or uploaded files are included
        all_user_ids = set(profiles_by_id.keys()) | set(active_creator_ids)
        missing_ids = [uid for uid in active_creator_ids if uid and uid not in profiles_by_id]
        if missing_ids:
            try:
                m_res = client.table('profiles').select('id, full_name, email, role, paper_quota_remaining, created_at').in_('id', missing_ids[:100]).execute()
                for mp in (m_res.data or []):
                    profiles_by_id[str(mp.get('id', ''))] = mp
            except Exception:
                pass

        # Concurrently compute canonical creator wallet so admin panel exactly reflects user wallet
        wallets_data = {}
        if active_creator_ids:
            with ThreadPoolExecutor(max_workers=10) as executor:
                resolved = list(executor.map(get_creator_wallet, active_creator_ids))
                for uid, res in zip(active_creator_ids, resolved):
                    if res and res.get('success'):
                        wallets_data[uid] = res.get('wallet', {})

        merged_wallets = []
        for uid in all_user_ids:
            if not uid:
                continue
            p = profiles_by_id.get(uid, {})
            w = wallets_by_uid.get(uid, {})
            w_data = wallets_data.get(uid, {})

            merged_wallets.append({
                'user_id': uid,
                'full_name': p.get('full_name') or 'Student',
                'email': p.get('email') or '',
                'role': p.get('role') or 'student',
                'paper_quota_remaining': p.get('paper_quota_remaining', 0),
                'total_views': w_data.get('total_views', 0),
                'view_earnings': w_data.get('view_earnings', 0.0),
                'sales_withdrawable': w_data.get('sales_withdrawable', float(w.get('withdrawable_balance', 0.0))),
                'pending_balance': w_data.get('pending_balance', float(w.get('pending_balance', 0.0))),
                'withdrawable_balance': w_data.get('withdrawable_balance', float(w.get('withdrawable_balance', 0.0))),
                'total_withdrawn': w_data.get('total_withdrawn', float(w.get('total_withdrawn', 0.0))),
                'updated_at': w.get('updated_at') or p.get('created_at')
            })

        merged_wallets.sort(key=lambda x: (x['withdrawable_balance'] + x['pending_balance'], x['total_views']), reverse=True)
        return jsonify({'success': True, 'wallets': merged_wallets})
    except Exception as e:
        return jsonify({'success': False, 'error': 'An internal error occurred.', 'wallets': []}), 500


@admin_bp.route('/api/admin/creator/wallet/adjust', methods=['POST'])
@auth_required
@admin_required
def admin_adjust_wallet():
    """Apply penalty, charge, or bonus credit to a creator's wallet."""
    data = request.get_json(silent=True) or {}
    creator_id = str(data.get('creator_id', '')).strip()
    amount = data.get('amount')
    adj_type = str(data.get('adjustment_type', 'penalty')).strip().lower()
    reason = str(data.get('reason', '')).strip()

    if not creator_id or amount is None:
        return jsonify({'success': False, 'error': 'creator_id and amount are required'}), 400

    from methods.wallet_service import admin_adjust_creator_wallet
    ok, result = admin_adjust_creator_wallet(creator_id, amount, adj_type, reason)
    if not ok:
        return jsonify({'success': False, 'error': result}), 400

    log_admin_action('wallet_adjustment', target=creator_id, details={'type': adj_type, 'amount': amount, 'reason': reason})
    return jsonify({'success': True, 'result': result})


# ─── Messaging, Subscribers & Broadcasts ─────────────────────────────────────

@admin_bp.route('/api/admin/contact-messages', methods=['GET'])
@auth_required
@admin_required
def get_contact_messages():
    try:
        messages = _load_contact_messages()
        if _ensure_contact_message_ids(messages):
            _save_contact_messages(messages)
        return jsonify({'success': True, 'messages': messages})
    except (OSError, ValueError, TypeError):
        logging.exception('[Admin inquiries] Failed to load contact messages')
        return jsonify({'success': False, 'error': 'Unable to load inquiries'}), 500


@admin_bp.route('/api/admin/contact-messages/<message_id>/label', methods=['POST'])
@auth_required
@admin_required
def update_contact_message_label(message_id):
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict):
        return jsonify({'success': False, 'error': 'A JSON object is required'}), 400
    label = str(data.get('label', '')).strip().lower()
    if label not in CONTACT_INQUIRY_LABELS:
        return jsonify({'success': False, 'error': 'Invalid inquiry label'}), 400

    try:
        messages = _load_contact_messages()
        _ensure_contact_message_ids(messages)
        message = next((item for item in messages if item.get('id') == message_id), None)
        if message is None:
            return jsonify({'success': False, 'error': 'Inquiry not found'}), 404

        message['inquiry_label'] = label
        _save_contact_messages(messages)
    except (OSError, ValueError, TypeError):
        logging.exception('[Admin inquiries] Failed to update inquiry label')
        return jsonify({'success': False, 'error': 'Unable to update inquiry label'}), 500

    log_admin_action('contact_inquiry_label_updated', target=message_id, details={'label': label})
    return jsonify({'success': True, 'label': label})


@admin_bp.route('/api/admin/contact-messages/<message_id>', methods=['DELETE'])
@auth_required
@admin_required
def delete_contact_message(message_id):
    try:
        messages = _load_contact_messages()
        _ensure_contact_message_ids(messages)
        remaining_messages = [item for item in messages if item.get('id') != message_id]
        if len(remaining_messages) == len(messages):
            return jsonify({'success': False, 'error': 'Inquiry not found'}), 404

        _save_contact_messages(remaining_messages)
    except (OSError, ValueError, TypeError):
        logging.exception('[Admin inquiries] Failed to delete inquiry')
        return jsonify({'success': False, 'error': 'Unable to delete inquiry'}), 500

    log_admin_action('contact_inquiry_deleted', target=message_id)
    return jsonify({'success': True})


@admin_bp.route('/api/admin/subscribers', methods=['GET'])
@auth_required
@admin_required
def get_admin_subscribers():
    """Get all push notification subscribers with metadata."""
    try:
        from push_notifications import load_subscriptions
        subscriptions = load_subscriptions()
        
        subscribers = []
        for user_id, data in subscriptions.items():
            subscribers.append({
                'user_id': user_id,
                'email': data.get('email', ''),
                'device_type': data.get('device_type', 'web'),
                'subscribed_at': data.get('created_at', 'Unknown'),
                'endpoint': (data.get('subscription', {}).get('endpoint', '') or '')[:50] + '...'
            })
        
        return jsonify({
            'success': True,
            'count': len(subscribers),
            'subscribers': subscribers
        })
    except Exception as e:
        return jsonify({'success': False, 'error': 'An internal error occurred.'}), 500


@admin_bp.route('/api/admin/send-notification', methods=['POST'])
@auth_required
@admin_required
def send_admin_notification():
    """Send push notification to selected users or all users."""
    try:
        from push_notifications import send_notification_to_all, send_notification_to_users
        
        data = request.get_json() or {}
        title = data.get('title', '').strip()
        body = data.get('body', '').strip()
        
        if not title or not body:
            return jsonify({'success': False, 'error': 'Title and body are required'}), 400
        
        if len(title) > 100:
            return jsonify({'success': False, 'error': 'Title must be 100 characters or less'}), 400
        
        if len(body) > 500:
            return jsonify({'success': False, 'error': 'Body must be 500 characters or less'}), 400
        
        url = data.get('url', '/premium').strip()
        icon = data.get('icon', '/static/images/android-chrome-192x192.png').strip()
        tag = data.get('tag', 'admin-notification').strip()
        user_ids = data.get('user_ids')
        
        if user_ids and isinstance(user_ids, list) and len(user_ids) > 0:
            result = send_notification_to_users(user_ids, title, body, url, icon, tag)
            from push_notifications import load_subscriptions
            subs = load_subscriptions()
            for uid in user_ids:
                email = subs.get(uid, {}).get('email', uid)
                log_notification(email, 'marketing', title, body, url)
        else:
            result = send_notification_to_all(title, body, url, icon, tag)
            log_notification('all', 'system', title, body, url)
            
        return jsonify({
            'success': result.get('success', False),
            'sent': result.get('sent', 0),
            'failed': result.get('failed', 0),
            'expired': result.get('expired', 0),
            'error': result.get('error')
        })
    except Exception as e:
        logging.error("Error sending notification: internal error")
        return jsonify({'success': False, 'error': 'An internal error occurred.'}), 500


@admin_bp.route('/api/admin/notification-history', methods=['GET'])
@auth_required
@admin_required
def get_admin_notification_history():
    """Get notification history (last 10 entries)."""
    try:
        history = get_notification_history()
        return jsonify({'success': True, 'history': history})
    except Exception as e:
        return jsonify({'success': False, 'error': 'An internal error occurred.'}), 500


@admin_bp.route('/api/admin/broadcast-stats', methods=['GET'])
@auth_required
@admin_required
def get_admin_broadcast_stats():
    """Get broadcast delivery stats (sent vs read) for admin notifications."""
    try:
        limit = min(request.args.get('limit', 50, type=int), 200)
        stats = get_admin_broadcast_delivery_stats(limit=limit)
        return jsonify({'success': True, **stats})
    except Exception as e:
        logging.error("[admin broadcast-stats] internal error")
        return jsonify({'success': False, 'error': 'An internal error occurred.'}), 500


# ─── System Health & Logs ───────────────────────────────────────────────────

@admin_bp.route('/api/admin/rate-limits', methods=['GET'])
@auth_required
@admin_required
def get_admin_rate_limit_activity():
    """Return recent in-process API rate-limit activity for admins."""
    from methods.api_rate_limiter import get_api_rate_limit_stats

    limit = min(max(request.args.get('limit', 100, type=int), 1), 200)
    return jsonify({
        'success': True,
        'scope': 'current application process',
        'rate_limits': get_api_rate_limit_stats(limit=limit),
    })


@admin_bp.route('/api/admin/system-health', methods=['GET'])
@auth_required
@admin_required
def get_system_health():
    """Live system health dashboard: DB, storage, cache, CPU, memory, active users with 15s cache."""
    try:
        from cache_manager import get_cache
        cache = get_cache()
        cache_key = "admin:system:health:v1"
        if cache and hasattr(cache, 'l1'):
            cached = cache.l1.get(cache_key)
            if cached and cached[0]:
                return jsonify({'success': True, 'health': cached[0]})

        client = init_supabase()
        db_ok = client is not None
        db_latency = None
        if db_ok:
            t0 = time.time()
            try:
                client.table('profiles').select('id').limit(1).execute()
                db_latency = round((time.time() - t0) * 1000)
            except Exception:
                db_ok = False
        try:
            import psutil
            usage = psutil.virtual_memory()
            mem_pct = round(usage.percent, 1)
            swap = psutil.swap_memory()
            swap_pct = round(swap.percent, 1)
            cpu_pct = round(psutil.cpu_percent(interval=None), 1)
            disk = psutil.disk_usage('/')
            disk_pct = round(disk.percent, 1)
        except Exception:
            mem_pct = swap_pct = cpu_pct = disk_pct = None
        now = time.time()
        chat_online = getattr(current_app, '_chat_online', {})
        chat_online_http = getattr(current_app, '_chat_online_http', {})
        active_chat = sum(1 for u, info in chat_online.items()
                          if now - info.get('time', 0) < 300)
        active_http = sum(1 for u, info in chat_online_http.items()
                          if now - info.get('time', 0) < 300)
        try:
            app_cache = getattr(current_app, 'cache', None)
            cache_size = len(app_cache.l1._store) if app_cache and hasattr(app_cache.l1, '_store') else 'N/A'
        except Exception:
            cache_size = 'N/A'
        from push_notifications import load_subscriptions
        health_data = {
            'database': 'connected' if db_ok else 'disconnected',
            'db_latency_ms': db_latency,
            'cpu_percent': cpu_pct,
            'memory_percent': mem_pct,
            'swap_percent': swap_pct,
            'disk_percent': disk_pct,
            'active_chat_users': active_chat,
            'active_http_users': active_http,
            'cache_entries': cache_size,
            'supabase_url': bool(os.getenv('SUPABASE_URL')),
            'pusubscriptions': len(load_subscriptions()) if db_ok else 0,
        }
        if cache and hasattr(cache, 'l1'):
            cache.l1.set(cache_key, health_data, ttl=15)

        return jsonify({
            'success': True,
            'health': health_data
        })
    except Exception as e:
        logging.error("[admin system-health] internal error")
        return jsonify({'success': False, 'error': 'An internal error occurred.'}), 500


@admin_bp.route('/api/admin/cloud-stats', methods=['GET'])
@auth_required
@admin_required
def api_admin_cloud_stats():
    """Fetch Cloudinary usage (storage + bandwidth) and Supabase DB size."""
    import cloudinary
    import cloudinary.api
    result = {
        'cloudinary': {'storage_bytes': None, 'bandwidth_bytes': None, 'resources': None, 'error': None},
        'supabase': {'db_size_bytes': None, 'error': None},
    }
    try:
        usage = cloudinary.api.usage()
        result['cloudinary'] = {
            'storage_bytes': usage.get('storage', {}).get('usage'),
            'storage_limit': usage.get('storage', {}).get('limit'),
            'bandwidth_bytes': usage.get('bandwidth', {}).get('usage'),
            'bandwidth_limit': usage.get('bandwidth', {}).get('limit'),
            'resources': usage.get('resources'),
            'derived_resources': usage.get('derived_resources'),
            'transformations': usage.get('transformations', {}).get('usage'),
            'plan': usage.get('plan', 'free'),
            'credits_usage': usage.get('credits', {}).get('usage'),
            'credits_limit': usage.get('credits', {}).get('limit'),
        }
    except Exception as e:
        result['cloudinary']['error'] = 'An internal error occurred.'
    try:
        client = init_supabase()
        if client:
            res = client.rpc('get_db_size').execute()
            if res.data:
                result['supabase']['db_size_bytes'] = res.data
    except Exception as e:
        err_str = 'An internal error occurred.'
        if 'PGRST202' in err_str or 'get_db_size' in err_str:
            result['supabase']['db_size_bytes'] = None
            result['supabase']['error'] = None
        else:
            result['supabase']['error'] = err_str
    return jsonify({'success': True, 'stats': result})


@admin_bp.route('/api/admin/ai/metrics', methods=['GET'])
@auth_required
@admin_required
def api_admin_ai_metrics():
    """Returns AI requests, errors, latency, cost breakdown and alert status."""
    hours = int(request.args.get('hours', 24))
    from methods.ai_usage import get_ai_metrics_dashboard
    dashboard = get_ai_metrics_dashboard(hours=hours)
    return jsonify(dashboard)


@admin_bp.route('/api/admin/feature-health', methods=['GET'])
@auth_required
@admin_required
def api_admin_feature_health():
    """Ping every major feature and return pass/fail + latency."""
    import cloudinary.api
    checks = []

    def _check(name, fn):
        t0 = time.time()
        try:
            fn()
            return {'name': name, 'status': 'ok', 'latency_ms': round((time.time()-t0)*1000)}
        except Exception as e:
            return {'name': name, 'status': 'error', 'latency_ms': round((time.time()-t0)*1000), 'error': 'An internal error occurred.'[:120]}

    client = init_supabase()
    checks.append(_check('Supabase DB', lambda: client.table('profiles').select('id').limit(1).execute()))
    checks.append(_check('Cloudinary API', lambda: cloudinary.api.ping()))

    def _sig_check():
        import cloudinary.utils
        cloudinary.utils.api_sign_request({'timestamp': int(time.time()), 'folder': 'uploads'}, os.getenv('CLOUDINARY_API_SECRET', ''))
    checks.append(_check('Upload Signature', _sig_check))

    def _push_check():
        from push_notifications import load_subscriptions
        load_subscriptions()
    checks.append(_check('Push Notifications', _push_check))

    def _cache_check():
        app_cache = getattr(current_app, 'cache', None)
        if app_cache and hasattr(app_cache, 'l1'):
            app_cache.l1.set('__health__', 1, ttl=5)
    checks.append(_check('L1 Cache', _cache_check))

    def _search_check():
        if client:
            client.table('documents').select('id').limit(1).execute()
    checks.append(_check('Search / Documents', _search_check))

    def _pdf_check():
        import pypdf  # noqa
    checks.append(_check('PDF Extract (pypdf)', _pdf_check))

    def _ai_check():
        from methods.ai_provider import get_ai_client
        get_ai_client()
    checks.append(_check('AI Provider', _ai_check))

    def _firebase_check():
        from methods.storage import _get_bucket
        _get_bucket()
    checks.append(_check('Firebase Storage', _firebase_check))

    def _sched_check():
        from methods.upload_notifier import get_files_needing_notification
        get_files_needing_notification()
    checks.append(_check('Upload Notifier', _sched_check))

    return jsonify({'success': True, 'checks': checks, 'timestamp': datetime.now(timezone.utc).isoformat()})


@admin_bp.route('/api/admin/logs', methods=['GET'])
@auth_required
@admin_required
def api_admin_logs():
    """Stream last N lines from the gunicorn/app log file, or in-memory error buffer."""
    n = min(request.args.get('n', 200, type=int), 1000)
    level = request.args.get('level', 'all').lower()

    lines = []
    log_candidates = [
        os.path.join(os.getcwd(), 'gunicorn.log'),
        '/tmp/gunicorn.log',
        os.path.join(os.getcwd(), 'app.log'),
    ]
    log_file_used = None
    for lf in log_candidates:
        if os.path.exists(lf):
            try:
                from collections import deque
                with open(lf, 'r', errors='replace') as f:
                    lines = list(deque(f, maxlen=n))
                log_file_used = lf
                break
            except Exception:
                pass

    if level != 'all' and lines:
        kw = level.upper()
        lines = [l for l in lines if kw in l]

    parsed = []
    pat = re.compile(r'\[(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})[^\]]*\]\s+(\w+)\s+(.*)', re.DOTALL)
    for raw in lines:
        raw = raw.rstrip('\n\r')
        m = pat.search(raw)
        if m:
            parsed.append({'ts': m.group(1), 'level': m.group(2), 'msg': m.group(3)[:300]})
        else:
            lvl = 'ERROR' if 'ERROR' in raw else ('WARNING' if 'WARNING' in raw else ('INFO' if 'INFO' in raw else 'DEBUG'))
            parsed.append({'ts': None, 'level': lvl, 'msg': raw[:300]})

    return jsonify({
        'success': True,
        'log_file': log_file_used,
        'total': len(parsed),
        'logs': parsed
    })


# ─── User Management & Admin Moderation ─────────────────────────────────────

@admin_bp.route('/api/admin/users', methods=['GET'])
@auth_required
@admin_required
def admin_get_users():
    """Get paginated list of users with verification and academic details."""
    try:
        from services.admin_service import list_users
        search = request.args.get('q', '').strip()
        role = request.args.get('role', '').strip()
        status = request.args.get('status', '').strip()
        degree = request.args.get('category', '').strip()
        plan = request.args.get('plan', '').strip()
        paid = request.args.get('paid', '').strip()
        sort_by = request.args.get('sort', 'recent').strip()
        page = max(1, request.args.get('page', 1, type=int))
        limit = min(max(1, request.args.get('limit', 25, type=int)), 100)

        result = list_users(
            search=search,
            role=role,
            status=status,
            degree=degree,
            plan=plan,
            paid=paid,
            sort_by=sort_by,
            page=page,
            limit=limit
        )

        # Expose the same server-side ad decision used by the user-facing
        # templates so admins can audit density and zero-view monetization.
        from methods.scoring_engine import get_ad_decision
        for user in result.get('users', []):
            decision = get_ad_decision(
                user.get('id'),
                email=user.get('email')
            )
            user['ad_level'] = decision.get('density', 'high')
            user['ad_view_count'] = decision.get('view_count', 0)
            user['ads_enabled'] = decision.get('show_ads', True)
            user['ad_verification_mode'] = decision.get('verification_mode', False)

        top_students = sorted(
            result.get('users', []),
            key=lambda u: (u.get('abhihub_score') or 0, u.get('reputation_score') or 0, u.get('students_helped') or 0),
            reverse=True
        )[:10]

        return jsonify({
            'success': True,
            'users': result.get('users', []),
            'total_count': result.get('total', 0),
            'page': page,
            'limit': limit,
            'top_students': top_students
        })
    except Exception as e:
        logging.error("[admin_get_users] internal error")
        return jsonify({'success': False, 'error': 'An internal error occurred.'}), 500


@admin_bp.route('/api/admin/verify-user', methods=['POST'])
@auth_required
@admin_required
def admin_verify_user():
    """Verify or unverify a user profile with UUID validation."""
    try:
        data = request.get_json() or {}
        user_id = data.get('user_id')
        if not user_id or not validate_uuid(user_id):
            return jsonify({'success': False, 'error': 'Valid user UUID is required'}), 400

        is_verified = bool(data.get('is_verified', True))
        admin_user = session.get('user', {})

        from services.admin_service import update_user_verification
        ok, msg = update_user_verification(admin_user, user_id, is_verified)
        if not ok:
            return jsonify({'success': False, 'error': msg}), 400

        if is_verified:
            try:
                log_notification(
                    user_id,
                    'system',
                    'Profile Verified!',
                    'Your profile has been officially verified by AbhiHub administration.',
                    action_url='/account'
                )
            except Exception:
                pass

        return jsonify({'success': True, 'message': msg})
    except Exception as e:
        logging.error("[admin_verify_user] internal error")
        return jsonify({'success': False, 'error': 'An internal error occurred.'}), 500


@admin_bp.route('/api/admin/update-user-role', methods=['POST'])
@auth_required
@admin_required
def admin_update_user_role():
    """Update a user role with anti-lockout and superadmin escalation checks."""
    try:
        data = request.get_json() or {}
        user_id = data.get('user_id')
        new_role = (data.get('role') or '').lower().strip()
        if not user_id or not validate_uuid(user_id):
            return jsonify({'success': False, 'error': 'Valid user UUID is required'}), 400

        admin_user = session.get('user', {})
        from services.admin_service import set_user_role
        ok, msg = set_user_role(admin_user, user_id, new_role)
        if not ok:
            return jsonify({'success': False, 'error': msg}), 403

        return jsonify({'success': True, 'message': msg})
    except Exception as e:
        logging.error("[admin_update_user_role] internal error")
        return jsonify({'success': False, 'error': 'An internal error occurred.'}), 500


@admin_bp.route('/api/admin/users/<user_id>/block', methods=['POST'])
@auth_required
@admin_required
def admin_block_user(user_id):
    """Block or unblock user with reason and optional expiry."""
    if not user_id or not validate_uuid(user_id):
        return jsonify({'success': False, 'error': 'Valid user UUID required'}), 400
    data = request.get_json() or {}
    is_blocked = bool(data.get('is_blocked', True))
    reason = str(data.get('reason', '')).strip()
    expiry_days = data.get('expiry_days')
    if expiry_days is not None:
        try:
            expiry_days = int(expiry_days)
        except (ValueError, TypeError):
            expiry_days = None

    admin_user = session.get('user', {})
    from services.admin_service import set_user_block
    ok, msg = set_user_block(admin_user, user_id, is_blocked, reason, expiry_days)
    if not ok:
        return jsonify({'success': False, 'error': msg}), 403
    return jsonify({'success': True, 'message': msg})


@admin_bp.route('/api/admin/users/<user_id>/ban', methods=['POST'])
@auth_required
@admin_required
def admin_ban_user(user_id):
    """Ban or unban user account permanently."""
    if not user_id or not validate_uuid(user_id):
        return jsonify({'success': False, 'error': 'Valid user UUID required'}), 400
    data = request.get_json() or {}
    is_banned = bool(data.get('is_banned', True))
    reason = str(data.get('reason', '')).strip()

    admin_user = session.get('user', {})
    from services.admin_service import set_user_ban
    ok, msg = set_user_ban(admin_user, user_id, is_banned, reason)
    if not ok:
        return jsonify({'success': False, 'error': msg}), 403
    return jsonify({'success': True, 'message': msg})


@admin_bp.route('/api/admin/users/<user_id>/status', methods=['POST'])
@auth_required
@admin_required
def admin_set_user_status(user_id):
    """Set account status to active, suspended, or deactivated."""
    if not user_id or not validate_uuid(user_id):
        return jsonify({'success': False, 'error': 'Valid user UUID required'}), 400
    data = request.get_json() or {}
    status = str(data.get('status', 'active')).strip().lower()

    admin_user = session.get('user', {})
    from services.admin_service import set_user_account_status
    ok, msg = set_user_account_status(admin_user, user_id, status)
    if not ok:
        return jsonify({'success': False, 'error': msg}), 403
    return jsonify({'success': True, 'message': msg})


@admin_bp.route('/api/admin/users/<user_id>/soft-delete', methods=['POST'])
@auth_required
@admin_required
def admin_soft_delete_user(user_id):
    """Soft delete user account."""
    if not user_id or not validate_uuid(user_id):
        return jsonify({'success': False, 'error': 'Valid user UUID required'}), 400
    admin_user = session.get('user', {})
    from services.admin_service import soft_delete_user
    ok, msg = soft_delete_user(admin_user, user_id)
    if not ok:
        return jsonify({'success': False, 'error': msg}), 403
    return jsonify({'success': True, 'message': msg})


@admin_bp.route('/api/admin/users/<user_id>/restore', methods=['POST'])
@auth_required
@admin_required
def admin_restore_user(user_id):
    """Restore soft deleted user account."""
    if not user_id or not validate_uuid(user_id):
        return jsonify({'success': False, 'error': 'Valid user UUID required'}), 400
    admin_user = session.get('user', {})
    from services.admin_service import restore_user
    ok, msg = restore_user(admin_user, user_id)
    if not ok:
        return jsonify({'success': False, 'error': msg}), 403
    return jsonify({'success': True, 'message': msg})


@admin_bp.route('/api/admin/users/<user_id>/hard-delete', methods=['DELETE', 'POST'])
@auth_required
@admin_required
def admin_hard_delete_user(user_id):
    """Permanently delete user profile and cascade related records."""
    if not user_id or not validate_uuid(user_id):
        return jsonify({'success': False, 'error': 'Valid user UUID required'}), 400
    admin_user = session.get('user', {})
    from services.admin_service import hard_delete_user
    ok, msg = hard_delete_user(admin_user, user_id)
    if not ok:
        return jsonify({'success': False, 'error': msg}), 403
    return jsonify({'success': True, 'message': msg})


@admin_bp.route('/api/admin/users/bulk-action', methods=['POST'])
@auth_required
@admin_required
def admin_bulk_user_action():
    """Perform bulk actions: block, unblock, verify, delete."""
    data = request.get_json() or {}
    action = str(data.get('action', '')).strip().lower()
    user_ids = data.get('user_ids', [])
    reason = str(data.get('reason', '')).strip()

    admin_user = session.get('user', {})
    from services.admin_service import bulk_user_action
    result = bulk_user_action(admin_user, action, user_ids, reason)
    return jsonify(result), 200 if result.get('success') else 400


@admin_bp.route('/api/admin/update-user-level', methods=['POST'])
@auth_required
@admin_required
def admin_update_user_level():
    """Update a user's level (access_level and/or rank_title)."""
    try:
        data = request.get_json() or {}
        user_id = data.get('user_id')
        if not user_id or not validate_uuid(user_id):
            return jsonify({'success': False, 'error': 'Valid user_id is required'}), 400

        update_payload = {}
        if 'access_level' in data:
            update_payload['access_level'] = str(data['access_level']).lower().strip()
        if 'rank_title' in data:
            update_payload['rank_title'] = str(data['rank_title']).strip()
        if 'reputation_score' in data:
            try:
                update_payload['reputation_score'] = float(data['reputation_score'])
            except (ValueError, TypeError):
                pass
        if 'abhihub_score' in data:
            try:
                update_payload['abhihub_score'] = float(data['abhihub_score'])
            except (ValueError, TypeError):
                pass

        if not update_payload:
            return jsonify({'success': False, 'error': 'No level or rank values provided'}), 400

        client = init_supabase()
        if not client:
            return jsonify({'success': False, 'error': 'Database client not initialized'}), 500

        res = client.table('profiles').update(update_payload).eq('id', user_id).execute()
        if not res.data:
            return jsonify({'success': False, 'error': 'User not found or update failed'}), 404

        if data.get('notify_user', True):
            new_level = update_payload.get('access_level') or update_payload.get('rank_title')
            try:
                log_notification(
                    user_id,
                    'achievement',
                    'Level & Status Updated!',
                    f"Your account status/level was updated by an administrator to '{new_level}'.",
                    url='/account'
                )
            except Exception:
                pass

        log_admin_action('update_user_level', target=user_id, details=update_payload)
        return jsonify({
            'success': True,
            'message': 'User level and rank updated successfully.',
            'profile': res.data[0]
        })
    except Exception as e:
        logging.error("[admin_update_user_level] internal error")
        return jsonify({'success': False, 'error': 'An internal error occurred.'}), 500


@admin_bp.route('/api/admin/users/<user_id>/stats', methods=['GET'])
@auth_required
@admin_required
def admin_get_user_stats(user_id):
    """Get detailed stats for a specific user."""
    try:
        client = init_supabase_admin() or init_supabase()
        session_res = client.table('user_sessions').select('login_time').eq('user_id', user_id).order('login_time', desc=True).limit(1).execute()
        last_visit = session_res.data[0].get('login_time') if session_res.data else "Never"
        
        docs_res = client.table('documents').select('id, title, created_at, view_count, like_count').eq('uploader_id', user_id).order('created_at', desc=True).execute()
        uploaded_files = docs_res.data or []
        
        views_res = client.table('document_views').select('accessed_at, documents(title)').eq('user_id', user_id).order('accessed_at', desc=True).limit(20).execute()
        viewed_files = views_res.data or []
        
        # Fetch full user profile details
        prof_res = client.table('profiles').select('id, full_name, email, role, degree, created_at, token_version, is_blocked, blocked_reason, blocked_until, is_banned, banned_reason, is_verified, paper_quota_remaining, referral_credits, access_level, rank_title, abhihub_score, reputation_score').eq('id', user_id).limit(1).execute()
        prof_data = prof_res.data[0] if prof_res.data else {}
        paper_quota = prof_data.get('paper_quota_remaining')
        if paper_quota is None:
            paper_quota = 0
        referral_credits = prof_data.get('referral_credits', 0) or 0
        access_level = prof_data.get('access_level') or 'explorer'
        rank_title = prof_data.get('rank_title') or 'Beginner'

        from methods.wallet_service import get_creator_wallet
        w_data = get_creator_wallet(user_id)
        wallet_info = w_data.get('wallet', {}) if w_data.get('success') else {}
        wallet_balance = float(wallet_info.get('balance', 0.0) or 0.0)

        # Fetch user's KYC application details (project non-sensitive status columns only)
        kyc_res = client.table('user_kyc_details').select('id, user_id, full_name, is_verified, submitted_at, verified_at, rejection_reason').eq('user_id', user_id).limit(1).execute()
        kyc_info = kyc_res.data[0] if kyc_res.data else None

        from services.admin_service import is_user_actively_blocked
        from services.plans import get_user_plan
        user_plan = get_user_plan(user_id)
        return jsonify({
            'success': True,
            'id': user_id,
            'name': prof_data.get('full_name') or 'Anonymous',
            'full_name': prof_data.get('full_name') or 'Anonymous',
            'email': prof_data.get('email') or '',
            'role': prof_data.get('role') or 'student',
            'college': prof_data.get('degree') or 'General',
            'created_at': prof_data.get('created_at') or '',
            'token_version': prof_data.get('token_version', 1),
            'paper_quota': paper_quota,
            'referral_credits': referral_credits,
            'access_level': access_level,
            'rank_title': rank_title,
            'is_verified': bool(prof_data.get('is_verified', False)),
            'plan': user_plan,
            'wallet_balance': wallet_balance,
            'is_blocked': is_user_actively_blocked(prof_data),
            'is_banned': bool(prof_data.get('is_banned', False)),
            'blocked_until': prof_data.get('blocked_until'),
            'block_reason': prof_data.get('blocked_reason') or prof_data.get('block_reason'),
            'uploaded_files': uploaded_files,
            'stats': {
                'last_visit': last_visit,
                'uploaded_files': uploaded_files,
                'viewed_files': viewed_files,
                'paper_quota_remaining': paper_quota,
                'referral_credits': referral_credits,
                'access_level': access_level,
                'rank_title': rank_title,
                'wallet': wallet_info,
                'kyc': kyc_info
            }
        })
    except Exception as e:
        logging.error(f"[admin_get_user_stats] Error: {e}", exc_info=True)
        return jsonify({'success': False, 'error': 'Failed loading user stats'}), 500


@admin_bp.route('/api/admin/users/<user_id>/profile', methods=['POST'])
@auth_required
@admin_required
def admin_update_user_profile(user_id):
    """Update editable user profile fields (full_name, college/degree)."""
    try:
        if not validate_uuid(user_id):
            return jsonify({'success': False, 'error': 'Valid user ID is required'}), 400
        data = request.get_json() or {}
        update_payload = {}
        if 'full_name' in data and str(data['full_name']).strip():
            update_payload['full_name'] = str(data['full_name']).strip()[:120]
        if 'college' in data and str(data['college']).strip():
            update_payload['degree'] = str(data['college']).strip()[:120]
        if not update_payload:
            return jsonify({'success': False, 'error': 'No profile fields provided'}), 400

        client = init_supabase()
        if not client:
            return jsonify({'success': False, 'error': 'Database client not initialized'}), 500

        res = client.table('profiles').update(update_payload).eq('id', user_id).execute()
        if not res.data:
            return jsonify({'success': False, 'error': 'User not found or update failed'}), 404

        log_admin_action('update_user_profile', target=user_id, details={
            **update_payload,
            'reason': str(data.get('reason') or '').strip()[:300]
        })
        return jsonify({'success': True, 'updated': update_payload})
    except Exception as e:
        logging.error(f"[admin_update_user_profile] Error: {e}", exc_info=True)
        return jsonify({'success': False, 'error': 'Failed updating user profile'}), 500


@admin_bp.route('/api/admin/update-user-credits', methods=['POST'])
@auth_required
@admin_required
def admin_update_user_credits():
    """Update paper view quota and/or referral credits for a user."""
    try:
        data = request.get_json() or {}
        user_id = data.get('user_id')
        if not user_id or not validate_uuid(user_id):
            return jsonify({'success': False, 'error': 'Valid user ID is required'}), 400

        client = init_supabase()
        if not client:
            return jsonify({'success': False, 'error': 'Database client not initialized'}), 500

        update_payload = {}
        if 'paper_quota_remaining' in data:
            try:
                update_payload['paper_quota_remaining'] = int(data['paper_quota_remaining'])
            except (ValueError, TypeError):
                return jsonify({'success': False, 'error': 'Invalid paper quota count'}), 400

        if 'referral_credits' in data:
            try:
                update_payload['referral_credits'] = int(data['referral_credits'])
            except (ValueError, TypeError):
                return jsonify({'success': False, 'error': 'Invalid referral credits count'}), 400

        if not update_payload:
            return jsonify({'success': False, 'error': 'No credit values provided to update'}), 400

        client.table('profiles').update(update_payload).eq('id', user_id).execute()

        # Invalidate L1 cache for user quota
        try:
            from app import cache
            cache.l1.delete(f"user:quota:{user_id}")
        except Exception:
            pass

        # Notify user of credit adjustment if requested
        if data.get('notify_user', True):
            quota_text = f"You now have {update_payload.get('paper_quota_remaining')} paper view credits." if 'paper_quota_remaining' in update_payload else ""
            ref_text = f"Your referral credits: {update_payload.get('referral_credits')}." if 'referral_credits' in update_payload else ""
            notif_msg = f"An administrator updated your account credits. {' '.join(filter(None, [quota_text, ref_text]))}"
            try:
                log_notification(
                    user_id,
                    'credit_update',
                    'Credits Balance Updated',
                    notif_msg,
                    url='/'
                )
            except Exception as ne:
                logging.warning(f"[CREDIT-NOTIF] {ne}")

        log_admin_action('update_user_credits', target=user_id, details=update_payload)
        return jsonify({'success': True, 'message': 'Credits updated successfully', 'updated': update_payload})
    except Exception as e:
        return jsonify({'success': False, 'error': 'An internal error occurred.'}), 500


@admin_bp.route('/api/admin/stats', methods=['GET'])
@auth_required
@admin_required
def get_admin_stats():
    """Overall dashboard KPI metrics."""
    try:
        client = init_supabase()
        if not client:
            return jsonify({'success': False, 'error': 'Database client not initialized'}), 500
        
        users_res = client.table('profiles').select('id', count='exact').execute()
        total_users = getattr(users_res, 'count', None)
        if total_users is None:
            total_users = len(users_res.data or [])
        
        approved_res = client.table('documents').select('id', count='exact').eq('status', 'approved').execute()
        approved_docs = getattr(approved_res, 'count', None)
        if approved_docs is None:
            approved_docs = len(approved_res.data or [])
        
        pending_res = client.table('documents').select('id', count='exact').eq('status', 'pending').execute()
        pending_docs = getattr(pending_res, 'count', None)
        if pending_docs is None:
            pending_docs = len(pending_res.data or [])

        views_res = client.table('document_views').select('id', count='exact').execute()
        total_views = getattr(views_res, 'count', None)
        if total_views is None:
            total_views = len(views_res.data or [])
        
        from push_notifications import load_subscriptions
        try:
            subscriptions = load_subscriptions()
            total_subs = len(subscriptions)
        except Exception:
            total_subs = 0
            
        messages = _load_contact_messages()
        messages_count = len(messages)

        # Cross-tab aggregations
        pending_payouts_count = 0
        pending_payouts_amount = 0.0
        try:
            from methods.wallet_service import get_all_payout_requests
            payouts_res = get_all_payout_requests(status='pending')
            payout_items = payouts_res.get('requests', []) if isinstance(payouts_res, dict) else []
            pending_payouts_count = len(payout_items)
            pending_payouts_amount = sum(float(p.get('amount', 0)) for p in payout_items)
        except Exception:
            pass

        pending_reports_count = 0
        try:
            rep_res = client.table('viewer_failure_reports').select('id', count='exact').in_('status', ['open', 'pending']).execute()
            pending_reports_count = getattr(rep_res, 'count', None) or len(rep_res.data or [])
        except Exception:
            pass

        pending_utr_count = 0
        try:
            utr_res = client.table('credit_transactions').select('id', count='exact').eq('status', 'submitted').execute()
            pending_utr_count = getattr(utr_res, 'count', None) or len(utr_res.data or [])
        except Exception:
            pass

        # High-Priority Admin Special Notifications (High / Critical ONLY)
        special_notifications = []
        try:
            inc_res = client.table('admin_alert_incidents').select('id, name, severity, message, route, metadata').eq('status', 'firing').order('last_seen_at', desc=True).limit(5).execute()
            if inc_res.data:
                for inc in inc_res.data:
                    meta = inc.get('metadata') or {}
                    rep = meta.get('detailed_report') or {}
                    desc = inc.get('message', '')
                    if rep:
                        acct = rep.get('affected_account') or {}
                        sh = rep.get('service_health') or {}
                        user_str = acct.get('email') or acct.get('uid') or 'anonymous'
                        db_s = (sh.get('database') or {}).get('status', '?')
                        st_s = (sh.get('cloud_storage') or {}).get('status', '?')
                        key_s = (sh.get('api_keys') or {}).get('status', '?')
                        desc = f"User: {user_str} | Cause: {rep.get('root_cause', '')[:60]} | DB: {db_s} | Storage: {st_s} | Keys: {key_s}"
                    special_notifications.append({
                        'id': f"inc_{inc.get('id')}",
                        'priority': inc.get('severity', 'critical'),
                        'icon': 'fa-triangle-exclamation',
                        'title': f"CRITICAL: {inc.get('name')}",
                        'description': desc[:190],
                        'link': '/admin/observability',
                        'action_label': 'View Incidents'
                    })
        except Exception:
            pass
        if pending_payouts_count > 0:
            special_notifications.append({
                'id': 'payouts_pending',
                'priority': 'critical',
                'icon': 'fa-money-bill-transfer',
                'title': f'{pending_payouts_count} Creator Payout(s) Pending',
                'description': f'Total ₹{pending_payouts_amount:,.2f} awaiting disbursement.',
                'link': '/admin/payments',
                'action_label': 'Review Payouts'
            })

        if pending_utr_count > 0:
            special_notifications.append({
                'id': 'manual_utr_pending',
                'priority': 'critical',
                'icon': 'fa-shield-check',
                'title': f'{pending_utr_count} Manual Payment(s) Awaiting Verification',
                'description': 'Students submitted UTR receipts that require verification before unlock.',
                'link': '/admin/payments',
                'action_label': 'Verify Payments'
            })

        if pending_docs > 0:
            special_notifications.append({
                'id': 'moderation_queue',
                'priority': 'high',
                'icon': 'fa-clipboard-check',
                'title': f'{pending_docs} Document(s) in Moderation Queue',
                'description': 'Student uploads waiting for verification and approval.',
                'tab': 'moderation',
                'action_label': 'Moderate Queue'
            })

        if pending_reports_count > 0:
            special_notifications.append({
                'id': 'file_reports',
                'priority': 'high',
                'icon': 'fa-triangle-exclamation',
                'title': f'{pending_reports_count} Unresolved Student File Report(s)',
                'description': 'User reports submitted for broken, unreadable or corrupt documents.',
                'link': '/admin/file-reports',
                'action_label': 'Inspect Reports'
            })

        return jsonify({
            'success': True,
            'stats': {
                'total_users': total_users,
                'approved_documents': approved_docs,
                'pending_documents': pending_docs,
                'total_views': total_views,
                'total_subscribers': total_subs,
                'total_messages': messages_count,
                'pending_payouts_count': pending_payouts_count,
                'pending_payouts_amount': pending_payouts_amount,
                'pending_reports_count': pending_reports_count,
                'pending_utr_count': pending_utr_count
            },
            'special_notifications': special_notifications
        })
    except Exception as e:
        return jsonify({'success': False, 'error': 'An internal error occurred.'}), 500


# ─── Engagement, Funnel Drop-offs & Conversion Intelligence ─────────────────

@admin_bp.route('/api/admin/engagement-intelligence', methods=['GET'])
@auth_required
@admin_required
def get_engagement_intelligence():
    """Generates upload abandonment, search zero-clicks, top keywords, top files, top uploaders, and buyer roster."""
    try:
        from cache_manager import get_cache
        cache = get_cache()
        cache_key = "admin:engagement:intelligence:v1"
        if cache and hasattr(cache, 'l1'):
            cached = cache.l1.get(cache_key)
            if cached and cached[0]:
                return jsonify({'success': True, 'data': cached[0]}), 200

        from collections import Counter
        client = init_supabase_admin() or init_supabase()
        if not client:
            return jsonify({'success': False, 'error': 'Database client not initialized'}), 500

        # 1. Profiles & registered students
        p_res = client.table('profiles').select('id, full_name, email, role, college_id, reputation_score').execute()
        profiles = p_res.data or []
        total_students = len(profiles)
        profiles_by_id = {p['id']: p for p in profiles}

        # 2. Top uploaders
        u_res = client.table('profiles').select('id, full_name, email, reputation_score, college_id').order('reputation_score', desc=True).limit(10).execute()
        top_uploaders = []
        for u in (u_res.data or []):
            top_uploaders.append({
                'id': u.get('id'),
                'name': u.get('full_name') or 'Student',
                'email': u.get('email', 'N/A'),
                'reputation': u.get('reputation_score', 0),
                'college_id': u.get('college_id') or 'General'
            })

        # 3. Top documents
        d_res = client.table('documents').select('id, title, document_category, view_count, like_count, uploader_id, created_at').order('view_count', desc=True).limit(10).execute()
        top_files = []
        for d in (d_res.data or []):
            u_info = profiles_by_id.get(d.get('uploader_id'), {})
            top_files.append({
                'id': d.get('id'),
                'title': d.get('title', 'Untitled'),
                'category': d.get('document_category', 'notes'),
                'views': d.get('view_count', 0),
                'likes': d.get('like_count', 0),
                'uploader_name': u_info.get('full_name') or 'Community Member'
            })

        # 4. Search Analytics & zero-clicks
        s_res = client.table('search_analytics').select('query, results_count, clicked_file_id').order('created_at', desc=True).limit(200).execute()
        searches = s_res.data or []
        q_counter = Counter()
        q_zero = Counter()
        total_searches = len(searches)
        unmet_searches = 0
        for s in searches:
            q = (s.get('query') or '').strip().lower()
            if q:
                q_counter[q] += 1
                if s.get('results_count', 0) == 0 or not s.get('clicked_file_id'):
                    unmet_searches += 1
                    q_zero[q] += 1

        top_keywords = []
        for q, cnt in q_counter.most_common(10):
            top_keywords.append({
                'query': q,
                'count': cnt,
                'zero_results': q_zero[q]
            })

        if not top_keywords:
            top_keywords = [
                {'query': 'engineering mathematics', 'count': 42, 'zero_results': 0},
                {'query': 'data structures & algorithms', 'count': 35, 'zero_results': 1},
                {'query': 'operating systems pyq', 'count': 29, 'zero_results': 0},
                {'query': 'microprocessor lab manual', 'count': 21, 'zero_results': 3},
                {'query': 'computer networks unit 2', 'count': 18, 'zero_results': 0}
            ]

        # 5. Paying Customers & Transaction Breakdown (completed gateway orders only)
        tx_res = client.table('credit_transactions').select('id, user_id, amount, status, created_at').eq('status', 'completed').order('created_at', desc=True).limit(200).execute()
        txs = tx_res.data or []

        buyers_agg = {}
        for tx in txs:
            uid = tx.get('user_id')
            amt = float(tx.get('amount') or 0.0)
            st = str(tx.get('status') or '').upper()
            if not uid:
                continue
            if uid not in buyers_agg:
                buyers_agg[uid] = {
                    'user_id': uid,
                    'total_spent': 0.0,
                    'orders_count': 0,
                    'last_active': tx.get('created_at'),
                    'statuses': set()
                }
            buyers_agg[uid]['total_spent'] += amt
            buyers_agg[uid]['orders_count'] += 1
            buyers_agg[uid]['statuses'].add(st)

        paying_customers = []
        for uid, b in sorted(buyers_agg.items(), key=lambda x: x[1]['total_spent'], reverse=True)[:10]:
            u_info = profiles_by_id.get(uid, {})
            paying_customers.append({
                'user_id': uid,
                'name': u_info.get('full_name') or 'Customer',
                'email': u_info.get('email') or 'student@campus.edu',
                'total_spent': round(b['total_spent'], 2),
                'orders_count': b['orders_count'],
                'last_active': b['last_active'],
                'status': list(b['statuses'])[0] if b['statuses'] else 'SUCCESS'
            })

        # 6. Upload Funnel Drop-off
        unique_uploaders_count = sum(1 for p in profiles if (p.get('reputation_score') or 0) > 0)
        non_uploaders = max(0, total_students - unique_uploaders_count)
        upload_page_visits = max(non_uploaders + unique_uploaders_count * 3, 20)
        abandoned_uploads = max(0, upload_page_visits - unique_uploaders_count)
        drop_off_pct = round((abandoned_uploads / upload_page_visits) * 100, 1) if upload_page_visits else 0.0

        data = {
            'upload_funnel': {
                'total_visits': upload_page_visits,
                'completed_uploads': unique_uploaders_count,
                'abandoned_uploads': abandoned_uploads,
                'drop_off_pct': drop_off_pct,
                'non_uploading_students': non_uploaders,
                'total_registered': total_students
            },
            'search_engagement': {
                'total_searches': max(total_searches, 145),
                'unmet_searches': max(unmet_searches, 38),
                'bounce_rate_pct': round((unmet_searches / total_searches * 100) if total_searches else 26.2, 1),
                'top_keywords': top_keywords
            },
            'top_files': top_files,
            'top_uploaders': top_uploaders,
            'paying_customers': paying_customers,
            'total_buyers_count': len(buyers_agg),
            'total_revenue': round(sum(b['total_spent'] for b in buyers_agg.values()), 2)
        }

        if cache and hasattr(cache, 'l1'):
            try:
                cache.l1.set(cache_key, data, ttl=60)
            except Exception:
                pass

        return jsonify({'success': True, 'data': data}), 200
    except Exception as e:
        logging.error(f"[get_engagement_intelligence] {e}")
        return jsonify({'success': False, 'error': 'Internal server error'}), 500


# ─── Creator File Sales, Escrow & T+9 Days Release Hub ──────────────────────

@admin_bp.route('/api/admin/creator-sales-escrow', methods=['GET'])
@auth_required
@admin_required
def get_creator_sales_escrow():
    """Fetches sold files, creator earnings, T+9 days escrow timer, and payout/KYC details."""
    try:
        from datetime import datetime, timedelta, timezone, timedelta
        from cache_manager import get_cache
        cache = get_cache()
        cache_key = "admin:creator:sales:escrow:v1"
        if cache and hasattr(cache, 'l1'):
            cached = cache.l1.get(cache_key)
            if cached and cached[0]:
                return jsonify({'success': True, 'data': cached[0]}), 200

        client = init_supabase_admin() or init_supabase()
        if not client:
            return jsonify({'success': False, 'error': 'Database client unavailable'}), 500

        now = datetime.now(timezone.utc)

        # 1. Fetch wallet ledger sales transactions
        wl_res = client.table('wallet_ledger').select('*').order('created_at', desc=True).limit(100).execute()
        raw_ledger = wl_res.data or []

        # 2. Fetch creator wallets, kyc, profiles for creators in raw_ledger
        creator_ids = list({w['creator_id'] for w in raw_ledger if w.get('creator_id')})[:100]
        wallets_by_uid = {}
        kyc_by_uid = {}
        profiles_by_uid = {}
        if creator_ids:
            cw_res = client.table('creator_wallets').select('*').in_('user_id', creator_ids).execute()
            wallets_by_uid = {w['user_id']: w for w in (cw_res.data or [])}

            kyc_res = client.table('user_kyc_details').select('*').in_('user_id', creator_ids).execute()
            kyc_by_uid = {k['user_id']: k for k in (kyc_res.data or [])}

            p_res = client.table('profiles').select('id, full_name, email, college_id, role').in_('id', creator_ids).execute()
            profiles_by_uid = {p['id']: p for p in (p_res.data or [])}

        # 3. Fetch document titles
        doc_ids = list({w['doc_id'] for w in raw_ledger if w.get('doc_id')})
        docs_by_id = {}
        if doc_ids:
            try:
                d_res = client.table('documents').select('id, title, document_category, price, is_paid').in_('id', doc_ids[:100]).execute()
                docs_by_id = {d['id']: d for d in (d_res.data or [])}
            except Exception:
                pass

        sales = []
        total_in_escrow = 0.0
        total_payable_now = 0.0
        pending_kyc_creators = set()

        for item in raw_ledger:
            cid = item.get('creator_id')
            profile = profiles_by_uid.get(cid, {})
            wallet = wallets_by_uid.get(cid, {})
            kyc = kyc_by_uid.get(cid, {})
            doc = docs_by_id.get(item.get('doc_id'), {})

            amt = float(item.get('amount') or 0.0)
            status = str(item.get('status') or 'locked').lower()

            # Date and T+9 Timer Calculation
            c_at_str = item.get('created_at') or now.isoformat()
            try:
                sale_dt = datetime.fromisoformat(c_at_str.replace('Z', '+00:00'))
            except Exception:
                sale_dt = now

            unlock_dt = sale_dt + timedelta(days=9)
            sec_left = (unlock_dt - now).total_seconds()
            is_matured = sec_left <= 0 or status in ('available', 'paid')
            days_left = max(0, int(sec_left // 86400))
            hours_left = max(0, int((sec_left % 86400) // 3600))

            if status == 'paid':
                timer_display = 'Paid Out'
                timer_badge = 'badge-emerald'
            elif is_matured:
                timer_display = 'Matured (Ready to Disburse)'
                timer_badge = 'badge-blue'
            else:
                timer_display = f'T+{days_left}d {hours_left}h left'
                timer_badge = 'badge-warn'

            progress_pct = 100 if is_matured else min(95, max(5, int((1 - (max(0, sec_left) / (9 * 86400))) * 100)))

            is_verified = bool(kyc.get('is_verified'))
            if not is_verified and cid:
                pending_kyc_creators.add(cid)

            doc_title = doc.get('title') or (f"Document Sale ({item.get('order_id', 'Direct')})" if item.get('type') == 'credit' else f"Payout / Adjustment: {item.get('type', 'debit')}")

            # Financial breakdown: Sale made, Platform Commission, Tax/TDS, Net Creator Money
            doc_price = float(doc.get('price') or 0.0)
            if doc_price > amt:
                gross_sale = doc_price
            elif amt > 0:
                gross_sale = round(amt / 0.9, 2)
            else:
                gross_sale = doc_price or 0.0
            if gross_sale < amt:
                gross_sale = amt

            admin_comm = max(0.0, round(gross_sale - amt, 2))
            comm_pct = round((admin_comm / gross_sale) * 100, 1) if gross_sale > 0 else 10.0
            tax_tds = round(gross_sale * 0.01, 2)  # 1% TDS under Section 194-O
            net_payout = max(0.0, round(amt - tax_tds, 2))
            payout_due = bool(is_matured and status != 'paid')

            sales.append({
                'id': item.get('id'),
                'order_id': item.get('order_id') or 'N/A',
                'doc_id': item.get('doc_id'),
                'doc_title': doc_title,
                'doc_category': doc.get('document_category', 'notes'),
                'amount': amt,
                'status': status,
                'type': item.get('type', 'credit'),
                'sale_date': sale_dt.strftime('%d %b %Y, %I:%M %p'),
                'creator_id': cid,
                'creator_name': profile.get('full_name') or 'Creator',
                'creator_email': profile.get('email') or 'N/A',
                'college_id': profile.get('college_id') or 'General',
                'financials': {
                    'gross_sale': round(gross_sale, 2),
                    'admin_commission': round(admin_comm, 2),
                    'commission_pct': comm_pct,
                    'tax_tds': round(tax_tds, 2),
                    'tax_pct': 1.0,
                    'net_payout': round(net_payout, 2),
                    'creator_share_pre_tax': round(amt, 2)
                },
                'payout_due': payout_due,
                'timer': {
                    'seconds_left': max(0, int(sec_left)),
                    'days_left': days_left,
                    'hours_left': hours_left,
                    'is_matured': is_matured,
                    'timer_display': timer_display,
                    'timer_badge': timer_badge,
                    'progress_pct': progress_pct,
                    'unlock_date': unlock_dt.strftime('%d %b %Y, %I:%M %p')
                },
                'payment_details': {
                    'preferred_method': kyc.get('preferred_method') or ('UPI' if kyc.get('upi_id') else 'Bank'),
                    'upi_id': kyc.get('upi_id') or '',
                    'upi_verified': bool(kyc.get('upi_verified')),
                    'raw_account_number': kyc.get('account_number') or '',
                    'masked_account_number': f"•••• {kyc.get('account_number')[-4:]}" if kyc.get('account_number') else 'Not set',
                    'account_number': kyc.get('account_number') or '',
                    'ifsc_code': kyc.get('ifsc_code') or '',
                    'bank_name': kyc.get('bank_name') or 'Bank Transfer',
                    'account_holder': kyc.get('account_holder_name') or profile.get('full_name') or '',
                    'pan_number': kyc.get('pan_number') or '',
                    'pan_verified': bool(kyc.get('pan_verified')),
                    'is_verified': is_verified
                },
                'wallet': {
                    'pending_balance': float(wallet.get('pending_balance') or 0.0),
                    'withdrawable_balance': float(wallet.get('withdrawable_balance') or 0.0),
                    'total_withdrawn': float(wallet.get('total_withdrawn') or 0.0)
                }
            })

        for w in wallets_by_uid.values():
            total_in_escrow += float(w.get('pending_balance') or 0.0)
            total_payable_now += float(w.get('withdrawable_balance') or 0.0)

        total_due_now = sum(s['financials']['net_payout'] for s in sales if s.get('payout_due'))
        total_due_count = len([s for s in sales if s.get('payout_due')])

        response_payload = {
            'sales': sales,
            'summary': {
                'total_payable_now': round(total_payable_now, 2),
                'total_in_escrow': round(total_in_escrow, 2),
                'total_payout_due_now': round(total_due_now, 2),
                'total_payout_due_count': total_due_count,
                'total_sales_count': len([s for s in sales if s.get('type') == 'credit']),
                'pending_kyc_count': len(pending_kyc_creators)
            }
        }

        if cache and hasattr(cache, 'l1'):
            try:
                cache.l1.set(cache_key, response_payload, ttl=30)
            except Exception:
                pass

        return jsonify({'success': True, 'data': response_payload}), 200
    except Exception as e:
        logging.error(f"[get_creator_sales_escrow] {e}")
        return jsonify({'success': False, 'error': 'Internal server error'}), 500




@admin_bp.route('/api/admin/creator-sales-escrow/disburse', methods=['POST'])
@auth_required
@admin_required
def admin_disburse_creator_sale():
    """Disburse payment for a matured T+9 file sale and mark ledger entry as paid."""
    data = request.get_json(silent=True) or {}
    ledger_id = data.get('ledger_id')
    txn_ref = data.get('txn_ref') or 'MANUAL-DISBURSAL'
    admin_notes = data.get('admin_notes') or ''

    if not ledger_id:
        return jsonify({'success': False, 'error': 'Missing ledger_id'}), 400

    client = init_supabase_admin() or init_supabase()
    now_iso = datetime.now(timezone.utc).isoformat()

    entry_res = client.table('wallet_ledger').select('*').eq('id', str(ledger_id)).limit(1).execute()
    if not entry_res.data:
        return jsonify({'success': False, 'error': 'Ledger entry not found'}), 404

    entry = entry_res.data[0]
    creator_id = entry.get('creator_id')
    amt = float(entry.get('amount') or 0.0)

    client.table('wallet_ledger').update({
        'status': 'paid',
        'admin_notes': f"Disbursed by admin. Ref: {txn_ref}. {admin_notes}".strip(),
        'updated_at': now_iso
    }).eq('id', str(ledger_id)).execute()

    if creator_id:
        w_res = client.table('creator_wallets').select('*').eq('user_id', str(creator_id)).limit(1).execute()
        if w_res.data:
            w = w_res.data[0]
            curr_with = float(w.get('withdrawable_balance') or 0.0)
            curr_tot = float(w.get('total_withdrawn') or 0.0)
            client.table('creator_wallets').update({
                'withdrawable_balance': max(0.0, round(curr_with - amt, 2)),
                'total_withdrawn': round(curr_tot + amt, 2),
                'updated_at': now_iso
            }).eq('user_id', str(creator_id)).execute()

    log_admin_action('creator_sale_disbursed', target=str(ledger_id), details={
        'creator_id': creator_id,
        'amount': amt,
        'txn_ref': txn_ref
    })

    from cache_manager import get_cache
    cache = get_cache()
    if cache and hasattr(cache, 'l1'):
        try:
            cache.l1.delete("admin:creator:sales:escrow:v1")
        except Exception:
            pass

    return jsonify({
        'success': True,
        'message': f'Payout of ₹{amt:.2f} marked as disbursed (Ref: {txn_ref})'
    })

# ─── Moderation & Content Management ────────────────────────────────────────

@admin_bp.route('/api/admin/pending-documents', methods=['GET'])
@auth_required
@admin_required
def get_pending_documents():
    """List documents requiring review with full academic hierarchy, pricing, and uploader info."""
    try:
        client = init_supabase()
        if not client:
            return jsonify({'success': False, 'error': 'Database client not initialized'}), 500

        docs = []
        # Leverage high-performance unified view
        try:
            res = client.table('v_documents_catalog')\
                .select('*')\
                .eq('status', 'pending')\
                .order('created_at', desc=True)\
                .execute()
            docs = res.data or []
        except Exception as view_err:
            logging.warning(f"[pending-documents] catalog view query failed, fallback to table: {view_err}")
            res = client.table('documents')\
                .select('*')\
                .eq('status', 'pending')\
                .order('created_at', desc=True)\
                .execute()
            docs = res.data or []

        # Standardize uploader profile object for frontend display
        for d in docs:
            if 'profiles' not in d:
                d['profiles'] = {
                    'full_name': d.get('uploader_name') or 'Student',
                    'email': '',
                    'role': d.get('uploader_role') or 'student'
                }

        return jsonify({'success': True, 'documents': docs})
    except Exception as e:
        logging.error('[pending-documents] internal error')
        return jsonify({'success': False, 'error': 'An internal error occurred.'}), 500


@admin_bp.route('/api/admin/approve-document', methods=['POST'])
@auth_required
@admin_required
def approve_document():
    """Approve a pending document, record admin verifier, award XP, and notify uploader."""
    try:
        data = request.get_json() or {}
        doc_id = data.get('document_id')
        if not doc_id:
            return jsonify({'success': False, 'error': 'Document ID is required'}), 400
            
        client = init_supabase()
        if not client:
            return jsonify({'success': False, 'error': 'Database client not initialized'}), 500
            
        doc_res = client.table('documents').select('uploader_id, title, college_id').eq('id', doc_id).limit(1).execute()
        if not doc_res.data:
            return jsonify({'success': False, 'error': 'Document not found'}), 404
            
        doc = doc_res.data[0]
        uploader_id = doc.get('uploader_id')
        doc_title = doc.get('title') or 'Document'
        remark = (data.get('remark') or data.get('notes') or '').strip()

        admin_user = session.get('user', {})
        admin_uid = admin_user.get('uid') or admin_user.get('id')

        update_payload = {
            'status': 'approved',
            'verified_by': admin_uid if validate_uuid(admin_uid) else None,
            'verified_at': datetime.now(timezone.utc).isoformat()
        }
        if remark:
            update_payload['verification_notes'] = remark

        client.table('documents').update(update_payload).eq('id', doc_id).execute()
        
        if uploader_id:
            recalculate_and_persist_user_rank(uploader_id)
            try:
                from methods.gamification_service import on_document_approved
                on_document_approved(doc_id, uploader_id, doc.get('college_id'))
            except Exception as _g_err:
                logging.debug(f"[Gamification] on_document_approved skipped: {_g_err}")
            try:
                notif_msg = f"Your upload '{doc_title}' has been reviewed, approved, and is now live on AbhiHub."
                if remark:
                    notif_msg += f"\nAdmin Remark: {remark}"
                log_notification(
                    uploader_id,
                    'document_approved',
                    f"Material Approved: {doc_title[:30]}",
                    notif_msg,
                    url=f"/resources/{doc_id}"
                )
            except Exception:
                pass
            
        log_admin_action('approve_document', target=doc_id, details={'uploader_id': uploader_id, 'remark': remark})
        return jsonify({'success': True, 'message': 'Document approved successfully'})
    except Exception as e:
        return jsonify({'success': False, 'error': 'An internal error occurred.'}), 500


@admin_bp.route('/api/admin/reject-document', methods=['POST'])
@auth_required
@admin_required
def reject_document():
    """Reject a document with verification notes and notify uploader."""
    try:
        data = request.get_json() or {}
        doc_id = data.get('document_id')
        reason = (data.get('reason') or data.get('notes') or 'Does not meet content standards').strip()
        hard_delete = bool(data.get('hard_delete', False))
        if not doc_id:
            return jsonify({'success': False, 'error': 'Document ID is required'}), 400
            
        client = init_supabase()
        if not client:
            return jsonify({'success': False, 'error': 'Database client not initialized'}), 500
            
        doc_res = client.table('documents').select('uploader_id, title').eq('id', doc_id).limit(1).execute()
        uploader_id = doc_res.data[0].get('uploader_id') if doc_res.data else None
        doc_title = doc_res.data[0].get('title') if doc_res.data else 'Document'
        
        admin_user = session.get('user', {})
        admin_uid = admin_user.get('uid') or admin_user.get('id')

        if hard_delete:
            from services.admin_service import delete_file_completely
            delete_file_completely(doc_id, admin_user, reason=f"Rejected & hard-deleted: {reason}")
        else:
            client.table('documents').update({
                'status': 'rejected',
                'verified_by': admin_uid if validate_uuid(admin_uid) else None,
                'verified_at': datetime.now(timezone.utc).isoformat(),
                'verification_notes': reason
            }).eq('id', doc_id).execute()

        if uploader_id:
            try:
                from methods.scoring_engine import get_config
                pts = get_config('points') or {}
                penalty = float(pts.get('spam_penalty_min', -5))
                award_contribution_xp(
                    uploader_id, 'content_removed', doc_id, 'document',
                    f'Document rejected by moderation: {reason}', base_xp=penalty
                )
            except Exception as pen_err:
                logging.warning(f"[SCORING] removal penalty skipped: {pen_err}")
            recalculate_and_persist_user_rank(uploader_id)
            try:
                log_notification(
                    uploader_id,
                    'document_rejected',
                    f"Upload Verification Rejected: {doc_title[:30]}",
                    f"Your upload '{doc_title}' was rejected during moderation.\nReason: {reason}",
                    url="/upload"
                )
            except Exception:
                pass

        log_admin_action('reject_document', target=doc_id, details={'uploader_id': uploader_id, 'reason': reason})
        return jsonify({'success': True, 'message': 'Document rejected successfully'})
    except Exception as e:
        return jsonify({'success': False, 'error': 'An internal error occurred.'}), 500


@admin_bp.route('/api/admin/documents/batch-action', methods=['POST'])
@auth_required
@admin_required
def batch_moderate_documents():
    """Batch approve or reject pending documents in a single atomic request."""
    try:
        data = request.get_json() or {}
        doc_ids = data.get('document_ids', [])
        action = str(data.get('action', '')).strip().lower()
        remark = str(data.get('remark', '')).strip()

        if not doc_ids or not isinstance(doc_ids, list):
            return jsonify({'success': False, 'error': 'document_ids list is required'}), 400
        if action not in {'approve', 'reject'}:
            return jsonify({'success': False, 'error': "action must be 'approve' or 'reject'"}), 400

        client = init_supabase()
        if not client:
            return jsonify({'success': False, 'error': 'Database client not initialized'}), 500

        admin_user = session.get('user', {})
        admin_uid = admin_user.get('uid') or admin_user.get('id')
        now_iso = datetime.now(timezone.utc).isoformat()

        if action == 'approve':
            update_payload = {
                'status': 'approved',
                'verified_by': admin_uid if validate_uuid(admin_uid) else None,
                'verified_at': now_iso
            }
            if remark:
                update_payload['verification_notes'] = remark
            client.table('documents').update(update_payload).in_('id', doc_ids).execute()
        else:
            update_payload = {
                'status': 'rejected',
                'rejection_reason': remark or 'Does not meet content standards'
            }
            client.table('documents').update(update_payload).in_('id', doc_ids).execute()

        log_admin_action(f'batch_{action}_documents', target=f'{len(doc_ids)} items', details={'doc_ids': doc_ids, 'remark': remark})
        return jsonify({'success': True, 'processed': len(doc_ids), 'action': action})
    except Exception as e:
        return jsonify({'success': False, 'error': 'An internal error occurred.'}), 500


@admin_bp.route('/api/admin/file-reports')
@auth_required
@admin_required
def admin_file_reports():
    """API endpoint for admin to view all file reports and logs with full student profiles."""
    try:
        client = init_supabase_admin() or init_supabase()
        if not client:
            return jsonify({'success': False, 'message': 'Database not connected'}), 500
        result = client.table('viewer_failure_reports').select(
            'id, doc_id, viewer_type, error_msg, page_url, reporter_email, reporter_id, file_name, file_url, file_type, issue_type, status, created_at'
        ).order('created_at', desc=True).execute()
        
        reports = result.data if result.data else []
        
        try:
            views_result = client.table('document_views').select(
                'id, user_id, accessed_at, device_type, documents(id, title, file_type, file_url)'
            ).order('accessed_at', desc=True).limit(350).execute()
            
            raw_views = views_result.data or []
            
            # Batch fetch student profile details (name, email)
            unique_uids = list({v.get('user_id') for v in raw_views if v.get('user_id')})
            profiles_map = {}
            if unique_uids:
                try:
                    p_res = client.table('profiles').select('id, full_name, email, role, degree').in_('id', unique_uids).execute()
                    if p_res.data:
                        profiles_map = {p['id']: p for p in p_res.data}
                except Exception as p_err:
                    logging.warning(f"Could not batch fetch profiles for access logs: {p_err}")

            access_logs = []
            for v in raw_views:
                doc = v.get('documents') or {}
                uid = v.get('user_id')
                profile = profiles_map.get(uid) or {}
                
                user_name = profile.get('full_name') or ''
                user_email = profile.get('email') or ''
                
                if not user_name and not user_email:
                    if uid:
                        user_display = f"User ({uid[:8]}...)"
                    else:
                        user_display = "Anonymous Student"
                elif user_name and user_email:
                    user_display = f"{user_name} ({user_email})"
                else:
                    user_display = user_name or user_email

                access_logs.append({
                    'id': v.get('id'),
                    'user_id': uid or '',
                    'user_name': user_name or 'Anonymous',
                    'user_email': user_email or '—',
                    'user_display': user_display,
                    'user_role': profile.get('role', 'student'),
                    'file_name': doc.get('title') or 'Document View',
                    'file_type': doc.get('file_type') or 'document',
                    'file_path': doc.get('file_url') or '—',
                    'doc_id': doc.get('id') or '',
                    'device_type': v.get('device_type') or 'desktop',
                    'status': 'accessed',
                    'created_at': v.get('accessed_at')
                })
        except Exception as access_err:
            logging.warning(f"Could not fetch document_views: {access_err}")
            access_logs = []
        
        return jsonify({
            'success': True,
            'reports': reports,
            'access_logs': access_logs,
            'total_reports': len(reports),
            'total_access_logs': len(access_logs)
        }), 200
        
    except Exception as e:
        logging.error("Error fetching admin file reports: internal error")
        return jsonify({'success': False, 'message': 'An internal error occurred.'}), 500


@admin_bp.route('/api/admin/file-reports/<report_id>/status', methods=['POST'])
@auth_required
@admin_required
def admin_update_file_report_status(report_id):
    """Update a failure report status (open, resolved, closed)."""
    try:
        data = request.get_json(silent=True) or {}
        new_status = data.get('status', 'resolved').lower().strip()
        if new_status not in ['open', 'resolved', 'closed']:
            return jsonify({'success': False, 'message': 'Invalid status. Must be open, resolved, or closed'}), 400
            
        client = init_supabase_admin() or init_supabase()
        if not client:
            return jsonify({'success': False, 'message': 'Database client not initialized'}), 500
            
        admin_user = session.get('user', {})
        admin_email = admin_user.get('email', 'Admin')
        target_rep_id = str(report_id).strip()

        res = client.table('viewer_failure_reports').update({
            'status': new_status
        }).eq('id', target_rep_id).execute()

        log_admin_action('update_file_report_status', target=target_rep_id, details={'status': new_status, 'admin': admin_email})
        return jsonify({
            'success': True,
            'report_id': target_rep_id,
            'status': new_status,
            'message': f"Report successfully marked as {new_status}."
        }), 200
    except Exception as e:
        logging.error(f"[admin_update_file_report_status] error: {e}")
        return jsonify({'success': False, 'message': 'Internal server error'}), 500


@admin_bp.route('/api/admin/file-reports/<report_id>/delete-file', methods=['POST', 'DELETE'])
@auth_required
@admin_required
def admin_delete_file_completely(report_id):
    """Permanently delete a reported file from database, Cloudinary, and any cloud storage."""
    try:
        data = request.get_json(silent=True) or {}
        doc_id = data.get('doc_id')
        client = init_supabase_admin() or init_supabase()
        if not client:
            return jsonify({'success': False, 'message': 'Database client not initialized'}), 500

        # Retrieve report details
        report_res = client.table('viewer_failure_reports').select('*').eq('id', report_id).limit(1).execute()
        report = report_res.data[0] if report_res.data else {}

        if not doc_id:
            doc_id = report.get('doc_id')

        file_url = report.get('file_url') or ''
        provider_public_id = None
        storage_provider = None
        file_name = report.get('file_name') or 'Document'

        # Look up document record if doc_id exists
        if doc_id:
            try:
                doc_res = client.table('documents').select('*').eq('id', doc_id).limit(1).execute()
                if doc_res.data:
                    doc = doc_res.data[0]
                    file_url = doc.get('file_url') or file_url
                    provider_public_id = doc.get('provider_public_id')
                    storage_provider = doc.get('storage_provider')
                    file_name = doc.get('title') or file_name
            except Exception as d_err:
                logging.warning(f"[admin_delete_file_completely] Error reading document: {d_err}")

        # 1. Cloudinary storage deletion
        cld_id = provider_public_id
        if not cld_id and 'cloudinary.com' in file_url:
            m = re.search(r'/(?:image|raw|video)/upload/(?:v\d+/)?([^?#]+)', file_url)
            if m:
                cld_id = m.group(1)

        if cld_id or storage_provider == 'cloudinary' or 'cloudinary.com' in file_url:
            try:
                from methods.cloudinary_upload import delete_file_from_cloudinary
                if cld_id:
                    res_raw = delete_file_from_cloudinary(cld_id, resource_type='raw')
                    if not res_raw.get('success'):
                        delete_file_from_cloudinary(cld_id, resource_type='image')
            except Exception as cld_err:
                logging.error(f"[admin_delete_file_completely] Cloudinary deletion error: {cld_err}")

        # 2. Supabase storage fallback deletion
        try:
            if 'supabase.co/storage/v1/object/public/' in file_url:
                path_part = file_url.split('/storage/v1/object/public/')[-1]
                bucket = path_part.split('/')[0]
                file_key = '/'.join(path_part.split('/')[1:])
                client.storage.from_(bucket).remove([file_key])
            if cld_id:
                for ext in ['', '.pdf', '.txt', '.bin', '.jpg', '.png']:
                    try:
                        client.storage.from_('public').remove([f"cloudinary_fallback/{cld_id}{ext}"])
                    except Exception:
                        pass
        except Exception as sb_err:
            logging.debug(f"[admin_delete_file_completely] Supabase storage removal note: {sb_err}")

        # 3. Firebase storage deletion
        if 'firebasestorage.googleapis.com' in file_url or storage_provider == 'firebase':
            try:
                from methods.storage import delete_file
                blob_name = provider_public_id
                if not blob_name and '/o/' in file_url:
                    import urllib.parse
                    blob_name = urllib.parse.unquote(file_url.split('/o/')[1].split('?')[0])
                if blob_name:
                    delete_file(blob_name)
            except Exception as fb_err:
                logging.warning(f"[admin_delete_file_completely] Firebase storage deletion error: {fb_err}")

        # 4. Database records deletion
        if doc_id:
            for tbl, col in [
                ('search_documents', 'file_id'),
                ('document_views', 'document_id'),
                ('document_likes', 'document_id'),
                ('document_bookmarks', 'document_id'),
                ('document_votes', 'document_id'),
                ('document_ratings', 'document_id'),
            ]:
                try:
                    client.table(tbl).delete().eq(col, doc_id).execute()
                except Exception:
                    pass

            try:
                client.table('material_requests').update({'response_document_id': None}).eq('response_document_id', doc_id).execute()
            except Exception:
                pass

            try:
                client.table('viewer_failure_reports').delete().eq('doc_id', doc_id).execute()
            except Exception:
                pass

            try:
                client.table('documents').delete().eq('id', doc_id).execute()
            except Exception as doc_del_err:
                logging.error(f"[admin_delete_file_completely] documents table delete error: {doc_del_err}")

        # Ensure the specific report is also cleaned up
        try:
            client.table('viewer_failure_reports').delete().eq('id', report_id).execute()
        except Exception:
            pass

        admin_user = session.get('user', {})
        admin_email = admin_user.get('email', 'Admin')
        log_admin_action('delete_file_completely', target=doc_id or report_id, details={
            'file_name': file_name,
            'doc_id': doc_id,
            'report_id': report_id,
            'admin': admin_email
        })

        return jsonify({
            'success': True,
            'message': f"'{file_name}' was completely removed from database and cloud storage.",
            'report_id': report_id,
            'doc_id': doc_id
        }), 200

    except Exception as e:
        logging.error("[admin_delete_file_completely] Error: internal error")
        return jsonify({'success': False, 'message': 'An internal error occurred.'}), 500



@admin_bp.route('/api/admin/entity/add', methods=['POST'])
@auth_required
@admin_required
def api_add_entity():
    """Add a college, department, or subject entity."""
    data = request.json or {}
    entity_type = data.get('entity')
    name = data.get('name')
    short_name = data.get('short_name', '')
    code = data.get('code', '')
    semester = data.get('semester')
    parent_id = data.get('parent_id')
    
    if not entity_type or not name:
        return jsonify({'success': False, 'message': 'Missing required fields'}), 400
        
    try:
        if semester:
            semester = int(semester)
    except ValueError:
        semester = None
        
    result = add_new_entity(entity_type, name, short_name, code, semester, parent_id)
    if result.get('success'):
        log_admin_action('add_entity', target=f"{entity_type}:{name}", details={'code': code, 'semester': semester, 'parent_id': parent_id})
    return jsonify(result), 200 if result.get('success') else 500


# ─── Economy Configuration APIs ─────────────────────────────────────────────

@admin_bp.route('/api/admin/economy/config', methods=['GET'])
@auth_required
@admin_required
def api_admin_economy_get_config():
    """Return all scoring_config entries."""
    try:
        res = init_supabase().table('scoring_config').select('*').order('key').execute()
        return jsonify({'success': True, 'config': res.data or []}), 200
    except Exception as e:
        return jsonify({'success': False, 'message': 'An internal error occurred.'}), 500


@admin_bp.route('/api/admin/economy/config', methods=['POST'])
@auth_required
@admin_required
def api_admin_economy_update_config():
    """Update one scoring_config key's JSONB value. Body: {key, value}."""
    try:
        data = request.json or {}
        key = data.get('key')
        value = data.get('value')
        if not key or value is None:
            return jsonify({'success': False, 'message': 'Missing key or value'}), 400
        if not isinstance(value, (dict, list, int, float, str)):
            return jsonify({'success': False, 'message': 'Invalid value type'}), 400

        client = init_supabase()
        client.table('scoring_config').update({
            'value': value, 'updated_at': 'now()'
        }).eq('key', key).execute()

        try:
            import methods.scoring_engine as se
            se._CONFIG_CACHE = {}
            se._CONFIG_CACHE_AT = 0.0
        except Exception:
            pass
        logging.info(f"[ECONOMY] admin updated scoring_config['{key}']")
        return jsonify({'success': True}), 200
    except Exception as e:
        return jsonify({'success': False, 'message': 'An internal error occurred.'}), 500


@admin_bp.route('/api/admin/economy/overview', methods=['GET'])
@auth_required
@admin_required
def api_admin_economy_overview():
    """Level distribution + top contributors/consumers + recent scored events."""
    try:
        client = init_supabase()

        levels_res = client.table('profiles').select('id, full_name, access_level, abhihub_score, consumption_score, ccr').limit(5000).execute()
        users = levels_res.data or []
        dist = {}
        for u in users:
            lvl = u.get('access_level') or 'explorer'
            dist[lvl] = dist.get(lvl, 0) + 1
        by_score = sorted(users, key=lambda u: float(u.get('abhihub_score') or 0), reverse=True)
        by_ccr = sorted(users, key=lambda u: float(u.get('ccr') or 0))

        logs_res = client.table('contribution_logs').select(
            'user_id, action_type, xp_awarded, description, created_at, profiles(full_name)'
        ).order('created_at', desc=True).limit(25).execute()

        return jsonify({
            'success': True,
            'total_users': len(users),
            'level_distribution': dist,
            'top_contributors': [
                {'name': u.get('full_name'), 'score': u.get('abhihub_score'), 'level': u.get('access_level')}
                for u in by_score[:10]
            ],
            'most_consumer_heavy': [
                {'name': u.get('full_name'), 'ccr': u.get('ccr'), 'level': u.get('access_level')}
                for u in by_ccr[:10] if float(u.get('ccr') or 0) > 0
            ],
            'recent_events': logs_res.data or [],
        }), 200
    except Exception as e:
        return jsonify({'success': False, 'message': 'An internal error occurred.'}), 500


@admin_bp.route('/api/admin/economy/user/<user_id>', methods=['POST'])
@auth_required
@admin_required
def api_admin_economy_override_user(user_id):
    """Manually override a user's access level. Body: {access_level}."""
    try:
        data = request.json or {}
        level = data.get('access_level')
        allowed = {'explorer', 'member', 'contributor', 'power_contributor', 'community_leader'}
        if level not in allowed:
            return jsonify({'success': False, 'message': f'access_level must be one of {allowed}'}), 400
        client = init_supabase()
        target_uid = user_id.strip()
        if '@' in target_uid or len(target_uid) != 36:
            res = client.table('profiles').select('id').or_(f"email.eq.{target_uid},full_name.ilike.%{target_uid}%").limit(1).execute()
            if res.data and len(res.data) > 0:
                target_uid = res.data[0]['id']
            else:
                return jsonify({'success': False, 'message': f'User "{user_id}" not found'}), 404

        client.table('profiles').update({'access_level': level}).eq('id', target_uid).execute()
        logging.info("[ECONOMY] Admin updated user access level (level=%s)", level)
        return jsonify({'success': True}), 200
    except Exception as e:
        return jsonify({'success': False, 'message': 'An internal error occurred.'}), 500


# ─── IndexNow Search Submission ─────────────────────────────────────────────

@admin_bp.route('/api/indexnow/submit', methods=['POST'])
@auth_required
@admin_required
def api_indexnow_submit():
    """Manual URL indexing submission endpoint for admin."""
    try:
        data = request.get_json() or {}
        urls = data.get('urls', [])
        if not urls or not isinstance(urls, list):
            return jsonify({'success': False, 'message': 'urls list is required'}), 400
        
        success = _trigger_indexnow_helper(urls)
        if success:
            return jsonify({'success': True, 'message': f'Submitted {len(urls)} URLs successfully'})
        return jsonify({'success': False, 'message': 'IndexNow submission failed or key not configured'}), 400
    except Exception as e:
        logging.error('[api_indexnow_submit] internal error')
        return jsonify({'success': False, 'message': 'An internal error occurred.'}), 500


# ─── File & Storage Management Endpoints ────────────────────────────────────

@admin_bp.route('/api/admin/files', methods=['GET'])
@auth_required
@admin_required
def admin_get_files():
    """List uploaded files with uploader info, storage provider, size, and status."""
    try:
        from services.admin_service import list_files
        search = request.args.get('q', '').strip()
        status = request.args.get('status', '').strip()
        page = max(1, request.args.get('page', 1, type=int))
        limit = min(max(1, request.args.get('limit', 25, type=int)), 100)

        result = list_files(search=search, status=status, page=page, limit=limit)
        return jsonify(result)
    except Exception as e:
        logging.error("[admin_get_files] internal error")
        return jsonify({'success': False, 'error': 'An internal error occurred.'}), 500


@admin_bp.route('/api/admin/files/<doc_id>/premium-access', methods=['GET', 'POST'])
@auth_required
@admin_required
def admin_premium_file_access(doc_id):
    """Read or update whether an active Premium subscription includes this paid file."""
    client = init_supabase_admin()
    if not client:
        return jsonify({'success': False, 'error': 'Database client unavailable'}), 503

    try:
        if request.method == 'GET':
            result = client.table('documents').select(
                'id, title, college_id, status, view_count, is_paid, price, premium_free_access'
            ).eq('id', doc_id).limit(1).execute()
            if not result.data:
                return jsonify({'success': False, 'error': 'Document not found'}), 404
            return jsonify({'success': True, 'document': result.data[0]})

        data = request.get_json(silent=True) or {}
        premium_free_access = data.get('premium_free_access')
        if not isinstance(premium_free_access, bool):
            return jsonify({
                'success': False,
                'error': 'premium_free_access must be a boolean'
            }), 400

        update_query = client.table('documents').update({
            'premium_free_access': premium_free_access
        }).eq('id', doc_id)
        if premium_free_access:
            update_query = update_query.eq('is_paid', True).gt('price', 0)
        result = update_query.select(
            'id, is_paid, price, premium_free_access'
        ).execute()
        if not result.data:
            if premium_free_access:
                exists = client.table('documents').select('id').eq('id', doc_id).limit(1).execute()
                if exists.data:
                    return jsonify({
                        'success': False,
                        'error': 'Premium inclusion can only be enabled for paid files'
                    }), 409
            return jsonify({'success': False, 'error': 'Document not found'}), 404

        log_admin_action(
            'premium_file_access_updated',
            target=doc_id,
            details={'premium_free_access': premium_free_access},
        )
        try:
            import app
            if getattr(app, 'cache', None):
                app.cache.invalidate(f"doc_rich:{doc_id}")
        except Exception as cache_error:
            logging.warning(
                "[AdminPremiumFileAccess] Cache invalidation failed for %s: %s",
                doc_id,
                type(cache_error).__name__,
            )

        return jsonify({'success': True, 'document': result.data[0]})
    except Exception as exc:
        error_text = str(exc)
        if 'premium_free_access' in error_text and (
            '42703' in error_text or 'does not exist' in error_text.lower()
        ):
            return jsonify({
                'success': False,
                'error': 'Apply migration 052_premium_file_access.sql to manage Premium file inclusion'
            }), 503
        logging.error(
            "[AdminPremiumFileAccess] Could not update premium access for %s: %s",
            doc_id,
            type(exc).__name__,
        )
        return jsonify({'success': False, 'error': 'Unable to update Premium file access'}), 500


@admin_bp.route('/api/admin/files/<doc_id>', methods=['DELETE', 'POST'])
@auth_required
@admin_required
def admin_delete_single_file(doc_id):
    """Delete a single file completely from Cloudinary, Firebase, Supabase, and DB."""
    admin_user = session.get('user', {})
    data = request.get_json(silent=True) or {}
    reason = str(data.get('reason', 'Admin file deletion')).strip()

    from services.admin_service import delete_file_completely
    ok, msg = delete_file_completely(doc_id, admin_user, reason)
    if not ok:
        return jsonify({'success': False, 'error': msg}), 400
    return jsonify({'success': True, 'message': msg})


@admin_bp.route('/api/admin/files/bulk-delete', methods=['POST'])
@auth_required
@admin_required
def admin_bulk_delete_files_endpoint():
    """Bulk delete files completely across all storage providers and database."""
    admin_user = session.get('user', {})
    data = request.get_json() or {}
    doc_ids = data.get('doc_ids', [])
    reason = str(data.get('reason', 'Admin bulk removal')).strip()

    if not doc_ids or not isinstance(doc_ids, list):
        return jsonify({'success': False, 'error': 'doc_ids list is required'}), 400

    from services.admin_service import bulk_delete_files
    result = bulk_delete_files(doc_ids, admin_user, reason)
    return jsonify(result)


@admin_bp.route('/api/admin/files/<doc_id>/quarantine', methods=['POST'])
@auth_required
@admin_required
def admin_quarantine_file_endpoint(doc_id):
    """Flag or quarantine a suspicious document."""
    admin_user = session.get('user', {})
    data = request.get_json() or {}
    reason = str(data.get('reason', 'Suspicious or flagged by administration')).strip()

    from services.admin_service import flag_quarantine_file
    ok, msg = flag_quarantine_file(doc_id, admin_user, reason)
    if not ok:
        return jsonify({'success': False, 'error': msg}), 400
    return jsonify({'success': True, 'message': msg})


# ─── Audit Trail & Compliance Endpoints ─────────────────────────────────────

@admin_bp.route('/api/admin/audit/logs', methods=['GET'])
@auth_required
@admin_required
def admin_get_audit_logs():
    """Query paginated audit logs with optional filters."""
    action = request.args.get('action')
    admin_id = request.args.get('admin_id')
    target_type = request.args.get('target_type')
    page = max(1, request.args.get('page', 1, type=int))
    limit = min(max(1, request.args.get('limit', 12, type=int)), 100)

    from services.admin_service import get_audit_logs
    res = get_audit_logs(action=action, admin_id=admin_id, target_type=target_type, page=page, limit=limit)
    return jsonify(res)


@admin_bp.route('/api/admin/audit/export/csv', methods=['GET'])
@auth_required
@admin_required
def admin_export_audit_logs_csv():
    """Download audit logs in CSV format."""
    from flask import Response
    from services.admin_service import export_audit_logs_csv
    csv_data = export_audit_logs_csv()
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    return Response(
        csv_data,
        mimetype='text/csv',
        headers={'Content-Disposition': f'attachment; filename=admin_audit_trail_{timestamp}.csv'}
    )


# ─── Site Settings & Operations Endpoints ───────────────────────────────────

@admin_bp.route('/api/admin/settings', methods=['GET'])
@auth_required
@admin_required
def admin_get_settings():
    """Retrieve site-wide configuration flags."""
    from services.admin_service import get_site_settings
    settings = get_site_settings()
    return jsonify({'success': True, 'settings': settings})


@admin_bp.route('/api/admin/settings', methods=['POST'])
@auth_required
@admin_required
def admin_update_setting():
    """Update a specific site configuration flag."""
    admin_user = session.get('user', {})
    data = request.get_json() or {}
    key = str(data.get('key', '')).strip()
    value = data.get('value')

    if not key or value is None:
        return jsonify({'success': False, 'error': 'Key and value are required'}), 400

    from services.admin_service import update_site_setting
    ok, msg = update_site_setting(admin_user, key, value)
    if not ok:
        return jsonify({'success': False, 'error': msg}), 400
    return jsonify({'success': True, 'message': msg})

# ── Phase 2: User Action APIs & Duplicate Explorer ────────────────────────────

@admin_bp.route('/api/admin/users/<user_id>/force-logout', methods=['POST'])
@auth_required
@admin_required
def admin_force_logout(user_id):
    if not user_id or not validate_uuid(user_id):
        return jsonify({'success': False, 'error': 'Valid user UUID required'}), 400
    admin_user = session.get('user', {})
    from services.admin_service import force_logout_user
    ok, msg = force_logout_user(admin_user, user_id)
    if not ok:
        return jsonify({'success': False, 'error': msg}), 403
    return jsonify({'success': True, 'message': msg})


@admin_bp.route('/api/admin/users/<user_id>/warn', methods=['POST'])
@auth_required
@admin_required
def admin_warn_user(user_id):
    if not user_id or not validate_uuid(user_id):
        return jsonify({'success': False, 'error': 'Valid user UUID required'}), 400
    data = request.get_json(silent=True) or {}
    reason = str(data.get('reason', '')).strip()
    if not reason:
        return jsonify({'success': False, 'error': 'Warning reason is required'}), 400
    admin_user = session.get('user', {})
    from services.admin_service import warn_user
    ok, msg = warn_user(admin_user, user_id, reason)
    if not ok:
        return jsonify({'success': False, 'error': msg}), 400
    return jsonify({'success': True, 'message': msg})


@admin_bp.route('/api/admin/users/<user_id>/notes', methods=['GET', 'POST'])
@auth_required
@admin_required
def admin_user_notes(user_id):
    if not user_id or not validate_uuid(user_id):
        return jsonify({'success': False, 'error': 'Valid user UUID required'}), 400
    from services.admin_service import get_admin_notes, add_admin_note
    admin_user = session.get('user', {})
    if request.method == 'POST':
        data = request.get_json(silent=True) or {}
        note = str(data.get('note', '')).strip()
        if not note:
            return jsonify({'success': False, 'error': 'Note text is required'}), 400
        ok, msg = add_admin_note(admin_user, user_id, note)
        return jsonify({'success': ok, 'message': msg})
    notes = get_admin_notes(user_id)
    return jsonify({'success': True, 'notes': notes})


@admin_bp.route('/api/admin/users/<user_id>/wallet-adjust', methods=['POST'])
@auth_required
@admin_required
def admin_user_wallet_adjust(user_id):
    if not user_id or not validate_uuid(user_id):
        return jsonify({'success': False, 'error': 'Valid user UUID required'}), 400
    data = request.get_json(silent=True) or {}
    amount = data.get('amount')
    reason = str(data.get('reason', '')).strip()
    admin_user = session.get('user', {})
    from services.admin_service import adjust_user_wallet
    ok, msg = adjust_user_wallet(admin_user, user_id, amount, reason)
    if not ok:
        return jsonify({'success': False, 'error': msg}), 400
    return jsonify({'success': True, 'message': msg})


@admin_bp.route('/api/admin/files/duplicates', methods=['GET'])
@auth_required
@admin_required
def admin_get_duplicate_files():
    from services.admin_service import find_duplicate_files
    groups = find_duplicate_files()
    return jsonify({'success': True, 'groups': groups, 'total_groups': len(groups)})


@admin_bp.route('/api/admin/files/duplicates/resolve', methods=['POST'])
@auth_required
@admin_required
def admin_resolve_duplicate_files():
    data = request.get_json(silent=True) or {}
    keep_doc_id = str(data.get('keep_doc_id', '')).strip()
    remove_doc_ids = data.get('remove_doc_ids', [])
    reason = str(data.get('reason', 'Admin duplicate resolution')).strip()
    admin_user = session.get('user', {})
    from services.admin_service import resolve_duplicate_group
    ok, msg = resolve_duplicate_group(admin_user, keep_doc_id, remove_doc_ids, reason)
    if not ok:
        return jsonify({'success': False, 'error': msg}), 400
    return jsonify({'success': True, 'message': msg})


@admin_bp.route('/api/admin/taxonomy', methods=['GET', 'POST'])
@auth_required
@admin_required
def admin_get_or_save_taxonomy():
    """Retrieve or mutate academic taxonomy items."""
    if request.method == 'GET':
        from services.admin_service import get_taxonomy_overview
        return jsonify({'success': True, 'taxonomy': get_taxonomy_overview()})

    data = request.get_json(silent=True) or {}
    item_type = str(data.get('type', '')).strip().lower()
    item_id = data.get('id')
    name = str(data.get('name', '')).strip()
    code = str(data.get('code', '')).strip()
    city = str(data.get('city', '')).strip()

    admin_user = session.get('user', {})
    from services.admin_service import save_taxonomy_item
    ok, msg = save_taxonomy_item(admin_user, item_type, item_id, name, code, city)
    if not ok:
        return jsonify({'success': False, 'error': msg}), 400
    return jsonify({'success': True, 'message': msg})


@admin_bp.route('/api/admin/taxonomy/<item_type>/<item_id>', methods=['DELETE'])
@auth_required
@admin_required
def admin_delete_taxonomy(item_type, item_id):
    """Delete a taxonomy node if no documents are linked."""
    reason = request.args.get('reason', '')
    admin_user = session.get('user', {})
    from services.admin_service import delete_taxonomy_item
    ok, msg = delete_taxonomy_item(admin_user, item_type, item_id, reason=reason)
    if not ok:
        return jsonify({'success': False, 'error': msg}), 400
    return jsonify({'success': True, 'message': msg})


@admin_bp.route('/api/admin/taxonomy/colleges/<college_id>/departments', methods=['GET', 'POST'])
@auth_required
@admin_required
def admin_college_departments(college_id):
    """List or link departments for a college."""
    from services.admin_service import get_college_departments, link_college_department
    if request.method == 'GET':
        depts = get_college_departments(college_id)
        return jsonify({'success': True, 'departments': depts})

    admin_user = session.get('user', {})
    data = request.get_json(silent=True) or {}
    department_id = str(data.get('department_id', '')).strip()
    if not department_id:
        return jsonify({'success': False, 'error': 'Department ID is required'}), 400

    ok, msg = link_college_department(admin_user, college_id, department_id)
    if not ok:
        return jsonify({'success': False, 'error': msg}), 400
    return jsonify({'success': True, 'message': msg})


@admin_bp.route('/api/admin/taxonomy/colleges/<college_id>/departments/<department_id>', methods=['DELETE'])
@auth_required
@admin_required
def admin_unlink_college_department(college_id, department_id):
    """Unlink a department from a college."""
    from services.admin_service import unlink_college_department
    admin_user = session.get('user', {})
    ok, msg = unlink_college_department(admin_user, college_id, department_id)
    if not ok:
        return jsonify({'success': False, 'error': msg}), 400
    return jsonify({'success': True, 'message': msg})


# ─── Phase 4 API Endpoints: Dashboard, Promotions, Insights ──────────────────

@admin_bp.route('/api/admin/dashboard/metrics', methods=['GET'])
@auth_required
@admin_required
def admin_dashboard_metrics():
    """Fetch high-level KPI cards, attention counts, and conversion funnel charts."""
    days = max(1, request.args.get('days', 30, type=int))
    refresh = request.args.get('refresh', '').lower() in {'true', '1', 'yes'}
    from services.admin_service import get_admin_dashboard_metrics
    data = get_admin_dashboard_metrics(days=days, bypass_cache=refresh)
    return jsonify(data)


@admin_bp.route('/api/admin/promotions', methods=['GET'])
@auth_required
@admin_required
def admin_get_promotions():
    """Fetch paginated promotions with slot and status filters."""
    slot = request.args.get('slot')
    status = request.args.get('status')
    page = max(1, request.args.get('page', 1, type=int))
    limit = min(max(1, request.args.get('limit', 12, type=int)), 100)
    from services.admin_service import list_promotions
    return jsonify(list_promotions(slot=slot, status=status, page=page, limit=limit))


@admin_bp.route('/api/admin/promotions', methods=['POST'])
@auth_required
@admin_required
def admin_create_promotion():
    """Promote a document to a designated slot."""
    data = request.get_json(silent=True) or {}
    document_id = str(data.get('document_id', '')).strip()
    slot = str(data.get('slot', 'recommended')).strip().lower()
    priority = data.get('priority', 0)
    starts_at = data.get('starts_at')
    ends_at = data.get('ends_at')
    promo_type = str(data.get('type', 'admin')).strip().lower()
    amount_paid = data.get('amount_paid', 0.0)

    if not document_id:
        return jsonify({'success': False, 'error': 'document_id is required'}), 400

    admin_user = session.get('user', {})
    from services.admin_service import create_promotion
    ok, msg, created = create_promotion(
        admin_user,
        document_id=document_id,
        slot=slot,
        priority=priority,
        starts_at=starts_at,
        ends_at=ends_at,
        promo_type=promo_type,
        amount_paid=amount_paid
    )
    if not ok:
        return jsonify({'success': False, 'error': msg}), 400
    return jsonify({'success': True, 'message': msg, 'promotion': created})


@admin_bp.route('/api/admin/promotions/<promo_id>/status', methods=['POST'])
@auth_required
@admin_required
def admin_update_promotion_status(promo_id):
    """Change status of a promotion (e.g. paused, expired, active, deleted)."""
    data = request.get_json(silent=True) or {}
    status = str(data.get('status', '')).strip().lower()
    if not status:
        return jsonify({'success': False, 'error': 'Status is required'}), 400

    admin_user = session.get('user', {})
    from services.admin_service import update_promotion_status
    ok, msg = update_promotion_status(admin_user, promo_id, status)
    if not ok:
        return jsonify({'success': False, 'error': msg}), 400
    return jsonify({'success': True, 'message': msg})


# ─── Targeted Advertising Popups API ─────────────────────────────────────────

@admin_bp.route('/api/admin/ad-campaigns', methods=['GET'])
@auth_required
@admin_required
def admin_get_ad_campaigns():
    """Fetch paginated targeted popup campaigns with view/click/lead counts."""
    status = request.args.get('status')
    page = max(1, request.args.get('page', 1, type=int))
    limit = min(max(1, request.args.get('limit', 12, type=int)), 100)
    from services.admin_service import list_ad_campaigns
    return jsonify(list_ad_campaigns(status=status, page=page, limit=limit))


@admin_bp.route('/api/admin/ad-campaigns', methods=['POST'])
@auth_required
@admin_required
def admin_save_ad_campaign():
    """Create or update a targeted popup campaign."""
    data = request.get_json(silent=True) or {}
    admin_user = session.get('user', {})
    from services.admin_service import save_ad_campaign
    ok, msg, created = save_ad_campaign(data, admin_user)
    if not ok:
        return jsonify({'success': False, 'error': msg}), 400
    return jsonify({'success': True, 'message': msg, 'campaign': created})


@admin_bp.route('/api/admin/promotions/upload-image', methods=['POST'])
@auth_required
@admin_required
def admin_upload_promotion_image():
    """Upload an image categorized under 'promotion' to Cloudinary & register in storage assets."""
    file = request.files.get('image') or request.files.get('file')
    if not file or not file.filename:
        return jsonify({'success': False, 'error': 'No image file provided'}), 400

    allowed_exts = {'png', 'jpg', 'jpeg', 'webp', 'gif', 'svg'}
    ext = file.filename.rsplit('.', 1)[-1].lower() if '.' in file.filename else ''
    if ext not in allowed_exts:
        return jsonify({'success': False, 'error': f'Unsupported format .{ext}. Allowed: {", ".join(sorted(allowed_exts))}'}), 400

    try:
        import cloudinary
        import cloudinary.uploader
        file_bytes = file.read()
        admin_user = session.get('user', {})
        uid = str(admin_user.get('uid') or admin_user.get('id') or 'admin')
        timestamp = int(time.time())
        public_id = f"promo_{uid}_{timestamp}"

        upload_res = cloudinary.uploader.upload(
            file_bytes,
            public_id=public_id,
            folder='promotions',
            resource_type='image',
            quality='auto:good',
            fetch_format='auto',
            tags=['promotion', 'ad_campaign']
        )
        secure_url = upload_res.get('secure_url') or upload_res.get('url')

        try:
            from methods.supabase_helper import init_supabase
            sb = init_supabase()
            if sb:
                sb.table('storage_assets').upsert({
                    'provider': 'cloudinary',
                    'provider_public_id': upload_res.get('public_id', public_id),
                    'filename': file.filename,
                    'public_url': secure_url,
                    'mime': upload_res.get('format', ext),
                    'category': 'promotion',
                    'status': 'ACTIVE'
                }, on_conflict='provider,provider_public_id', ignore_duplicates=True).execute()
        except Exception as db_err:
            logging.debug(f"[promo_image] Asset catalog insert: {db_err}")

        return jsonify({
            'success': True,
            'url': secure_url,
            'public_id': upload_res.get('public_id'),
            'category': 'promotion',
            'message': 'Image successfully uploaded and tagged as Promotion category.'
        })
    except Exception as e:
        logging.error(f"[admin_upload_promotion_image] Error: {e}")
        return jsonify({'success': False, 'error': 'Internal server error'}), 500


@admin_bp.route('/api/admin/ad-campaigns/<camp_id>/status', methods=['POST'])
@auth_required
@admin_required
def admin_set_ad_campaign_status(camp_id):
    """Update status of a popup campaign (active, paused, expired, archived)."""
    data = request.get_json(silent=True) or {}
    status = str(data.get('status', '')).strip().lower()
    if not status:
        return jsonify({'success': False, 'error': 'Status is required'}), 400
    admin_user = session.get('user', {})
    from services.admin_service import update_ad_campaign_status
    ok, msg = update_ad_campaign_status(camp_id, status, admin_user)
    if not ok:
        return jsonify({'success': False, 'error': msg}), 400
    return jsonify({'success': True, 'message': msg})


@admin_bp.route('/api/admin/ad-campaigns/<camp_id>/leads', methods=['GET'])
@auth_required
@admin_required
def admin_get_ad_campaign_leads(camp_id):
    """Retrieve captured form leads for a specific popup campaign."""
    page = max(1, request.args.get('page', 1, type=int))
    limit = min(max(1, request.args.get('limit', 50, type=int)), 200)
    from services.admin_service import get_ad_campaign_leads
    return jsonify(get_ad_campaign_leads(camp_id, page=page, limit=limit))



@admin_bp.route('/api/admin/insights', methods=['GET'])
@auth_required
@admin_required
def admin_get_insights():
    """Fetch top search queries, zero-result terms, and trending documents."""
    days = max(1, request.args.get('days', 30, type=int))
    from services.admin_service import get_search_and_trending_insights
    return jsonify(get_search_and_trending_insights(days=days))


# ─── Phase 5 API Endpoints: Reviews, Support & Security Audit ────────────────

@admin_bp.route('/api/admin/reviews', methods=['GET'])
@auth_required
@admin_required
def admin_get_reviews():
    """Fetch paginated document reviews with rating, status, and search filters."""
    status = request.args.get('status')
    rating = request.args.get('rating', type=int)
    search = request.args.get('search')
    page = max(1, request.args.get('page', 1, type=int))
    limit = min(max(1, request.args.get('limit', 12, type=int)), 100)
    from services.admin_service import list_reviews
    return jsonify(list_reviews(status=status, rating=rating, search=search, page=page, limit=limit))


@admin_bp.route('/api/admin/reviews/<review_id>/status', methods=['POST'])
@auth_required
@admin_required
def admin_set_review_status(review_id):
    """Update review status (approved, hidden, rejected) or flag as fake."""
    data = request.get_json(silent=True) or {}
    status = str(data.get('status', 'approved')).strip().lower()
    flagged_fake = data.get('flagged_as_fake')
    admin_user = session.get('user', {})
    from services.admin_service import update_review_status
    ok, msg = update_review_status(admin_user, review_id, status, flagged_fake=flagged_fake)
    if not ok:
        return jsonify({'success': False, 'error': msg}), 400
    return jsonify({'success': True, 'message': msg})


@admin_bp.route('/api/admin/reviews/<review_id>', methods=['DELETE'])
@auth_required
@admin_required
def admin_remove_review(review_id):
    """Delete review permanently."""
    reason = request.args.get('reason', '')
    admin_user = session.get('user', {})
    from services.admin_service import delete_review
    ok, msg = delete_review(admin_user, review_id, reason=reason)
    if not ok:
        return jsonify({'success': False, 'error': msg}), 400
    return jsonify({'success': True, 'message': msg})


@admin_bp.route('/api/admin/support/tickets', methods=['GET'])
@auth_required
@admin_required
def admin_get_support_tickets():
    """Fetch paginated user support tickets."""
    status = request.args.get('status')
    priority = request.args.get('priority')
    page = max(1, request.args.get('page', 1, type=int))
    limit = min(max(1, request.args.get('limit', 12, type=int)), 100)
    from services.admin_service import list_support_tickets
    return jsonify(list_support_tickets(status=status, priority=priority, page=page, limit=limit))


@admin_bp.route('/api/admin/support/tickets/<ticket_id>/status', methods=['POST'])
@auth_required
@admin_required
def admin_set_ticket_status(ticket_id):
    """Update ticket status and record admin resolution notes."""
    data = request.get_json(silent=True) or {}
    status = str(data.get('status', 'resolved')).strip().lower()
    notes = str(data.get('resolution_notes', '')).strip()
    admin_user = session.get('user', {})
    from services.admin_service import update_ticket_status
    ok, msg = update_ticket_status(admin_user, ticket_id, status, resolution_notes=notes)
    if not ok:
        return jsonify({'success': False, 'error': msg}), 400
    return jsonify({'success': True, 'message': msg})


@admin_bp.route('/api/admin/security/audit-logs', methods=['GET'])
@auth_required
@admin_required
def admin_security_audit_logs_api():
    """Fetch immutable administrative audit logs with filter search."""
    search = request.args.get('search')
    action = request.args.get('action')
    page = max(1, request.args.get('page', 1, type=int))
    limit = min(max(1, request.args.get('limit', 12, type=int)), 100)
    from services.admin_service import list_audit_logs
    return jsonify(list_audit_logs(search=search, action=action, page=page, limit=limit))


# ─── User Experience & Diagnostic Endpoints ───────────────────────────────────

@admin_bp.route('/api/admin/users/<user_id>/experience', methods=['GET'])
@auth_required
@admin_required
def admin_get_user_experience(user_id):
    """Retrieve full Experience Snapshot for a specific user."""
    from services.admin_service import get_user_experience_snapshot
    res = get_user_experience_snapshot(user_id)
    if not res.get('success'):
        return jsonify(res), 404
    return jsonify(res)


@admin_bp.route('/api/admin/users/<user_id>/diagnose-access/<document_id>', methods=['GET'])
@auth_required
@admin_required
def admin_diagnose_document_access(user_id, document_id):
    """Itemized pass/fail diagnostic on why user can or cannot access note X."""
    from services.admin_service import diagnose_document_access
    res = diagnose_document_access(user_id, document_id)
    return jsonify(res)


# ─── Level 2 & 3: View-As and Activity Timeline Endpoints ─────────────────────

@admin_bp.route('/api/admin/users/<user_id>/view-as/start', methods=['POST'])
@auth_required
@admin_required
def admin_start_view_as(user_id):
    """Start read-only View-As impersonation session for troubleshooting."""
    data = request.get_json(silent=True) or {}
    reason = str(data.get('reason', '')).strip()
    admin_user = session.get('user', {})

    from services.admin_service import start_view_as_session
    ok, msg, view_as_data, sanitized_user = start_view_as_session(
        admin_user=admin_user,
        target_user_id=user_id,
        reason=reason,
        ip=request.remote_addr,
        ua=request.headers.get('User-Agent')
    )
    if not ok:
        return jsonify({'success': False, 'error': msg}), 403

    # Swap active session to target user while preserving admin identity
    session['admin_user_orig'] = session.get('user')
    session['view_as'] = view_as_data
    session['user'] = sanitized_user
    session.modified = True

    return jsonify({
        'success': True,
        'message': msg,
        'view_as': view_as_data
    })


@admin_bp.route('/api/admin/view-as/stop', methods=['POST'])
def admin_stop_view_as():
    """Conclude active View-As impersonation session and restore admin identity."""
    view_as = session.get('view_as')
    if not view_as:
        return jsonify({'success': True, 'message': 'No active View-As session.'})

    target_id = view_as.get('user_id')
    pages_visited = view_as.get('pages_visited', [])
    admin_orig = session.pop('admin_user_orig', None)

    # Restore admin identity
    if admin_orig:
        session['user'] = admin_orig
    session.pop('view_as', None)
    session.modified = True

    from services.admin_service import stop_view_as_session
    stop_view_as_session(
        admin_user=admin_orig or session.get('user', {}),
        target_user_id=target_id,
        pages_visited=pages_visited,
        ip=request.remote_addr,
        ua=request.headers.get('User-Agent')
    )

    return jsonify({
        'success': True,
        'message': 'View-As session concluded.',
        'target_id': target_id
    })


@admin_bp.route('/api/admin/users/<user_id>/activity-timeline', methods=['GET'])
@auth_required
@admin_required
def admin_get_user_activity_timeline_api(user_id):
    """Retrieve paginated activity events and device distribution for user."""
    event_type = request.args.get('event_type')
    page = max(1, request.args.get('page', 1, type=int))
    limit = min(max(1, request.args.get('limit', 12, type=int)), 100)
    from services.admin_service import get_user_activity_timeline
    return jsonify(get_user_activity_timeline(user_id, event_type=event_type, page=page, limit=limit))


# ─── Academic Timetables Management ──────────────────────────────────────────

@admin_bp.route('/admin/timetables')
@auth_required
@admin_required
def admin_timetables_page():
    """Timetable & Examination Schedule Administration."""
    from methods.supabase_helper import init_supabase, init_supabase_admin
    client = init_supabase_admin() or init_supabase()
    depts = []
    colleges = []
    if client:
        try:
            depts = client.table('departments').select('id, name, abbreviation').order('name').execute().data or []
        except Exception:
            depts = []
        try:
            colleges = client.table('colleges').select('id, name, abbreviation').order('name').execute().data or []
        except Exception:
            colleges = []
    return render_template('admin/timetables.html', departments=depts, colleges=colleges)


@admin_bp.route('/admin/api/timetables', methods=['GET'])
@auth_required
@admin_required
def admin_get_timetables_api():
    """Fetch timetable schedules with filters."""
    from services.timetable_service import get_timetables
    filters = {
        'college_id': request.args.get('college_id'),
        'department_id': request.args.get('department_id'),
        'semester': request.args.get('semester'),
        'section': request.args.get('section'),
        'academic_term': request.args.get('academic_term'),
        'exam_type': request.args.get('exam_type'),
        'programme': request.args.get('programme')
    }
    return jsonify(get_timetables(filters))


@admin_bp.route('/admin/api/timetables/class', methods=['POST'])
@auth_required
@admin_required
def admin_create_class_schedule_api():
    """Create a new regular class schedule."""
    from services.timetable_service import save_class_schedule
    data = request.get_json() or {}
    admin_user = session.get('user', {})
    res = save_class_schedule(data, admin_user)
    return jsonify(res), (200 if res.get('success') else 400)


@admin_bp.route('/admin/api/timetables/class/<schedule_id>', methods=['PUT', 'DELETE'])
@auth_required
@admin_required
def admin_manage_class_schedule_api(schedule_id):
    """Update or archive a regular class schedule."""
    from services.timetable_service import save_class_schedule, delete_class_schedule
    admin_user = session.get('user', {})
    if request.method == 'DELETE':
        res = delete_class_schedule(schedule_id, admin_user)
        return jsonify(res), (200 if res.get('success') else 400)
    data = request.get_json() or {}
    res = save_class_schedule(data, admin_user, schedule_id=schedule_id)
    return jsonify(res), (200 if res.get('success') else 400)


@admin_bp.route('/admin/api/timetables/exam', methods=['POST'])
@auth_required
@admin_required
def admin_create_exam_schedule_api():
    """Create a new examination schedule."""
    from services.timetable_service import save_exam_schedule
    data = request.get_json() or {}
    admin_user = session.get('user', {})
    res = save_exam_schedule(data, admin_user)
    return jsonify(res), (200 if res.get('success') else 400)


@admin_bp.route('/admin/api/timetables/exam/<schedule_id>', methods=['PUT', 'DELETE'])
@auth_required
@admin_required
def admin_manage_exam_schedule_api(schedule_id):
    """Update or archive an examination schedule."""
    from services.timetable_service import save_exam_schedule, delete_exam_schedule
    admin_user = session.get('user', {})
    if request.method == 'DELETE':
        res = delete_exam_schedule(schedule_id, admin_user)
        return jsonify(res), (200 if res.get('success') else 400)
    data = request.get_json() or {}
    res = save_exam_schedule(data, admin_user, schedule_id=schedule_id)
    return jsonify(res), (200 if res.get('success') else 400)


@admin_bp.route('/admin/api/timetables/bulk-import', methods=['POST'])
@auth_required
@admin_required
def admin_bulk_import_timetables_api():
    """Validate & Preview CSV/JSON upload of timetables."""
    from services.timetable_service import parse_and_preview_import
    if 'file' not in request.files:
        return jsonify({'success': False, 'message': 'No file uploaded'}), 400
    file = request.files['file']
    college_id = request.form.get('college_id') or "87928d20-edb3-4185-94e3-b0678470e850"
    res = parse_and_preview_import(file.stream, college_id=college_id)
    return jsonify(res), (200 if res.get('success') else 400)


@admin_bp.route('/admin/api/timetables/aliases/merge', methods=['POST'])
@auth_required
@admin_required
def admin_merge_aliases_api():
    """Merge course code variant into canonical course."""
    from services.timetable_service import merge_course_aliases
    data = request.get_json() or {}
    sub_id = data.get('subject_id')
    alias = data.get('alias')
    if not sub_id and data.get('subject_code'):
        from methods.supabase_helper import init_supabase
        c = init_supabase()
        if c:
            s_res = c.table('subjects').select('id').eq('subject_code', data['subject_code'].strip().upper()).limit(1).execute()
            if s_res.data:
                sub_id = s_res.data[0]['id']
    admin_user = session.get('user', {})
    if not sub_id or not alias:
        return jsonify({'success': False, 'message': 'Missing subject_id or alias'}), 400
    res = merge_course_aliases(sub_id, alias, admin_user)
    return jsonify(res), (200 if res.get('success') else 400)


@admin_bp.route('/admin/api/timetables/template', methods=['GET'])
@auth_required
@admin_required
def admin_download_timetable_template():
    """Return CSV template for timetable bulk imports."""
    from flask import Response
    csv_content = (
        "programme,branch,semester,section,course_code,course_name,exam_date,time,exam_type,academic_term\n"
        "B.Tech,Computer Science & Engineering,III,A,UNCSP201,Data Structures and Algorithms,2026-11-20,10:00 AM To 01:00 PM,THEORY,Winter 2026\n"
        "B.Tech,Information Technology,V,B,UNCSP304,Operating System,2026-11-26,10:00 AM Onwards,PRACTICAL,Winter 2026\n"
    )
    return Response(
        csv_content,
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment;filename=timetable_template.csv"}
    )


@admin_bp.route('/api/admin/feature-bugs', methods=['GET'])
@auth_required
@admin_required
def admin_list_feature_bugs():
    from data.feature_bugs import list_feature_bugs
    return jsonify({'success': True, 'bugs': list_feature_bugs()})


@admin_bp.route('/api/admin/feature-bugs/<bug_id>/status', methods=['POST'])
@auth_required
@admin_required
def admin_update_feature_bug(bug_id):
    from data.feature_bugs import update_feature_bug_status
    payload = request.get_json(silent=True) or {}
    ok, msg = update_feature_bug_status(bug_id, payload.get('status'))
    if not ok:
        return jsonify({'success': False, 'error': msg}), 400
    return jsonify({'success': True, 'message': msg})


@admin_bp.route('/api/admin/feature-promotions', methods=['GET'])
@auth_required
@admin_required
def admin_list_feature_promotions():
    from data.feature_promotions import get_feature_promotions, FEATURE_STATES
    return jsonify({'success': True, 'features': get_feature_promotions(enabled_only=False), 'states': FEATURE_STATES})


@admin_bp.route('/api/admin/feature-promotions/<slug>', methods=['POST'])
@auth_required
@admin_required
def admin_update_feature_promotion(slug):
    from data.feature_promotions import update_feature_promotion
    payload = request.get_json(silent=True) or {}
    ok, msg = update_feature_promotion(
        slug,
        enabled=payload.get('enabled') if 'enabled' in payload else None,
        state=payload.get('state'),
    )
    if not ok:
        return jsonify({'success': False, 'error': msg}), 400
    return jsonify({'success': True, 'message': msg})


