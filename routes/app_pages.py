import os
import re
import json
import logging
from datetime import datetime, timedelta
from flask import (
    Blueprint, render_template, session, request, redirect, url_for,
    flash, current_app, jsonify
)
from routes.auth import auth_required
from routes.seo import sitemap_page
from methods.supabase_helper import (
    get_student_profile, get_all_colleges, get_all_branches,
    create_or_update_student_profile, get_user_file_history,
    get_reputation_stats, get_user_notifications, get_peer_recommended_files,
    get_dashboard_summary_data, get_onboarding_status, init_supabase, init_supabase_admin, validate_uuid
)

app_pages_bp = Blueprint('app_pages', __name__)


@app_pages_bp.route('/dashboard', endpoint='dashboard')
@app_pages_bp.route('/dashboard/')
def redirect_dashboard():
    if 'user' not in session:
        return redirect('/login?next=/dashboard')
    return redirect(url_for('app_pages.home'), code=302)


@app_pages_bp.route('/home')
@auth_required
def home():
    """Home for authenticated users (cached summary architecture)."""
    import app

    user_info = session.get('user', {})
    current_user_id = user_info.get('uid')

    # 1. Fetch user profile & college
    user_data = None
    profile_data = {}
    file_history = []
    bookmarked_files = []
    college_name = ''
    cache = None
    try:
        from cache_manager import get_cache
        cache = get_cache()
    except Exception:
        pass

    if 'user' in session:
        user_name = user_info.get('name', '')
        user_email = user_info.get('email', '')
        user_id = user_info.get('uid', '')
        if user_id and not validate_uuid(str(user_id)):
            user_id = ''

        user_files = []
        user_notes_count = 0
        user_papers_count = 0
        user_practicals_count = 0
        user_subjects = set()

        uploads_c_key = f"home:uploads:{user_id}"
        cached_uploads, _ = cache.l1.get(uploads_c_key) if cache else (None, False)
        if cached_uploads is not None:
            user_files, user_notes_count, user_papers_count, user_practicals_count, user_subjects = cached_uploads
        elif user_id:
            try:
                client = init_supabase()
                if client:
                    u_res = client.table('documents').select(
                        'id, title, document_category, file_type, file_url, price, is_paid, created_at, view_count, status, subjects(name, subject_code), profiles!documents_uploader_id_fkey(full_name, subscription_tier, subscription_expires_at), colleges(abbreviation)'
                    ).eq('uploader_id', user_id).order('created_at', desc=True).limit(50).execute()
                    for d in (u_res.data or []):
                        cat = (d.get('document_category') or '').lower()
                        ft = (d.get('file_type') or '').lower()
                        if cat in ('notes', 'note', 'imp questions', 'imp_questions') or ft == 'notes':
                            user_notes_count += 1
                        elif cat in ('pyq', 'papers', 'paper') or ft in ('pyq', 'papers'):
                            user_papers_count += 1
                        elif cat == 'practical' or ft == 'practical':
                            user_practicals_count += 1
                        subj_data = d.get('subjects') or {}
                        subj = subj_data.get('name') if isinstance(subj_data, dict) else ''
                        if subj:
                            user_subjects.add(subj)
                        norm_doc = dict(d)
                        norm_doc.update({
                            'record_id': d.get('id'),
                            'document_id': d.get('id'),
                            'file-name': d.get('title') or 'Document',
                            'file_name': d.get('title') or 'Document',
                            'title': d.get('title') or 'Document',
                            'type': cat or 'papers',
                            'document_category': cat or 'papers',
                            'subject': subj or 'General',
                            'subject_name': subj or 'General',
                            'view_count': d.get('view_count', 0),
                            'date': (d.get('created_at') or '')[:10],
                            'price_inr': d.get('price', 0)
                        })
                        user_files.append(norm_doc)
                    from methods.supabase_helper import attach_ocr_flags
                    attach_ocr_flags(user_files, client=client)
                    if cache:
                        cache.l1.set(uploads_c_key, (user_files, user_notes_count, user_papers_count, user_practicals_count, user_subjects), ttl=300)
            except Exception as e:
                logging.warning(f"[Dashboard] Error fetching user uploads: {e}")
        user_uploads_count = len(user_files)
        purchased_files = []
        purch_c_key = f"home:purchased:{user_id}"
        cached_purch, _ = cache.l1.get(purch_c_key) if cache else (None, False)
        if cached_purch is not None:
            purchased_files = cached_purch
        else:
            purchased_doc_ids = []
            try:
                from data.transactions import TRANSACTIONS_FILE
                if os.path.exists(TRANSACTIONS_FILE):
                    with open(TRANSACTIONS_FILE, 'r', encoding='utf-8') as tf:
                        all_tx = json.load(tf)
                        for tx in all_tx.values():
                            if tx.get('status') in ['completed', 'verified'] and str(tx.get('user_id') or '') == str(user_id):
                                d_id = tx.get('document_id') or tx.get('doc_id')
                                if not d_id and tx.get('admin_notes'):
                                    m = re.search(r'doc_id=([a-f0-9\-]+)', str(tx.get('admin_notes')))
                                    if m:
                                        d_id = m.group(1)
                                if d_id and d_id not in purchased_doc_ids:
                                    purchased_doc_ids.append(d_id)
            except Exception:
                pass

            if purchased_doc_ids:
                try:
                    client = init_supabase()
                    if client:
                        p_res = client.table('documents').select(
                            'id, title, document_category, file_type, file_url, price, is_paid, view_count, subjects(name, subject_code), profiles!documents_uploader_id_fkey(full_name, subscription_tier, subscription_expires_at), colleges(abbreviation)'
                        ).in_('id', purchased_doc_ids[:8]).execute()
                        purchased_files = []
                        for p in (p_res.data or []):
                            np = dict(p)
                            np.update({
                                'record_id': p.get('id'),
                                'document_id': p.get('id'),
                                'file-name': p.get('title'),
                                'file_name': p.get('title'),
                                'price_inr': p.get('price', 0)
                            })
                            purchased_files.append(np)
                        from methods.supabase_helper import attach_ocr_flags
                        attach_ocr_flags(purchased_files, client=client)
                        if cache:
                            cache.l1.set(purch_c_key, purchased_files, ttl=300)
                except Exception as e:
                    logging.warning(f"[Dashboard] Error fetching purchased files: {e}")
            elif cache and user_id:
                cache.l1.set(purch_c_key, [], ttl=300)

        bm_c_key = f"home:bookmarks:{user_id}"
        cached_bm, _ = cache.l1.get(bm_c_key) if cache else (None, False)
        if cached_bm is not None:
            bookmarked_files = cached_bm
        elif user_id:
            try:
                client = init_supabase()
                if client:
                    bm_res = client.table('bookmarks').select('document_id').eq('user_id', user_id).limit(8).execute()
                    bm_ids = [r['document_id'] for r in (bm_res.data or []) if r.get('document_id')]
                    if bm_ids:
                        b_docs = client.table('documents').select(
                            'id, title, document_category, file_type, file_url, price, is_paid, view_count, subjects(name, subject_code), profiles!documents_uploader_id_fkey(full_name, subscription_tier, subscription_expires_at), colleges(abbreviation)'
                        ).in_('id', bm_ids).execute()
                        for p in (b_docs.data or []):
                            np = dict(p)
                            np.update({'record_id': p.get('id'), 'document_id': p.get('id'), 'file-name': p.get('title'), 'file_name': p.get('title'), 'price_inr': p.get('price', 0)})
                            bookmarked_files.append(np)
                        from methods.supabase_helper import attach_ocr_flags
                        attach_ocr_flags(bookmarked_files, client=client)
                    if cache:
                        cache.l1.set(bm_c_key, bookmarked_files, ttl=300)
            except Exception as e:
                logging.warning(f"[Dashboard] Error fetching bookmarked files: {e}")

        try:
            import time as _t
            profile_data = session.get('profile')
            profile_age = _t.time() - float(session.get('profile_ts') or 0)
            if not profile_data or not profile_data.get('college_id') or 'semester' not in profile_data or profile_age > 300:
                profile_res = get_student_profile(user_id)
                profile_data = profile_res.get('data', {}) if profile_res.get('success') else {}
                if profile_data:
                    session['profile'] = profile_data
                    session['profile_ts'] = _t.time()
                    session.modified = True
            college_name = profile_data.get('college_name') or ''

            needs_onboarding = bool(not profile_data or not profile_data.get('college_id'))
            if needs_onboarding:
                onboarding_dismissed = bool(session.get('onboarding_dismissed'))
                if not onboarding_dismissed:
                    onboarding_status = get_onboarding_status(user_id)
                    status_data = onboarding_status.get('data') or {}
                    onboarding_dismissed = bool(onboarding_status.get('success') and status_data.get('welcome_seen'))
                    if onboarding_dismissed:
                        session['onboarding_dismissed'] = True
                if not onboarding_dismissed and not request.args.get('skip_onboarding') and not request.args.get('welcome'):
                    return redirect(url_for('app_pages.onboarding'))

            rank_c_key = f"home:user_rank:{user_id}"
            cached_rank, _ = cache.l1.get(rank_c_key) if cache else (None, False)
            if cached_rank is not None:
                global_rank, computed_score = cached_rank
            elif user_uploads_count == 0:
                global_rank, computed_score = '-', 0
                if cache:
                    cache.l1.set(rank_c_key, (global_rank, computed_score), ttl=600)
            else:
                from methods.supabase_helper import _RANKS_CACHE
                if _RANKS_CACHE.get('data'):
                    _rank_lookup = {e['uploader_id']: (str(i + 1), e.get('points', 0)) for i, e in enumerate(_RANKS_CACHE['data'])}
                    global_rank = _rank_lookup.get(user_id, ('-', 0))[0]
                    computed_score = _rank_lookup.get(user_id, ('-', 0))[1]
                else:
                    rank_list = app.calculate_user_ranks()
                    _rank_lookup = {e['uploader_id']: (str(i + 1), e.get('points', 0)) for i, e in enumerate(rank_list)}
                    global_rank = _rank_lookup.get(user_id, ('-', 0))[0]
                    computed_score = _rank_lookup.get(user_id, ('-', 0))[1]
                if cache:
                    cache.l1.set(rank_c_key, (global_rank, computed_score), ttl=600)

            rep_c_key = f"home:rep_stats:{user_id}"
            rep_stats, _ = cache.l1.get(rep_c_key) if cache else (None, False)
            if rep_stats is None:
                rep_stats = get_reputation_stats(user_id) or {}
                if cache and rep_stats.get('success'):
                    cache.l1.set(rep_c_key, rep_stats, ttl=600)
            students_helped = rep_stats.get('students_helped', 0) if rep_stats.get('success') else 0
            badges = rep_stats.get('badges', []) if rep_stats.get('success') else []
        except Exception as e:
            logging.error(f"[Dashboard] Error fetching profile/rank data: {e}")
            profile_data = {}
            global_rank = '-'
            computed_score = 0
            students_helped = 0
            badges = []

        user_data = {
            'name': user_name,
            'email': user_info.get('email', ''),
            'uploads_count': user_uploads_count,
            'notes_count': user_notes_count,
            'papers_count': user_papers_count,
            'practicals_count': user_practicals_count,
            'subjects_contributed': len(user_subjects),
            'user_files': user_files[:10],
            'role': profile_data.get('role', 'student') if profile_data else 'student',
            'reputation_score': max(computed_score, profile_data.get('reputation_score', 0)) if profile_data else computed_score,
            'referral_credits': profile_data.get('referral_credits', 0) if profile_data else 0,
            'referral_count': profile_data.get('referral_count', 0) if profile_data else 0,
            'rank_title': profile_data.get('rank_title', 'Beginner') if profile_data else 'Beginner',
            'is_verified': profile_data.get('is_verified', False) if profile_data else False,
            'subscription_tier': profile_data.get('subscription_tier', 'free') if profile_data else 'free',
            'global_rank': global_rank,
            'students_helped': students_helped,
            'badges': badges,
            'college_name': college_name,
            'college_id': profile_data.get('college_id') or '',
            'college_abbreviation': profile_data.get('college_abbreviation') or '',
            'college_slug': profile_data.get('college_slug') or (profile_data.get('college_abbreviation') or '').lower() or re.sub(r'[^a-z0-9]+', '-', college_name.lower()).strip('-'),
            'branch_name': profile_data.get('branch_name') or '',
            'branch_id': profile_data.get('branch_id') or '',
            'semester': profile_data.get('semester') or '',
            'section': profile_data.get('section') or ''
        }

    if user_data is None:
        user_data = {}

    user_data.setdefault('paper_quota_remaining', app._get_quota().get('credits', 0))
    user_data.setdefault('students_helped', 0)
    user_data.setdefault('reputation_score', 0)
    user_data.setdefault('badges', [])
    user_data.setdefault('global_rank', '-')
    user_data.setdefault('rank_title', 'Beginner')
    user_data.setdefault('is_verified', False)
    user_data.setdefault('college_name', '')
    user_data.setdefault('subscription_tier', 'free')

    promo_context = {
        'remaining_views': user_data.get('paper_quota_remaining', 0) if user_data else 0,
        'students_helped': user_data.get('students_helped', 0) if user_data else 0,
        'reputation_score': user_data.get('reputation_score', 0) if user_data else 0,
        'upload_goal_month': 'May'
    }

    # 2. Pre-computed, memory-cached dashboard summary (zero heavy DB query loops)
    summary = get_dashboard_summary_data(college_name=college_name)
    paper_count = summary.get('counts', {}).get('papers', 0)
    notes_count = summary.get('counts', {}).get('notes', 0)
    top_subjects = summary.get('top_subjects', [])
    seo_keywords = "AbhiHub, GHRCE papers, engineering papers, " + ", ".join(top_subjects) + ", exam resources, study materials"

    relevant_papers = summary.get('relevant_papers', [])
    trending_papers = summary.get('trending_papers', [])
    recent_papers = summary.get('recent_papers', [])
    relevant_notes = summary.get('relevant_notes', [])
    trending_notes = summary.get('trending_notes', [])
    recent_notes = summary.get('recent_notes', [])
    recently_added_files = summary.get('recently_added_files', [])
    premium_files = summary.get('premium_files', [])
    top_authors = summary.get('top_authors', [])
    preview_pool = summary.get('preview_pool', [])

    # 3. Build file lookup for recommendations (skip unused recently_viewed_files DB queries)
    file_pool = preview_pool + relevant_papers + trending_papers + relevant_notes + trending_notes
    file_lookup = {f.get('record_id'): f for f in file_pool if f.get('record_id')}
    user_viewed_ids = set()
    recently_viewed_files = []

    recommended_files = []
    upcoming_exams = []
    completed_exams_today = []
    today_exams = []
    college_id = user_data.get('college_id') if user_data else ''
    branch_id = user_data.get('branch_id') if user_data else ''

    # Timetable-Based Exam Recommendation Engine (Asia/Kolkata)
    if current_user_id:
        exam_recs_c_key = f"home:exam_recs:{current_user_id}"
        exam_rec_result, _ = cache.l1.get(exam_recs_c_key) if cache else (None, False)
        if exam_rec_result is None:
            try:
                from services.recommendation_service import get_exam_based_recommendations
                exam_rec_result = get_exam_based_recommendations(user_id=current_user_id)
                if cache and isinstance(exam_rec_result, dict) and exam_rec_result.get('source') == 'timetable':
                    cache.l1.set(exam_recs_c_key, exam_rec_result, ttl=300)
            except Exception as e:
                logging.warning(f"[Dashboard] Exam recommendations fallback: {e}")
                exam_rec_result = {}
        if isinstance(exam_rec_result, dict) and exam_rec_result.get('source') == 'timetable':
            recommended_files = exam_rec_result.get('recommended_files', [])
            upcoming_exams = exam_rec_result.get('upcoming_exams') or exam_rec_result.get('exams', [])
            completed_exams_today = exam_rec_result.get('completed_exams_today', [])
            today_exams = exam_rec_result.get('today_exams', [])

    # Fallback to college upcoming exams if user doesn't have timetable-specific exams
    if not upcoming_exams:
        exams_c_key = f"home:upcoming_exams:{college_id or '*'}:{branch_id or '*'}"
        cached_exams, _ = cache.l1.get(exams_c_key) if cache else (None, False)
        if cached_exams is not None:
            upcoming_exams = cached_exams
        else:
            try:
                from services.recommendation_service import get_current_kolkata_date
                now_kolkata = get_current_kolkata_date()
                today_str = now_kolkata.strftime('%Y-%m-%d')
                future_limit_str = (now_kolkata + timedelta(days=45)).strftime('%Y-%m-%d')
                client = init_supabase()
                if client:
                    q_fb = client.table('exam_schedules').select(
                        'id, subject_id, exam_date, start_time, end_time, exam_type, semester, subjects(id, name, subject_code), departments(id, name, abbreviation)'
                    ).eq('is_active', True)\
                     .gte('exam_date', today_str)\
                     .lte('exam_date', future_limit_str)
                    if college_id:
                        q_fb = q_fb.eq('college_id', college_id)
                    if branch_id:
                        q_fb = q_fb.eq('department_id', branch_id)
                    res = q_fb.order('exam_date', desc=False).limit(10).execute()
                    for s in (res.data or []):
                        exam_date_obj = datetime.strptime(s['exam_date'], '%Y-%m-%d').date()
                        days_left = (exam_date_obj - now_kolkata.date()).days
                        s['days_until_exam'] = days_left
                        if days_left == 0:
                            s['is_today'] = True
                            s['status'] = 'TODAY'
                            s['countdown_label'] = 'Exam is TODAY!'
                        elif days_left == 1:
                            s['status'] = 'TOMORROW'
                            s['countdown_label'] = 'Tomorrow'
                        else:
                            s['countdown_label'] = f"in {days_left} days"
                        upcoming_exams.append(s)
                    if cache:
                        cache.l1.set(exams_c_key, upcoming_exams, ttl=300)
            except Exception as e:
                logging.warning(f"[Dashboard] Fallback college upcoming exams error: {e}")

    # Fallback to peer recommendations if no exam files returned
    if not recommended_files:
        peer_doc_ids = get_peer_recommended_files(user_id=current_user_id, college_id=college_id, department_id=branch_id, limit=8) if current_user_id else []

        for pid in peer_doc_ids:
            if pid in file_lookup and pid not in user_viewed_ids:
                recommended_files.append(file_lookup[pid])

        if len(recommended_files) < 8:
            seen_rec_ids = {r.get('record_id') for r in recommended_files} | user_viewed_ids
            # Interleave papers, notes, and recent uploads for category & subject diversity
            interleaved = []
            max_len = max(len(relevant_papers), len(relevant_notes), len(recently_added_files))
            for idx in range(max_len):
                if idx < len(relevant_papers):
                    interleaved.append(relevant_papers[idx])
                if idx < len(relevant_notes):
                    interleaved.append(relevant_notes[idx])
                if idx < len(recently_added_files):
                    interleaved.append(recently_added_files[idx])

            seen_subjects = {
                (r.get('subject_code') or r.get('subject') or '').strip().lower()
                for r in recommended_files
                if (r.get('subject_code') or r.get('subject') or '').strip()
            }
            # Pass 1: unique subjects first
            for item in interleaved:
                rid = item.get('record_id')
                subj_key = (item.get('subject_code') or item.get('subject') or '').strip().lower()
                if rid and rid not in seen_rec_ids and (not subj_key or subj_key not in seen_subjects):
                    seen_rec_ids.add(rid)
                    if subj_key:
                        seen_subjects.add(subj_key)
                    recommended_files.append(item)
                    if len(recommended_files) >= 8:
                        break
            # Pass 2: fill remaining slots if fewer than 8 unique subjects exist
            if len(recommended_files) < 8:
                for item in interleaved:
                    rid = item.get('record_id')
                    if rid and rid not in seen_rec_ids:
                        seen_rec_ids.add(rid)
                        recommended_files.append(item)
                        if len(recommended_files) >= 8:
                            break

    is_premium = False
    premium_until = None
    if user_id:
        prem_c_key = f"home:premium:{user_id}"
        cached_prem, _ = cache.l1.get(prem_c_key) if cache else (None, False)
        if cached_prem is not None:
            is_premium, premium_until, tier_val, exp_val = cached_prem
            user_data['subscription_tier'] = tier_val
            user_data['subscription_expires_at'] = exp_val
        else:
            try:
                from services.plans import get_user_plan
                plan_info = get_user_plan(user_id)
                is_premium = bool(plan_info.get('is_active'))
                premium_until = plan_info.get('ends_at')
                user_data['subscription_tier'] = (plan_info.get('tier') or 'premium') if is_premium else 'free'
                user_data['subscription_expires_at'] = premium_until if is_premium else None
                if cache:
                    cache.l1.set(prem_c_key, (is_premium, premium_until, user_data.get('subscription_tier', 'free'), user_data.get('subscription_expires_at')), ttl=120)
            except Exception as e:
                logging.warning(
                    "[Dashboard] Premium entitlement lookup failed (%s)",
                    type(e).__name__,
                )

    premium_relevant_files = []
    premium_trending_files = []
    prem_recs_c_key = f"home:prem_recs:{current_user_id or 'anon'}:{college_id or '*'}:{branch_id or '*'}"
    cached_prem_recs, _ = cache.l1.get(prem_recs_c_key) if cache else (None, False)
    if cached_prem_recs is not None:
        raw_rel, raw_trend = cached_prem_recs
        premium_relevant_files = [{**f, 'premium_included_for_viewer': is_premium} for f in raw_rel]
        premium_trending_files = [{**f, 'premium_included_for_viewer': is_premium} for f in raw_trend]
    else:
        try:
            from services.recommendation_service import get_premium_home_recommendations
            recommendation_profile = dict(profile_data or {})
            recommendation_profile.setdefault('college_id', user_data.get('college_id'))
            recommendation_profile.setdefault('department_id', user_data.get('branch_id'))
            premium_recommendations = get_premium_home_recommendations(
                profile=recommendation_profile,
                recommended_files=recommended_files,
                limit=6,
            )
            raw_rel = premium_recommendations.get('relevant_files', [])
            raw_trend = premium_recommendations.get('trending_files', [])
            if cache:
                cache.l1.set(prem_recs_c_key, (raw_rel, raw_trend), ttl=180)
            # The query returns files included with Premium; expose the benefit only
            # to Premium viewers so free users see the purchase price and CTA.
            premium_relevant_files = [{**f, 'premium_included_for_viewer': is_premium} for f in raw_rel]
            premium_trending_files = [{**f, 'premium_included_for_viewer': is_premium} for f in raw_trend]
        except Exception as e:
            logging.warning(
                "[Dashboard] Premium recommendations unavailable (%s)",
                type(e).__name__,
            )

    user_data['is_premium'] = is_premium

    community_feedbacks = []
    user_college_id = user_data.get('college_id') or None
    featured_channels = []

    saved_study_kits = []
    sk_c_key = f"home:study_kits:{user_college_id or '*'}:{current_user_id or '*'}"
    cached_sk, _ = cache.l1.get(sk_c_key) if cache else (None, False)
    if cached_sk is not None:
        saved_study_kits = cached_sk
    else:
        try:
            sk_client = init_supabase_admin() or init_supabase()
            if sk_client:
                sk_q = sk_client.table('study_kits').select(
                    'id, title, subject_id, subject_name, college_abbr, department, open_files, created_by, created_at'
                )
                if user_college_id and current_user_id:
                    sk_q = sk_q.or_(f"college_id.eq.{user_college_id},created_by.eq.{current_user_id}")
                elif user_college_id:
                    sk_q = sk_q.eq('college_id', user_college_id)
                saved_study_kits = sk_q.order('created_at', desc=True).limit(8).execute().data or []
                if cache:
                    cache.l1.set(sk_c_key, saved_study_kits, ttl=120)
        except Exception as e:
            logging.debug(f"[Dashboard] study_kits fetch skipped: {e}")

    premium_plans_list = []
    active_premium_offer = None
    try:
        from services.plans import universal_premium_plans
        premium_plans_list = universal_premium_plans()
    except Exception:
        pass
    offer_c_key = "home:active_premium_offer"
    cached_offer, _ = cache.l1.get(offer_c_key) if cache else (None, False)
    if cached_offer is not None:
        active_premium_offer = cached_offer or None
    else:
        try:
            from services import premium_offer_service
            offer_obj = premium_offer_service.get_offer()
            if offer_obj and premium_offer_service.offer_is_available(offer_obj):
                c_count = premium_offer_service.get_claim_count()
                c_rem = max(0, min(19, int(offer_obj.get('max_claims') or 20) - int(c_count or 0)))
                active_premium_offer = {
                    **offer_obj,
                    'claims_remaining': c_rem,
                    'offer_days': premium_offer_service.OFFER_DAYS,
                }
            if cache:
                cache.l1.set(offer_c_key, active_premium_offer or False, ttl=60)
        except Exception:
            pass

    from methods.domain_tier_service import classify_email
    email = user_info.get('email', '')
    tier_info = classify_email(email)
    starting_views = user_data.get('paper_quota_remaining', tier_info.get('starting_views', 5))
    is_campus_email = (tier_info.get('tier') == 'college')

    # Hydrate Study Kit metadata (units, practical_kind, experiments, session, author, college/dept/sem)
    # on all home page card lists so every card shows full upload details.
    _home_lists = [
        recommended_files, bookmarked_files, user_files, purchased_files,
        premium_relevant_files, premium_trending_files,
        relevant_papers, trending_papers, recent_papers,
        relevant_notes, trending_notes, recent_notes,
        summary.get('relevant_labs', []), summary.get('paid_files', []),
    ]
    _home_ids = []
    _seen_hid = set()
    for _lst in _home_lists:
        if not isinstance(_lst, list):
            continue
        for _item in _lst:
            if isinstance(_item, dict):
                _fid = str(_item.get('record_id') or _item.get('document_id') or _item.get('id') or '').strip()
                if _fid and _fid not in _seen_hid:
                    _seen_hid.add(_fid)
                    _home_ids.append(_fid)
    if _home_ids:
        try:
            _h_client = init_supabase_admin() or init_supabase()
            if _h_client:
                _meta_map = {}
                for _i in range(0, len(_home_ids), 200):
                    _chunk = _home_ids[_i:_i + 200]
                    _rows = _h_client.table('documents').select(
                        'id, description, exam_type, search_year, academic_year, '
                        'colleges(abbreviation, name), departments(abbreviation, name), subjects(subject_code, semester)'
                    ).in_('id', _chunk).execute().data or []
                    for _r in _rows:
                        if _r.get('id'):
                            _meta_map[str(_r['id'])] = _r
                for _lst in _home_lists:
                    if not isinstance(_lst, list):
                        continue
                    for _item in _lst:
                        if not isinstance(_item, dict):
                            continue
                        _fid = str(_item.get('record_id') or _item.get('document_id') or _item.get('id') or '').strip()
                        _m = _meta_map.get(_fid)
                        if not _m:
                            continue
                        _desc = {}
                        _raw_d = (_m.get('description') or '').strip()
                        if _raw_d.startswith('{'):
                            try:
                                _desc = json.loads(_raw_d)
                            except Exception:
                                _desc = {}
                        _abbrs = _desc.get('abbreviations') if isinstance(_desc.get('abbreviations'), dict) else {}
                        _c_obj = _m.get('colleges') if isinstance(_m.get('colleges'), dict) else {}
                        _d_obj = _m.get('departments') if isinstance(_m.get('departments'), dict) else {}
                        _s_obj = _m.get('subjects') if isinstance(_m.get('subjects'), dict) else {}
                        if not _item.get('units') and isinstance(_desc.get('units'), list):
                            _item['units'] = sorted({int(u) for u in _desc['units'] if str(u).isdigit() and 1 <= int(u) <= 5})
                        if not _item.get('practical_kind') and _desc.get('practical_kind'):
                            _item['practical_kind'] = str(_desc['practical_kind']).strip()
                        if not _item.get('experiments') and _desc.get('experiments'):
                            _item['experiments'] = str(_desc['experiments']).strip()
                        if not _item.get('session'):
                            _item['session'] = str(_desc.get('session') or _m.get('academic_year') or _m.get('search_year') or _desc.get('year') or '').strip()
                        if not _item.get('exam_type') and (_m.get('exam_type') or _desc.get('exam_type')):
                            _item['exam_type'] = _m.get('exam_type') or _desc.get('exam_type')
                        if not _item.get('author') and _desc.get('author'):
                            _item['author'] = str(_desc['author']).strip()
                        if not _item.get('college_abbr'):
                            _item['college_abbr'] = (_c_obj.get('abbreviation') or _abbrs.get('college') or '').strip()
                        if not _item.get('department_abbr'):
                            _item['department_abbr'] = (_d_obj.get('abbreviation') or _abbrs.get('department') or '').strip()
                        if not _item.get('semester'):
                            _raw_sem = _desc.get('semester') or (_s_obj.get('semester')[0] if isinstance(_s_obj.get('semester'), list) and _s_obj.get('semester') else _s_obj.get('semester'))
                            if isinstance(_raw_sem, list):
                                _raw_sem = _raw_sem[0] if _raw_sem else ''
                            if _raw_sem:
                                _item['semester'] = str(_raw_sem).strip()
                        if not _item.get('subject_code') and (_s_obj.get('subject_code') or _desc.get('subject_code')):
                            _item['subject_code'] = _s_obj.get('subject_code') or _desc.get('subject_code')
        except Exception as _he:
            logging.debug(f"[Dashboard] Home metadata hydration skipped: {_he}")

    # Ensure Picked for your semester filter tabs (PYQs, Notes, Labs & QB, Paid)
    # never show empty when matching files exist in recommended_files / summary pools.
    _rec_pool = list(recommended_files or []) + list(file_pool or []) + list(recent_papers or []) + list(recent_notes or [])
    def _cat_str(item):
        return str(item.get('document_category') or item.get('type') or item.get('category') or '').lower()

    if not relevant_papers:
        relevant_papers = [x for x in _rec_pool if isinstance(x, dict) and ('pyq' in _cat_str(x) or 'paper' in _cat_str(x))][:8]
    if not relevant_notes:
        relevant_notes = [x for x in _rec_pool if isinstance(x, dict) and 'note' in _cat_str(x)][:8]
    _rel_labs = list(summary.get('relevant_labs', []) or [])
    if not _rel_labs:
        _rel_labs = [x for x in _rec_pool if isinstance(x, dict) and any(k in _cat_str(x) for k in ('practical', 'lab', 'manual', 'qb', 'question'))][:8]
    _paid_list = list(summary.get('paid_files', []) or [])
    if not _paid_list:
        _paid_list = [x for x in (_rec_pool + list(premium_files or [])) if isinstance(x, dict) and (x.get('is_paid') or float(x.get('price') or 0) > 0)][:8]

    return render_template(
        'app/home.html',
        starting_views=starting_views,
        is_campus_email=is_campus_email,
        data=preview_pool,
        seo_keywords=seo_keywords,
        top_subjects=top_subjects,
        paper_count=paper_count,
        notes_count=notes_count,
        user_data=user_data,
        file_history=file_history,
        recently_viewed_files=recently_viewed_files,
        purchased_files=purchased_files,
        bookmarked_files=bookmarked_files,
        user_uploads=user_files,
        recommended_files=recommended_files,
        upcoming_exams=upcoming_exams,
        completed_exams_today=completed_exams_today,
        today_exams=today_exams,
        recently_added_files=recently_added_files,
        premium_files=premium_files,
        top_authors=top_authors,
        now=datetime.now(),
        promo_context=promo_context,
        relevant_papers=relevant_papers,
        trending_papers=trending_papers,
        recent_papers=recent_papers,
        relevant_labs=_rel_labs,
        paid_files=_paid_list,
        relevant_notes=relevant_notes,
        trending_notes=trending_notes,
        recent_notes=recent_notes,
        community_feedbacks=community_feedbacks,
        featured_channels=featured_channels,
        is_premium=is_premium,
        premium_relevant_files=premium_relevant_files,
        premium_trending_files=premium_trending_files,
        saved_study_kits=saved_study_kits,
        premium_plans_list=premium_plans_list,
        active_premium_offer=active_premium_offer,
    )


@app_pages_bp.route('/history')
@auth_required
def history():
    user = session.get('user', {})
    user_id = user.get('uid')
    user_email = user.get('email', '')
    profile_data = session.get('profile', {})
    default_college_abbr = profile_data.get('college_abbreviation') or 'GHRCE'

    page = max(1, request.args.get('page', 1, type=int))
    per_page = 12

    history_result = get_user_file_history(user_email=user_email, user_id=user_id, limit=120)
    file_history = history_result.get('data', []) if history_result.get('success') else []

    total_items = len(file_history)
    total_pages = max(1, (total_items + per_page - 1) // per_page)
    if page > total_pages:
        page = total_pages

    start_idx = (page - 1) * per_page
    end_idx = start_idx + per_page
    paged_history = file_history[start_idx:end_idx]

    doc_ids = [h.get('document_id') for h in paged_history if h.get('document_id')]
    history_files = []
    cache = None
    try:
        from cache_manager import get_cache
        cache = get_cache()
    except Exception:
        pass
    hist_c_key = f"history:page:{user_id}:{page}" if user_id else None
    cached_hist_files, _ = cache.l1.get(hist_c_key) if (cache and hist_c_key) else (None, False)
    if cached_hist_files is not None:
        history_files = cached_hist_files
    elif doc_ids:
        try:
            client = init_supabase()
            if client:
                m_res = client.table('documents').select(
                    'id, title, document_category, file_type, file_url, price, is_paid, view_count, subjects(name, subject_code), profiles!documents_uploader_id_fkey(full_name, subscription_tier, subscription_expires_at), colleges(abbreviation)'
                ).in_('id', doc_ids).execute()
                fetched_map = {doc['id']: doc for doc in (m_res.data or [])}
                for h in paged_history:
                    did = h.get('document_id')
                    if did in fetched_map:
                        doc = dict(fetched_map[did])
                        doc.update({
                            'record_id': did,
                            'document_id': did,
                            'file-name': doc.get('title'),
                            'file_name': doc.get('title'),
                            'price_inr': doc.get('price', 0),
                            'date': (h.get('accessed_at') or '')[:10]
                        })
                        history_files.append(doc)
                    else:
                        history_files.append({
                            'id': did,
                            'document_id': did,
                            'record_id': did,
                            'title': h.get('file_name', 'Document'),
                            'file_name': h.get('file_name', 'Document'),
                            'file-name': h.get('file_name', 'Document'),
                            'document_category': h.get('document_category', 'papers'),
                            'type': h.get('document_category', 'papers'),
                            'file_url': h.get('file_url', ''),
                            'subject': 'Recent',
                            'subject_name': 'Recent',
                            'view_count': 0,
                            'date': (h.get('accessed_at') or '')[:10],
                            'file_type': h.get('file_type', 'pdf'),
                            'price': 0,
                            'is_paid': False
                        })
                from methods.supabase_helper import attach_ocr_flags
                attach_ocr_flags(history_files, client=client)
                if cache and hist_c_key:
                    cache.l1.set(hist_c_key, history_files, ttl=120)
        except Exception as e:
            logging.warning(f"[History] Error resolving history docs: {e}")
            for h in paged_history:
                did = h.get('document_id')
                history_files.append({
                    'id': did,
                    'document_id': did,
                    'record_id': did,
                    'title': h.get('file_name', 'Document'),
                    'file_name': h.get('file_name', 'Document'),
                    'file-name': h.get('file_name', 'Document'),
                    'document_category': h.get('document_category', 'papers'),
                    'type': h.get('document_category', 'papers'),
                    'file_url': h.get('file_url', ''),
                    'subject': 'Recent',
                    'view_count': 0,
                    'date': (h.get('accessed_at') or '')[:10],
                    'file_type': h.get('file_type', 'pdf')
                })

    return render_template(
        'app/history.html',
        history_files=history_files,
        default_college_abbr=default_college_abbr,
        page=page,
        total_pages=total_pages,
        total_items=total_items,
        has_prev=(page > 1),
        has_next=(page < total_pages),
        prev_page=(page - 1),
        next_page=(page + 1)
    )


@app_pages_bp.route('/profile')
@auth_required
def profile():
    """Display user's own profile and account management in Settings."""
    return redirect(url_for('app_pages.settings'), code=301)


@app_pages_bp.route('/dashboard/profile')
@auth_required
def p_profile_redirect():
    return redirect(url_for('app_pages.settings'), code=301)


@app_pages_bp.route('/account', methods=['GET'])
@auth_required
def account():
    """Account route — redirect to canonical /settings."""
    return redirect(url_for('app_pages.settings'), code=301)


@app_pages_bp.route('/account/update', methods=['POST'])
@auth_required
def update_account():
    """Handle account profile updates"""
    user_info = session['user']
    user_id = user_info.get('uid')
    user_email = user_info.get('email')

    student_name = (request.form.get('student_name') or '').strip()
    if not student_name:
        student_name = user_info.get('name') or user_info.get('full_name') or (user_email.split('@')[0] if user_email else 'Student')

    profile_data = {
        'student_name': student_name,
        'student_email': user_email,
        'student_moblie_number': request.form.get('student_moblie_number') if 'student_moblie_number' in request.form else None,
        'college_id': request.form.get('college_id'),
        'branch_id': request.form.get('branch_id'),
        'degree': request.form.get('degree'),
        'user_role': request.form.get('user_role') or None,
        'semester': request.form.get('semester') or request.form.get('current_semester') or None,
        'year_of_joining': request.form.get('year_of_joining') or request.form.get('joining_year') or None,
        'pursuing_year': request.form.get('pursuing_year') or request.form.get('current_year') or None,
        'registration_number': request.form.get('registration_number') if 'registration_number' in request.form else request.form.get('student_id_proof'),
        'show_identity': (request.form.get('show_identity') == 'true') if 'show_identity' in request.form else None,
        'is_private': (request.form.get('is_private') == 'true') if 'is_private' in request.form else None
    }

    result = create_or_update_student_profile(user_id, profile_data)
    if result.get('success'):
        session.pop('onboarding_step', None)
        session.pop('onboarding_data', None)
        session.pop('profile', None)
        session.pop('profile_ts', None)
        session.modified = True
        try:
            from cache_manager import get_cache, invalidate_home_cache
            invalidate_home_cache(user_id)
            get_cache().invalidate(f"user:profile:{user_id}", level="all")
        except Exception:
            pass
        try:
            from methods.redis_client import cache_delete
            cache_delete(f"user:profile:{user_id}")
        except Exception:
            pass
        try:
            fresh_p = get_student_profile(user_id)
            if fresh_p.get('success') and fresh_p.get('data'):
                session['profile'] = fresh_p['data']
                session.modified = True
        except Exception:
            pass
    msg_type = 'success' if result.get('success') else 'error'
    msg = result.get('message') or ('Profile updated!' if result.get('success') else 'Failed to update profile')

    if request.headers.get('X-Requested-With') == 'XMLHttpRequest' or (request.accept_mimetypes.accept_json and not request.accept_mimetypes.accept_html):
        return jsonify(result), (200 if result.get('success') else 400)

    flash(msg, msg_type)
    return redirect(url_for('app_pages.settings'))


@app_pages_bp.route('/api/onboarding/step', methods=['POST'])
@auth_required
def api_onboarding_step():
    """Persist intermediate onboarding step and log telemetry event."""
    user_info = session.get('user', {})
    user_id = user_info.get('uid')
    payload = request.get_json(silent=True) or {}
    try:
        step = max(1, min(3, int(payload.get('step', 1))))
    except (ValueError, TypeError):
        return jsonify({'success': False, 'message': 'Invalid step.'}), 400
    step_data = payload.get('data', {})
    if not isinstance(step_data, dict):
        return jsonify({'success': False, 'message': 'Invalid step data.'}), 400

    session['onboarding_step'] = step + 1
    existing = session.get('onboarding_data', {})
    if isinstance(existing, dict):
        existing.update(step_data)
        session['onboarding_data'] = existing

    logging.info(f"[onboarding_telemetry] user_id={user_id} step={step} event=step_advance keys={list(step_data.keys())}")

    return jsonify({'success': True, 'step': step})


@app_pages_bp.route('/onboarding')
@auth_required
def onboarding():
    """Full-screen Apple HIG Onboarding Wizard for new students."""
    user_info = session.get('user', {})
    user_id = user_info.get('uid')
    profile_result = get_student_profile(user_id)
    profile = (profile_result.get('data') if profile_result.get('success') else None) or {}
    
    colleges_result = get_all_colleges()
    branches_result = get_all_branches()
    colleges = colleges_result.get('data', []) if colleges_result.get('success') else []
    branches = branches_result.get('data', []) if branches_result.get('success') else []

    saved_data = session.get('onboarding_data', {})
    if saved_data:
        for k, v in saved_data.items():
            if v and not profile.get(k):
                profile[k] = v
    initial_step = session.get('onboarding_step', 1)
    if not profile.get('college_id') or not (profile.get('branch_id') or profile.get('department_id')):
        initial_step = 1
    initial_step = max(1, min(4, int(initial_step or 1)))

    from methods.domain_tier_service import classify_email
    import app
    email = user_info.get('email', '')
    tier_info = classify_email(email)
    quota = app._get_quota()
    starting_views = quota.get('credits', tier_info.get('starting_views', 5))
    is_campus_email = (tier_info.get('tier') == 'college')

    merged_user_data = dict(user_info)
    if profile:
        merged_user_data.update(profile)

    return render_template(
        'app/onboarding_wizard.html',
        user_info=merged_user_data,
        profile=profile or {},
        colleges=colleges,
        branches=branches,
        initial_step=initial_step,
        saved_data=saved_data,
        starting_views=starting_views,
        is_campus_email=is_campus_email,
        current_year=datetime.now().year
    )


@app_pages_bp.route('/ambassador')
@auth_required
def ambassador_program():
    """Campus Ambassador onboarding flow and leaderboard."""
    from methods.supabase_helper import get_student_profile
    from methods.gamification_service import get_college_ambassador_status, get_college_referral_leaderboard
    user_info = session.get('user', {})
    user_id = user_info.get('uid')
    profile_result = get_student_profile(user_id)
    profile = (profile_result.get('data') if profile_result.get('success') else None) or {}

    college_id = profile.get('college_id') or request.args.get('college_id')
    college_name = profile.get('college_name') or 'Your College'
    referral_code = profile.get('referral_code') or (f"AMB-{user_id[:6].upper()}" if user_id else "AMB-PIONEER")

    status = get_college_ambassador_status(college_id) if college_id else {'approved_uploads': 0}
    leaderboard = get_college_referral_leaderboard(college_id) if college_id else []

    return render_template(
        'app/ambassador_onboarding.html',
        profile=profile,
        college_id=college_id,
        college_name=college_name,
        referral_code=referral_code,
        approved_count=status.get('approved_uploads', 0),
        leaderboard=leaderboard
    )


@app_pages_bp.route('/settings')
@auth_required
def settings():
    """Display user settings page."""
    user_info = session.get('user', {})
    user_id = user_info.get('uid')
    profile_result = get_student_profile(user_id)
    profile = profile_result.get('data') if profile_result.get('success') else None

    merged_user_data = dict(user_info)
    if profile:
        merged_user_data.update(profile)
    if user_id and not profile:
        try:
            from methods.supabase_helper import init_supabase, init_supabase_admin
            sb = init_supabase_admin() or init_supabase()
            if sb:
                sub_res = sb.table('profiles').select('subscription_tier, subscription_expires_at').eq('id', user_id).limit(1).execute()
                if sub_res.data:
                    merged_user_data.update(sub_res.data[0])
        except Exception:
            pass
    from services.plans import get_user_plan
    plan = get_user_plan(user_id) if user_id else {"is_active": False, "ends_at": None}
    is_premium = bool(plan.get("is_active"))
    premium_until = plan.get("ends_at")

    try:
        import app
        quota = app._get_quota()
        if quota and 'credits' in quota:
            merged_user_data['paper_quota_remaining'] = quota['credits']
    except Exception:
        pass

    return render_template('settings.html',
                           user_data=merged_user_data,
                           user=user_info,
                           profile=profile,
                           is_premium=is_premium,
                           premium_until=premium_until)


@app_pages_bp.route('/dashboard/setting')
def p_setting():
    return redirect(url_for('app_pages.settings'), code=301)


@app_pages_bp.route('/earnings')
@auth_required
def earnings():
    """Eligibility, wallet, KYC, and passbook statement page."""
    return render_template('earnings.html')


@app_pages_bp.route('/notifications')
@auth_required
def notifications_page():
    """Full notification center page with all notifications."""
    user_id = session.get('user', {}).get('uid')
    if not user_id:
        return redirect(url_for('auth.login'))
    limit = min(request.args.get('limit', 50, type=int), 100)
    offset = request.args.get('offset', 0, type=int)
    items = get_user_notifications(user_id, limit=limit, offset=offset)
    unread = sum(1 for n in items if not n.get('is_read'))
    has_more = len(items) == limit
    return render_template('notifications.html', notifications=items, unread=unread,
                           offset=offset, limit=limit, has_more=has_more)


@app_pages_bp.route('/dashboard/view', methods=['POST', 'GET'])
@auth_required
def view():
    """Handle file viewing - supports both form POST and file handler GET"""
    if request.method == 'GET':
        return render_template('app/file_receiver.html')

    file_name = request.form.get('file_name')
    subject = request.form.get('subject')
    date = request.form.get('date')
    section = request.form.get('section')
    url = request.form.get('url')
    file_data = {
        'file_name': file_name,
        'subject': subject,
        'date': date,
        'section': section,
        'url': url
    }
    try:
        uid = (session.get('user') or {}).get('uid') or (session.get('user') or {}).get('id')
        if uid:
            from services import notification_hub
            notification_hub.emit(
                'friend_started_studying',
                uid,
                payload={'subject': subject or file_name or 'notes', 'action_url': '/dashboard'},
            )
    except Exception:
        pass
    return render_template('app/view.html', file=file_data)


@app_pages_bp.route('/dashboard/share-receiver', methods=['POST', 'GET'])
@auth_required
def share_receiver():
    """Handle shared files from other apps via PWA share_target."""
    if request.method == 'GET':
        return render_template('app/share_receiver.html', files=[], message="Share files using your device's share menu")

    title = request.form.get('title', '')
    text = request.form.get('text', '')
    url = request.form.get('url', '')
    files = request.files.getlist('files')

    received_files = []
    allowed_extensions = {'.png', '.jpg', '.jpeg', '.gif', '.webp', '.pdf'}
    max_file_size = 50 * 1024 * 1024
    from werkzeug.utils import secure_filename
    base_upload_dir = os.path.abspath('temp_uploads')

    for file in files:
        if file and file.filename:
            safe_name = secure_filename(file.filename)
            if not safe_name:
                continue
            ext = os.path.splitext(safe_name)[1].lower()
            if ext not in allowed_extensions:
                continue
            import app, uuid
            if not app.validate_file_content(file, safe_name):
                continue
            file.seek(0, 2)
            size = file.tell()
            file.seek(0)
            if size > max_file_size:
                continue
            temp_path = os.path.abspath(os.path.join(base_upload_dir, f"{uuid.uuid4().hex}_{safe_name}"))
            if not temp_path.startswith(base_upload_dir):
                continue
            os.makedirs(os.path.dirname(temp_path), exist_ok=True)
            file.save(temp_path)
            received_files.append({
                'name': safe_name,
                'type': file.content_type,
                'size': size,
                'path': temp_path
            })

    return render_template('app/share_receiver.html',
                           files=received_files,
                           title=title,
                           text=text,
                           url=url,
                           message=f"Received {len(received_files)} file(s)")


@app_pages_bp.route('/dashboard/profile/old')
@auth_required
def p_profile_deprecated():
    return redirect(url_for('app_pages.profile'))


@app_pages_bp.route('/delete-account', methods=['GET', 'POST'])
@auth_required
def delete_account():
    """Account deletion request page and form submission handler."""
    if request.method == 'POST':
        full_name = request.form.get('full_name', '').strip()
        user_email = session.get('user', {}).get('email', '').strip()
        email = request.form.get('email', '').strip()
        if user_email and email.lower() != user_email.lower():
            flash('The confirmation email must match your logged-in account email.', 'error')
            return render_template('delete_account.html'), 400
        username = request.form.get('username', '').strip()
        reason = request.form.get('reason', '').strip()
        details = request.form.get('details', '').strip()
        confirm = request.form.get('confirm_deletion')

        if not confirm or not email:
            flash('Please confirm deletion and provide an email.', 'error')
            return render_template('delete_account.html'), 400

        import json, datetime
        from datetime import timezone
        req_file = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'data', 'account_deletion_requests.json')
        existing = []
        if os.path.exists(req_file):
            try:
                with open(req_file, 'r', encoding='utf-8') as fh:
                    existing = json.load(fh)
            except Exception:
                existing = []

        record = {
            'full_name': full_name,
            'email': email,
            'username': username,
            'reason': reason,
            'details': details,
            'created_at': datetime.datetime.now(timezone.utc).isoformat()
        }
        existing.append(record)
        os.makedirs(os.path.dirname(req_file), exist_ok=True)
        with open(req_file, 'w', encoding='utf-8') as fh:
            json.dump(existing, fh, indent=2)

        flash('Request received. Our team will verify and process your deletion request.', 'success')
        return render_template('delete_account.html', success=True), 200

    return render_template('delete_account.html')


@app_pages_bp.route('/app-shell')
@auth_required
def app_shell():
    """Native-like App Shell container for authenticated users."""
    if not current_app.config.get('APP_SHELL_ENABLED', True):
        return redirect(url_for('app_pages.home'))

    target_path = request.args.get('p', '/home').strip()
    if (
        not target_path.startswith('/')
        or target_path.startswith('//')
        or target_path.startswith('/\\')
        or '\\' in target_path
        or 'javascript:' in target_path.lower()
        or 'data:' in target_path.lower()
        or 'vbscript:' in target_path.lower()
    ):
        target_path = '/home'

    path_only = target_path.split('?')[0].split('#')[0].rstrip('/')
    if not path_only:
        path_only = '/'

    if path_only in ('/', '/landing'):
        return redirect('/')
    if path_only == '/upload' or path_only.startswith('/upload/') or path_only == '/upload-gate':
        return redirect(target_path)

    blocked_prefixes = (
        '/app-shell', '/login', '/signup', '/logout', '/auth',
        '/reset-password', '/reset-password-confirm', '/google/callback',
        '/chat',
        '/offline', '/api'
    )
    if path_only in blocked_prefixes or any(path_only.startswith(p + '/') for p in blocked_prefixes):
        target_path = '/home'

    if request.headers.get('Sec-Fetch-Dest') == 'iframe':
        return redirect(target_path if target_path != '/app-shell' else url_for('app_pages.home'))

    wallet_balance = 0.0
    royalties_pct = 90
    user_id = session.get('user', {}).get('uid')
    if user_id:
        try:
            from methods.wallet_service import get_creator_wallet
            w_info = get_creator_wallet(user_id)
            if w_info and w_info.get('success'):
                w_data = w_info.get('wallet', {})
                withdrawable = float(w_data.get('withdrawable_balance') or 0.0)
                pending = float(w_data.get('pending_balance') or 0.0)
                wallet_balance = withdrawable if withdrawable > 0 else pending
                from methods.wallet_service import get_creator_commission_pct
                royalties_pct = int(w_data.get('creator_commission_pct') or get_creator_commission_pct(user_id)['creator_pct'])
        except Exception:
            pass

    return render_template(
        'app_shell.html',
        initial_path=target_path,
        wallet_balance=wallet_balance,
        royalties_pct=royalties_pct
    )


def get_campus_network_roster(college_id=None, branch_id=None, user_year=None, current_user_id=None):
    """Fetch faculty, seniors, classmates, and peers for the campus hierarchy."""
    cache = None
    c_key = f"campus_roster:{college_id or '*'}:{branch_id or '*'}:{user_year or '*'}:{current_user_id or '*'}"
    try:
        from cache_manager import get_cache
        cache = get_cache()
        cached, _ = cache.l1.get(c_key)
        if cached is not None:
            return cached
    except Exception:
        cache = None

    roster = {
        'faculty': [],
        'seniors': [],
        'classmates': [],
        'college_peers': []
    }
    client = init_supabase()
    if not client:
        return roster

    try:
        select_fields = (
            'id, full_name, role, rank_title, reputation_score, is_verified, '
            'college_id, colleges(id, name, abbreviation), '
            'department_id, departments(id, name, abbreviation), degree, '
            'students(pursuing_year, year_of_joining)'
        )
        query = client.table('profiles').select(select_fields)
        if college_id:
            query = query.eq('college_id', college_id)
        if current_user_id:
            query = query.neq('id', current_user_id)

        res = query.order('reputation_score', desc=True).limit(100).execute()
        rows = res.data or []

        # If user college query yielded no peers, surface active peer scholars across the network
        if len(rows) == 0:
            fallback_query = client.table('profiles').select(select_fields)
            if current_user_id:
                fallback_query = fallback_query.neq('id', current_user_id)
            res = fallback_query.order('reputation_score', desc=True).limit(60).execute()
            rows = res.data or []

        u_yr_num = 1
        if user_year:
            m = re.search(r'\d+', str(user_year))
            if m:
                u_yr_num = int(m.group(0))

        for row in rows:
            role = (row.get('role') or 'student').lower()
            dept_obj = row.get('departments') or {}
            col_obj = row.get('colleges') or {}
            st_list = row.get('students') or [{}]
            st_obj = st_list[0] if (isinstance(st_list, list) and len(st_list) > 0) else (st_list if isinstance(st_list, dict) else {})

            p_year = st_obj.get('pursuing_year')
            row_yr_num = int(p_year) if (p_year and str(p_year).isdigit()) else 1

            member = {
                'id': row.get('id'),
                'name': (row.get('full_name') or 'Campus Scholar').strip(),
                'role': role,
                'rank_title': row.get('rank_title') or ('Faculty' if role in ['faculty', 'teacher', 'professor'] else 'Scholar'),
                'reputation_score': int(float(row.get('reputation_score') or 0)),
                'is_verified': bool(row.get('is_verified', False)),
                'avatar_url': None,
                'department_name': dept_obj.get('name') or dept_obj.get('abbreviation') or 'Engineering',
                'college_name': col_obj.get('name') or col_obj.get('abbreviation') or 'Campus',
                'current_year': f"Year {row_yr_num}" if row_yr_num else "Student",
                'current_semester': f"Semester {row_yr_num * 2}" if row_yr_num else "Engineering",
                'total_uploads': 0
            }

            same_branch = bool(branch_id and (row.get('department_id') == branch_id or str(row.get('department_id')) == str(branch_id)))

            if role in ['faculty', 'teacher', 'professor', 'mentor', 'admin']:
                member['hierarchy_tag'] = 'Faculty / Mentor'
                member['hierarchy_badge'] = 'Faculty'
                roster['faculty'].append(member)
            elif same_branch and row_yr_num > u_yr_num:
                member['hierarchy_tag'] = f'Senior (Year {row_yr_num})'
                member['hierarchy_badge'] = f'Senior • Yr {row_yr_num}'
                roster['seniors'].append(member)
            elif same_branch and row_yr_num == u_yr_num:
                member['hierarchy_tag'] = 'Classmate'
                member['hierarchy_badge'] = 'Classmate'
                roster['classmates'].append(member)
            else:
                member['hierarchy_tag'] = f'Year {row_yr_num} • {member["department_name"]}'
                member['hierarchy_badge'] = 'Campus Peer'
                roster['college_peers'].append(member)

    except Exception as e:
        logging.error(f"[get_campus_network_roster] {e}")

    if cache and any(roster.values()):
        cache.l1.set(c_key, roster, ttl=300)
    return roster


@app_pages_bp.route('/campus/network')
@auth_required
def campus_network():
    """Campus Directory categorized by hierarchy (Faculty, Seniors, Classmates)."""
    user_info = session.get('user', {})
    user_id = user_info.get('uid')
    profile_result = get_student_profile(user_id)
    profile = (profile_result.get('data') if profile_result.get('success') else None) or {}

    college_id = profile.get('college_id') or session.get('profile', {}).get('college_id')
    branch_id = profile.get('branch_id') or profile.get('department_id') or session.get('profile', {}).get('branch_id') or session.get('profile', {}).get('department_id')
    user_year = profile.get('pursuing_year') or profile.get('current_year') or session.get('profile', {}).get('pursuing_year')

    roster = get_campus_network_roster(college_id, branch_id=branch_id, user_year=user_year, current_user_id=user_id)
    total_count = len(roster['faculty']) + len(roster['seniors']) + len(roster['classmates']) + len(roster['college_peers'])

    return render_template(
        'app/campus_network.html',
        user_info=user_info,
        profile=profile,
        roster=roster,
        total_count=total_count,
        college_name=profile.get('college_name') or 'Your College'
    )


@app_pages_bp.route('/api/campus/request-notes', methods=['POST'])
@auth_required
def api_request_notes():
    """Send an in-app note request notification to a peer/faculty member."""
    user_info = session.get('user', {})
    user_id = user_info.get('uid')
    user_name = user_info.get('name') or user_info.get('email', 'A peer').split('@')[0]

    payload = request.get_json(silent=True) or request.form.to_dict()
    target_id = payload.get('target_user_id')
    subject = payload.get('subject', 'Semester Notes')
    note_type = payload.get('note_type', 'Study Notes & PYQs')
    message_text = payload.get('message', '').strip()

    if not target_id:
        return jsonify({'success': False, 'message': 'Missing recipient'}), 400

    notif_msg = f"{user_name} requested {note_type} for '{subject}'."
    if message_text:
        notif_msg += f"\nNote: \"{message_text}\""

    try:
        log_notification(
            user_email=target_id,
            notification_type='study_request',
            title=f"Study Request: {subject}",
            message=notif_msg,
            url="/notifications"
        )
    except Exception as e:
        logging.warning(f"[api_request_notes] Notification log error: {e}")

    return jsonify({
        'success': True,
        'message': 'Study request sent successfully. The recipient will see it in notifications.'
    })


@app_pages_bp.route('/chat')
def chat_page():
    return redirect(url_for('app_pages.home'))


@app_pages_bp.route('/chat/<peer_id>')
def chat_with_peer(peer_id):
    return redirect(url_for('app_pages.home'))


@app_pages_bp.route('/upload-gate')
@auth_required
def upload_gate():
    """Shown when a user has exhausted their paper-access credits."""
    import app
    q = app._get_quota()
    next_url = request.args.get('next', url_for('app_pages.app_shell'))
    return render_template('p_upload_gate.html',
                           credits=q.get('credits', 0),
                           quota_per_upload=app.QUOTA_PER_UPLOAD,
                           next_url=next_url)


@app_pages_bp.route('/local-viewer')
@auth_required
def local_viewer():
    """Standalone page: open a local image/PDF, preview it, then upload to Cloudinary."""
    return render_template('app/local_preview.html')


@app_pages_bp.route('/store-room')
@auth_required
def store_room():
    """Store Room replaced by Creator Hub."""
    from flask import redirect, url_for
    return redirect(url_for('channels.creator_hub'))


_ACRONYM_CACHE = {}


def _resolve_abbreviations(college_id, branch_id, subject_id, subject_name, program):
    """Resolve college, department, and subject abbreviations efficiently with caching."""
    from methods.supabase_helper import init_supabase, make_acronym

    col_abbr = _ACRONYM_CACHE.get(f"col:{college_id}", "") if college_id else ""
    dept_abbr = _ACRONYM_CACHE.get(f"dept:{branch_id}", "") if branch_id else ""
    subj_abbr = _ACRONYM_CACHE.get(f"subj:{subject_id}", "") if subject_id else ""
    subject_code = _ACRONYM_CACHE.get(f"code:{subject_id}", "") if subject_id else ""

    if (not col_abbr and college_id) or (not dept_abbr and branch_id) or (subject_id and (not subj_abbr or not subject_code)):
        client_sb = init_supabase()
        if client_sb:
            if not col_abbr and college_id:
                try:
                    c_row = client_sb.table('colleges').select('name, abbreviation').eq('id', college_id).limit(1).execute()
                    if c_row.data:
                        col_abbr = (c_row.data[0].get('abbreviation') or make_acronym(c_row.data[0].get('name'))).strip().upper()
                        _ACRONYM_CACHE[f"col:{college_id}"] = col_abbr
                except Exception:
                    pass
            if not dept_abbr and branch_id:
                try:
                    d_row = client_sb.table('departments').select('name, abbreviation').eq('id', branch_id).limit(1).execute()
                    if d_row.data:
                        dept_abbr = (d_row.data[0].get('abbreviation') or make_acronym(d_row.data[0].get('name'))).strip().upper()
                        _ACRONYM_CACHE[f"dept:{branch_id}"] = dept_abbr
                except Exception:
                    pass
            if subject_id and (not subj_abbr or not subject_code):
                try:
                    s_row = client_sb.table('subjects').select('name, subject_code').eq('id', subject_id).limit(1).execute()
                    if s_row.data:
                        if not subject_code:
                            subject_code = (s_row.data[0].get('subject_code') or '').strip().upper()
                            _ACRONYM_CACHE[f"code:{subject_id}"] = subject_code
                        if not subj_abbr:
                            subj_abbr = make_acronym(s_row.data[0].get('name') or subject_name)
                            _ACRONYM_CACHE[f"subj:{subject_id}"] = subj_abbr
                except Exception:
                    pass

    if not subj_abbr and subject_name:
        subj_abbr = make_acronym(subject_name)

    if program and str(program).lower() != 'b.tech':
        prog_clean = re.sub(r'[^a-zA-Z0-9]', '', str(program)).upper()
        if not dept_abbr or dept_abbr in ('ALL', 'ABA', 'ALLBRANCHES'):
            dept_abbr = prog_clean

    if col_abbr == 'GHRCEG':
        col_abbr = 'GHRCE'
    if dept_abbr == 'ABA' and program and str(program).lower() == 'mba':
        dept_abbr = 'MBA'

    return col_abbr, dept_abbr, subj_abbr, subject_code


@app_pages_bp.route('/upload/progress/<uuid:upload_id>')
@auth_required
def upload_progress(upload_id):
    from methods.upload_progress import get_upload_stage
    user = session.get('user') or {}
    progress = get_upload_stage(user.get('uid') or user.get('id'), str(upload_id))
    response = jsonify(progress or {})
    response.headers['Cache-Control'] = 'no-store'
    return response


@app_pages_bp.route('/upload', methods=['GET', 'POST'])
@auth_required
def upload():
    if request.method != 'POST':
        import time as _t
        user_info = session.get('user', {})
        user_id = user_info.get('uid')
        prof_data = None
        completed_exams = []
        if user_id:
            if session.get('profile') and (_t.time() - float(session.get('profile_ts') or 0)) <= 300:
                prof_data = session.get('profile')
            else:
                try:
                    from methods.supabase_helper import get_student_profile
                    sp_res = get_student_profile(user_id)
                    if sp_res and sp_res.get('success'):
                        prof_data = sp_res.get('data')
                except Exception:
                    pass
            try:
                from cache_manager import get_cache
                cache = get_cache()
                ce_c_key = f"upload:completed_exams:{user_id}"
                cached_ce, _ = cache.l1.get(ce_c_key)
                if cached_ce is not None:
                    completed_exams = cached_ce
                else:
                    from services.recommendation_service import get_completed_exam_subjects_for_user
                    completed_exams = get_completed_exam_subjects_for_user(user_id=user_id, prof_data=prof_data)
                    cache.l1.set(ce_c_key, completed_exams, ttl=300)
            except Exception:
                pass
        try:
            from methods.feature_telemetry import log_feature_event
            log_feature_event(user_id, 'upload_intent', 'page_visit', path='/upload', req=request)
        except Exception:
            pass
        if user_id:
            try:
                from services.followup_service import record_event
                record_event('task.started', user_id, 'UPLOAD', reference_id='active_upload', step_reached='page_visit')
            except Exception:
                pass
        return render_template('p_upload.html', profile_data=prof_data, completed_exams=completed_exams, recent_exams=completed_exams)

    import app
    from methods.upload_progress import set_upload_stage
    upload_user = session.get('user') or {}
    progress_user = upload_user.get('uid') or upload_user.get('id')
    progress_id = request.form.get('progress_id', '')
    try:
        from uuid import UUID
        progress_id = str(UUID(progress_id)) if progress_id else ''
    except ValueError:
        progress_id = ''

    def report_stage(stage):
        set_upload_stage(progress_user, progress_id, stage)

    report_stage('validate')
    if 'upload_document' not in request.files:
        return jsonify(success=False, message="No file provided"), 400

    file = request.files['upload_document']
    if not file or not file.filename:
        return jsonify(success=False, message="No file selected"), 400

    if not app.validate_file_content(file, file.filename):
        return jsonify(success=False, message="File type not allowed or invalid file content. Allowed types: PDF, PNG, JPG, JPEG, WEBP, GIF"), 400

    import hashlib
    file.seek(0)
    file_bytes = file.read(app.MAX_FILE_SIZE + 1)
    file.seek(0)
    file_size = len(file_bytes)
    computed_file_hash = hashlib.sha256(file_bytes).hexdigest()

    if file_size > app.MAX_FILE_SIZE:
        return jsonify(success=False, message=f"File too large. Maximum size is {app.MAX_FILE_SIZE // (1024*1024)}MB"), 400

    if file_size == 0:
        return jsonify(success=False, message="File is empty"), 400

    try:
        import time
        import threading
        from methods.cloudinary_upload import upload_file_to_cloudinary
        from methods.supabase_helper import (
            save_file_record, init_supabase, recalculate_and_persist_user_rank,
            track_user_event, notify_all_new_upload
        )
        from methods.search_api import invalidate_search_cache
        from cache_manager import get_cache

        user_info = session.get('user', {})
        user_id = user_info.get('uid') or user_info.get('id') or ''
        user_email = user_info.get('email', '')
        user_name = user_info.get('name', '')

        subject = request.form.get('subject', '').strip()
        year = (request.form.get('Year') or request.form.get('year') or '').strip()
        doc_type = request.form.get('type', 'Other')
        document_type = request.form.get('document_type') or request.form.get('type') or 'Other'
        college_id = request.form.get('college_id', '').strip() or user_info.get('college_id') or (user_info.get('user_metadata') or {}).get('college_id', '')
        branch_id = request.form.get('branch_id', '').strip()
        subject_id = request.form.get('subject_id', '').strip()
        if not subject and subject_id:
            try:
                _sb = init_supabase()
                if _sb:
                    _s_res = _sb.table('subjects').select('name').eq('id', subject_id).limit(1).execute()
                    if _s_res.data:
                        subject = _s_res.data[0].get('name', '')
            except Exception:
                pass
        semester_raw = request.form.get('semester', '').strip()
        from routes.library import _normalize_study_kit_sem, _normalize_study_kit_exam, _STUDY_KIT_PRACTICAL_KINDS
        sem_roman = _normalize_study_kit_sem(semester_raw)
        semester = int(semester_raw) if semester_raw.isdigit() and 1 <= int(semester_raw) <= 8 else (
            {'I': 1, 'II': 2, 'III': 3, 'IV': 4, 'V': 5, 'VI': 6, 'VII': 7, 'VIII': 8}.get(sem_roman)
        )
        title_val = (request.form.get('title') or subject or '').strip()
        description_val = request.form.get('description', '').strip()
        program = request.form.get('program', 'b.tech').strip() or 'b.tech'
        unit = request.form.get('unit', '').strip()
        exam_type = request.form.get('exam_type', '').strip()
        session_val = (request.form.get('session') or '').strip()
        material_date = (request.form.get('material_date') or request.form.get('date') or request.form.get('exam_date') or '').strip()
        author_val = (request.form.get('author') or '').strip()
        practical_kind = (request.form.get('practical_kind') or request.form.get('kind') or '').strip()
        experiments_val = (request.form.get('experiments') or request.form.get('exps') or '').strip()
        from methods.upload_metadata import parse_upload_units
        units_list = parse_upload_units(request.form.getlist('units')) or parse_upload_units([unit])
        subject_code = request.form.get('subject_code', '').strip().upper()
        file_hash = request.form.get('file_hash', '').strip() or computed_file_hash
        material_request_id = request.form.get('material_request_id')

        # Enforce required Study Kit metadata on upload (exam date & experiments are optional)
        doc_cat_l = (document_type or doc_type or '').strip().lower()
        if doc_cat_l in ('papers', 'pyq', 'question_paper', 'notes', 'practical', 'practical_manual', 'lab'):
            if not college_id:
                return jsonify({'success': False, 'message': 'College is required.'}), 400
            if not branch_id:
                return jsonify({'success': False, 'message': 'Department is required.'}), 400
            if not sem_roman:
                return jsonify({'success': False, 'message': 'Semester (I-VIII) is required.'}), 400
            if material_date:
                try:
                    from datetime import datetime as _dt
                    _dt.strptime(material_date, '%Y-%m-%d')
                except ValueError:
                    return jsonify({'success': False, 'message': 'Date must be in YYYY-MM-DD format.'}), 400
            if doc_cat_l in ('papers', 'pyq', 'question_paper'):
                norm_exam = _normalize_study_kit_exam(exam_type)
                if norm_exam not in ('END', 'MID', 'RE'):
                    return jsonify({'success': False, 'message': 'Exam type (End Sem, Mid Sem, Re-Exam) is required for question papers.'}), 400
                et_u = exam_type.strip().upper()
                if et_u in ('CAE2', 'CAE-2', 'MSE2', 'MSE-2'):
                    exam_type = 'MSE2'
                elif norm_exam == 'MID':
                    exam_type = 'MSE1'
                elif norm_exam == 'END':
                    exam_type = 'ESE'
                elif norm_exam == 'RE':
                    exam_type = 'REEXAM'
            elif doc_cat_l == 'notes':
                if not units_list:
                    return jsonify({'success': False, 'message': 'At least one unit (U1-U5) is required for notes.'}), 400
            elif doc_cat_l in ('practical', 'practical_manual', 'lab'):
                if practical_kind not in _STUDY_KIT_PRACTICAL_KINDS:
                    return jsonify({'success': False, 'message': 'Practical kind (Lab manual, Record, Viva questions, Solutions) is required.'}), 400

        # Duplicate Document Prevention
        client_sb = init_supabase()
        if client_sb:
            if file_hash:
                try:
                    dup_res = client_sb.table('documents').select('id, title, status').eq('file_hash', file_hash).limit(1).execute()
                    if dup_res.data:
                        dup = dup_res.data[0]
                        dup_id = dup.get('id')
                        dup_title = dup.get('title') or 'Identical document'
                        return jsonify({
                            'success': False,
                            'is_duplicate': True,
                            'duplicate_id': dup_id,
                            'duplicate_url': f"/resources/{dup_id}" if dup_id else None,
                            'message': f"This exact document has already been uploaded as '{dup_title}'. Duplicate uploads are not permitted."
                        }), 409
                except Exception as dup_err:
                    logging.warning(f"[Duplicate Hash Check] {dup_err}")

            if user_id and subject_id and year and doc_type:
                try:
                    u_dup_res = client_sb.table('documents').select('id, title').eq('uploader_id', user_id).eq('subject_id', subject_id).eq('year', str(year)).eq('document_category', doc_type.lower()).limit(1).execute()
                    if u_dup_res.data:
                        dup = u_dup_res.data[0]
                        dup_id = dup.get('id')
                        return jsonify({
                            'success': False,
                            'is_duplicate': True,
                            'duplicate_id': dup_id,
                            'duplicate_url': f"/resources/{dup_id}" if dup_id else None,
                            'message': f"You have already uploaded this {doc_type} document for this subject & academic year."
                        }), 409
                except Exception as u_dup_err:
                    logging.warning(f"[User Duplicate Check] {u_dup_err}")

        # Pricing data
        price_raw = request.form.get('price', '').strip()
        coupon_raw = request.form.get('coupon_code', '').strip().upper()
        disc_raw = request.form.get('coupon_discount', '').strip()
        pricing_data = None
        if price_raw:
            try:
                price_val = round(float(price_raw), 2)
                if price_val > 0:
                    price_val = max(1.0, min(5000.0, price_val))
                    pricing_data = {'is_paid': True, 'price': price_val, 'seller_id': user_id}
                    if coupon_raw and coupon_raw.isalnum():
                        try:
                            disc_val = max(1, min(90, int(disc_raw or 10)))
                            pricing_data['coupon_code'] = coupon_raw[:12]
                            pricing_data['coupon_discount'] = disc_val
                        except (ValueError, TypeError):
                            pass
            except (ValueError, TypeError):
                pass

        if pricing_data:
            description_val = json.dumps({'text_description': description_val, 'pricing': pricing_data})

        _ext = file.filename.rsplit('.', 1)[-1].lower() if '.' in file.filename else 'jpg'
        folder_map = {
            'papers': 'pyq',
            'notes': 'notes',
            'practical': 'practical',
            'syllabus': 'syllabus',
            'assisment': 'other',
            'timetable': 'other',
            'question_bank': 'pyq'
        }
        cloudinary_folder = folder_map.get(doc_type, 'uploads')

        # Academic verification checks
        verification_issues = []
        if (not subject_id or subject_id == '__other__') and document_type.lower() != 'question_bank':
            verification_issues.append(f"Subject selection is required (provided subject: '{subject or 'None'}')")

        if not (year.isdigit() and len(year) == 4 and 1990 <= int(year) <= 2035):
            verification_issues.append(f"Academic year '{year}' invalid or requires verification")

        # Resolve acronyms and abbreviations
        col_abbr_form = (request.form.get('college_abbr') or '').strip().upper()
        dept_abbr_form = (request.form.get('branch_abbr') or request.form.get('department_abbr') or '').strip().upper()
        subj_abbr_form = (request.form.get('subject_abbr') or '').strip().upper()

        col_abbr, dept_abbr, subj_abbr, resolved_code = _resolve_abbreviations(college_id, branch_id, subject_id, subject, program)
        col_abbr = col_abbr_form or col_abbr
        dept_abbr = dept_abbr_form or dept_abbr
        subj_abbr = subj_abbr_form or subj_abbr
        subject_code = subject_code or resolved_code

        # Build standardized descriptive title
        prefix_tags = [p for p in [col_abbr, dept_abbr, subj_abbr] if p]
        header = " - ".join(prefix_tags)
        if subject_code and subject_code not in header:
            header = f"{header} ({subject_code})" if header else subject_code

        cat_title = document_type.replace('_', ' ').title()
        unit_clean = re.sub(r'[^a-zA-Z0-9]', '', unit or '')

        if not title_val or len(title_val) < 3 or title_val.lower() == (subject or '').lower():
            detail_parts = [p for p in [unit, cat_title, year] if p]
            title_val = f"{header} - {' • '.join(detail_parts)}" if header else " • ".join(detail_parts)
        elif header and not title_val.startswith(col_abbr) and not title_val.startswith(header) and header not in title_val:
            title_val = f"{header} - {title_val}"

        if title_val:
            title_val = re.sub(r'\bGHRCEG\b', 'GHRCE', title_val)
            if program and str(program).lower() == 'mba':
                title_val = re.sub(r'\bABA\b', 'MBA', title_val)

        # Standardized file name
        fn_components = [p for p in [
            col_abbr, dept_abbr, subj_abbr, subject_code, exam_type,
            unit_clean, cat_title.replace(' ', ''), str(year)
        ] if p]
        _base = "_".join(re.sub(r'[^a-zA-Z0-9]', '', c) for c in fn_components) if fn_components else f"upload_{int(time.time())}"
        original_filename = f"{_base}.{_ext}"
        original_filename = re.sub(r'\bGHRCEG\b', 'GHRCE', original_filename)
        if program and str(program).lower() == 'mba':
            original_filename = re.sub(r'\bABA\b', 'MBA', original_filename)

        file_type_category = {
            'pdf': 'pdf',
            'doc': 'document', 'docx': 'document', 'txt': 'document',
            'ppt': 'presentation', 'pptx': 'presentation',
            'xls': 'spreadsheet', 'xlsx': 'spreadsheet',
            'png': 'image', 'jpg': 'image', 'jpeg': 'image', 'gif': 'image', 'webp': 'image',
            'zip': 'archive', 'rar': 'archive', '7z': 'archive'
        }.get(_ext, 'file')

        # 1. Document scanning, shadow removal, book merge & image watermark (admin-controlled)
        report_stage('process')
        from services.admin_service import get_site_settings
        upload_settings = get_site_settings() or {}
        back_file = request.files.get('back_side_document') or request.files.get('back_side')
        has_back_side = bool(back_file and back_file.filename) or (request.form.get('has_back_side') == 'true')
        scan_mode = (upload_settings.get('upload_image_filter') or request.form.get('scan_mode', 'gray')).lower()
        deskew_enabled = upload_settings.get('upload_deskew_enabled', True) is not False
        wm_enabled = upload_settings.get('upload_image_watermark_enabled', True) is not False
        wm_type = (upload_settings.get('upload_watermark_type') or 'logo').lower()
        wm_text = (upload_settings.get('upload_watermark_text') or 'AbhiHub').strip() or 'AbhiHub'
        wm_loc = (upload_settings.get('upload_watermark_location') or 'bottom-right').lower()
        wm_opacity = float(upload_settings.get('upload_watermark_opacity', 0.40) or 0.40)
        compression_enabled = upload_settings.get('upload_compression_enabled', True) is not False

        file_to_upload = file
        already_scanned_image = False
        if file_type_category == 'image':
            try:
                from services.doc_scanner import process_paper_scan
                file.seek(0)
                front_bytes = file.read()
                back_bytes = back_file.read() if (has_back_side and back_file) else None

                processed_bytes = process_paper_scan(
                    front_bytes=front_bytes,
                    back_bytes=back_bytes,
                    is_two_sided=bool(has_back_side and back_bytes),
                    mode=scan_mode,
                    no_deskew=not deskew_enabled,
                    apply_watermark=wm_enabled,
                    watermark_type=wm_type,
                    watermark_text=wm_text,
                    watermark_location=wm_loc,
                    watermark_opacity=wm_opacity,
                )

                if processed_bytes:
                    processed_stream = io.BytesIO(processed_bytes)
                    processed_stream.filename = original_filename
                    file_size = len(processed_bytes)
                    file_to_upload = processed_stream
                    already_scanned_image = True
            except Exception as scan_err:
                logging.warning(f"[UPLOAD] Document scanning exception, using standard upload: {scan_err}")
                file.seek(0)
                file_to_upload = file

        report_stage('store')
        upload_result = upload_file_to_cloudinary(
            file_data=file_to_upload,
            filename=original_filename,
            user_id=user_id or user_name.replace(' ', '_'),
            folder=cloudinary_folder,
            compress=(not already_scanned_image) and compression_enabled
        )

        if not upload_result.get('success'):
            err_msg = upload_result.get('error', 'Unknown storage error')
            try:
                from observability.alerts import report_critical_incident
                report_critical_incident(
                    name="Upload Storage Failure",
                    message=f"Upload failed: {original_filename} ({file_size} bytes)",
                    route="/upload",
                    cause=f"Cloudinary storage error: {err_msg}",
                    account={"uid": user_id, "email": user_email, "name": user_name},
                    feature="upload",
                    metadata={"filename": original_filename, "size": file_size, "user_id": user_id, "error": str(err_msg)}
                )
            except Exception:
                pass
            return jsonify(
                success=False,
                message=f"Upload failed: {err_msg}"
            ), 500

        logging.info("[UPLOAD] Upload stored; saving document record")

        # 2. Save record to DB
        _save_fn = getattr(app, 'save_file_record', None) or save_file_record
        report_stage('register')
        file_record_result = _save_fn(
            user_id=user_id,
            user_email=user_email,
            file_name=original_filename,
            file_url=upload_result['secure_url'],
            file_type=file_type_category,
            file_size=upload_result.get('bytes') or file_size,
            cloudinary_public_id=upload_result['public_id'],
            subject_name=subject,
            document_type=document_type.lower(),
            year=year,
            college_id=college_id if college_id else None,
            branch_id=branch_id if branch_id else None,
            title=title_val,
            description=description_val,
            subject_id=subject_id if subject_id else None,
            semester=semester,
            program=program,
            exam_type=exam_type,
            subject_code=subject_code,
            file_hash=file_hash,
            session=session_val,
            material_date=material_date,
            units=units_list,
            author=author_val,
            practical_kind=practical_kind,
            experiments=experiments_val
        )

        doc_id = (file_record_result.get('data') or {}).get('id')
        record_saved = bool(file_record_result.get('success') and doc_id)
        if not record_saved:
            logging.error("[UPLOAD] Document registration failed for stored asset %s", upload_result.get('public_id'))
            return jsonify(
                success=False,
                message="Your file was stored, but its document record could not be saved. Please contact support before uploading it again.",
                public_id=upload_result.get('public_id')
            ), 500
        err_detail = '; '.join(verification_issues) if verification_issues else (file_record_result.get('message', '') if not record_saved else '')
        pending_admin = bool(verification_issues or not record_saved)

        # Flag for admin review if needed
        if pending_admin:
            logging.warning(f"[UPLOAD FLAGGED FOR ADMIN] File: {upload_result['public_id']} Reason: {err_detail}")
            try:
                client_sb = init_supabase()
                if client_sb:
                    client_sb.table('storage_assets').upsert({
                        'provider': 'cloudinary',
                        'provider_public_id': upload_result.get('public_id'),
                        'filename': original_filename,
                        'public_url': upload_result.get('secure_url'),
                        'mime': upload_result.get('format', 'unknown'),
                        'status': 'NEEDS_ADMIN_REVIEW',
                        'notes': f"Verification note: {err_detail}"
                    }, on_conflict='provider,provider_public_id').execute()

                    client_sb.table('notifications').insert({
                        'user_id': user_id,
                        'type': 'upload_flagged_for_admin',
                        'title': f"Quick check on your upload: {original_filename[:35]}",
                        'message': "Your file is saved and queued for a quick quality check. We'll let you know as soon as it's live!",
                        'is_read': False
                    }).execute()

                    if doc_id:
                        client_sb.table('documents').update({
                            'status': 'pending',
                            'verification_notes': err_detail
                        }).eq('id', doc_id).execute()
            except Exception as admin_rep_err:
                logging.warning(f"[UPLOAD ADMIN REPORT NOTE] {admin_rep_err}")

        # 3. Post-upload XP, quota & cache invalidation
        report_stage('finish')
        cat = document_type.lower()
        credits_granted = 0
        try:
            credits_granted = app._grant_upload_credits(cat) or 0
        except Exception:
            pass
        if user_id:
            try:
                from methods.payment_plans import grant_study_kit_access
                sk_client = init_supabase_admin() or init_supabase()
                sk_days = 3 if cat in ('notes', 'note') else (2 if cat in ('papers', 'paper', 'pyq', 'question_paper', 'question_bank') else 0)
                if sk_days and sk_client:
                    sk_until = grant_study_kit_access(sk_client, user_id, sk_days)
                    if sk_until:
                        if isinstance(session.get('profile'), dict):
                            session['profile']['study_kit_expires_at'] = sk_until
                            session.modified = True
                        if isinstance(session.get('user'), dict):
                            session['user']['study_kit_expires_at'] = sk_until
                            session.modified = True
            except Exception as sk_err:
                logging.warning(f"[UPLOAD] Study Kit grant failed: {sk_err}")

        raw_pts = getattr(app, 'POINTS_MAP', {}).get(cat, getattr(app, 'DEFAULT_POINTS', 50))
        xp_gained = round(raw_pts * 0.5, 2)
        new_score = 0.0
        try:
            profile_row = session.get('profile') or {}
            new_score = round(float(profile_row.get('reputation_score') or 0.0) + xp_gained, 2)
        except Exception:
            pass

        try:
            invalidate_search_cache()
            c_mgr = get_cache()
            if c_mgr:
                c_mgr.invalidate_files()
                c_mgr.invalidate_dropdowns()
                c_mgr.bump_version()
        except Exception as cache_err:
            logging.warning(f"[UPLOAD] Cache invalidation note: {cache_err}")

        total_uploads = 1
        try:
            prof = session.get('profile') or {}
            cached_cnt = prof.get('total_contributions') or prof.get('total_uploads')
            total_uploads = int(cached_cnt) + 1 if cached_cnt is not None else 1
        except Exception:
            total_uploads = 1

        # 4. Async background worker for analytics, notifications, indexing
        def _bg_post_upload(u_id, u_email, d_id, s_id, sem, d_type, m_req_id, d_title, s_name):
            try:
                track_user_event(u_id, 'UPLOAD', {
                    'document_id': d_id,
                    'subject_id': s_id,
                    'semester': sem,
                    'document_type': d_type
                })
            except Exception:
                pass
            if m_req_id and d_id:
                try:
                    c = init_supabase()
                    if c:
                        c.table('material_requests').update({
                            'status': 'accepted',
                            'responder_id': u_id,
                            'responder_email': u_email,
                            'response_message': f"Uploaded file {d_id}",
                            'response_document_id': d_id,
                            'responded_at': 'now()'
                        }).eq('id', m_req_id).execute()
                except Exception:
                    pass
            try:
                trigger_fn = getattr(app, '_trigger_indexnow', None)
                if trigger_fn:
                    trigger_fn([
                        f"https://{getattr(app, 'BASE_DOMAIN', 'www.abhihub.edu.eu.org')}/pyq",
                        f"https://{getattr(app, 'BASE_DOMAIN', 'www.abhihub.edu.eu.org')}/resources/{d_id}" if d_id else None,
                    ])
            except Exception:
                pass
            try:
                recalculate_and_persist_user_rank(u_id)
            except Exception:
                pass
            try:
                from cache_manager import invalidate_home_cache
                invalidate_home_cache(u_id)
            except Exception:
                pass
            try:
                notify_all_new_upload(doc_id=d_id, title=d_title, uploader_id=u_id, subject=s_name)
            except Exception as ex:
                logging.warning(f"[UPLOAD NOTIFY] notify_all_new_upload failed: {ex}")

        threading.Thread(
            target=_bg_post_upload,
            args=(user_id, user_email, doc_id, subject_id or None, semester, cat, material_request_id, title_val, subject),
            daemon=True
        ).start()

        upload_message = (
            f"File uploaded to cloud storage successfully! Flagged for admin verification ({err_detail})."
            if pending_admin else
            "File submitted for verification."
        )

        if user_id:
            try:
                from services.followup_service import record_event
                record_event('task.completed', user_id, 'UPLOAD', reference_id='active_upload', metadata={'doc_id': doc_id, 'title': title_val})
            except Exception:
                pass

        return jsonify(
            success=True,
            pending_admin=pending_admin,
            message=upload_message,
            file_url=upload_result['secure_url'],
            public_id=upload_result['public_id'],
            document={
                'id': doc_id,
                'title': title_val,
                'url': f"/resources/{doc_id}" if doc_id else upload_result['secure_url'],
                'subject': subject,
                'semester': semester,
                'document_type': cat
            },
            contribution={
                'xp_earned': xp_gained,
                'total_xp': new_score,
                'total_contributions': total_uploads
            },
            data={
                'record_id': doc_id,
                'resource_id': doc_id,
                'resource_url': f"/resources/{doc_id}" if doc_id else None,
                'url': upload_result['secure_url'],
                'title': title_val,
                'subject': subject,
                'semester': semester,
                'document_type': cat,
                'public_id': upload_result['public_id'],
                'file_size': upload_result.get('bytes') or file_size,
                'file_type': file_type_category,
                'is_paid': bool(pricing_data),
                'price': float(pricing_data.get('price', 0)) if pricing_data else 0.0,
                'compressed': bool(upload_result.get('bytes') and upload_result['bytes'] < file_size),
                'credits_granted': credits_granted,
                'credits_remaining': (getattr(app, '_get_quota', lambda: {})() or {}).get('credits', 0),
                'xp_gained': xp_gained,
                'new_score': new_score,
                'total_contributions': total_uploads
            }
        ), 200

    except Exception as e:
        logging.error(f"[UPLOAD EXCEPTION] Upload error: {e}")
        try:
            from observability.alerts import report_critical_incident
            report_critical_incident(
                name="Upload Exception",
                message=f"Critical server error during upload: {str(e)}",
                route="/upload",
                cause=f"Unhandled exception {type(e).__name__}: {str(e)}",
                account={"uid": session.get('user', {}).get('uid'), "email": session.get('user', {}).get('email')},
                feature="upload",
                metadata={"error": str(e)}
            )
        except Exception:
            pass
        return jsonify(
            success=False,
            message=f"Upload failed: {str(e)}"
        ), 500


@app_pages_bp.route('/dashboard/suggest')
@auth_required
def suggest():
    """Deprecated: now forwards to V2 suggest (taxonomy + intent detection)."""
    q = request.args.get('q', '').strip()
    college_id = request.args.get('college_id', '').strip() or None
    if not q:
        return jsonify({"subjects": [], "types": [], "authors": []})
    try:
        from methods.search_api import get_suggestions_payload
        payload = get_suggestions_payload(q, college_id=college_id)
        subjects = [s['title'] for s in payload.get('groups', {}).get('subjects', [])]
        branches = [b['title'] for b in payload.get('groups', {}).get('branches', [])]
        return jsonify({"subjects": subjects, "types": branches, "authors": [], "v2": payload})
    except Exception as e:
        logging.warning(f"[suggest] V2 suggest error: {e}")
        return jsonify({"subjects": [], "types": [], "authors": []})





@app_pages_bp.route('/dashboard/search', methods=['POST', 'GET'])
@auth_required
def search():
    """Search entry point — redirects to home where search panel opens."""
    search_query = request.form.get('search') or request.args.get('search', '')
    if not search_query:
        return redirect(url_for('app_pages.home'))
    return redirect(url_for('app_pages.home', q=search_query))


@app_pages_bp.route('/dashboard/static/search.json')
@auth_required
def search_in():
    search_file = os.path.join(current_app.root_path, 'premium/static/search.json')
    try:
        with open(search_file, 'r') as f:
            searches = json.load(f)
        return jsonify(searches), 200
    except Exception:
        return jsonify({'status': 'error'}), 500


@app_pages_bp.route('/dashboard/save_search', methods=['POST'])
@auth_required
def save_search():
    """Persist a search query — writes to search_analytics DB (not flat file)."""
    search_data = request.get_json()
    search_query = search_data.get('searchquery') if search_data else None
    if not search_query:
        return jsonify({'status': 'noop'}), 200
    try:
        from methods.supabase_helper import init_supabase
        client = init_supabase()
        if client:
            user = session.get('user', {})
            user_id = user.get('uid') or session.get('user_id')
            client.table('search_analytics').insert({
                'query': search_query,
                'results_count': search_data.get('results_count', 0),
                'user_id': user_id
            }).execute()
        return jsonify({'status': 'success'}), 200
    except Exception as e:
        logging.warning(f"[save_search] DB insert failed (non-fatal): {e}")
        return jsonify({'status': 'ok'}), 200  # non-fatal — never block UX


@app_pages_bp.route('/memorywall')
@auth_required
def memorywall_dashboard():
    """Creator dashboard — shows wall status, share link, stats, and recent activity."""
    from methods.know_me import get_wall_by_user, get_recent_responses, get_dashboard_metrics
    user = session.get('user', {})
    user_id = user.get('uid')
    wall_result = get_wall_by_user(user_id)
    wall = wall_result.get('data') if wall_result.get('success') else None

    dashboard_data = None
    recent_responses = []
    if wall:
        dashboard_data = get_dashboard_metrics(wall['id'])
        recent_responses = get_recent_responses(wall['id'], limit=5)

    return render_template(
        'know_me/dashboard.html',
        wall=wall,
        user=user,
        dashboard_data=dashboard_data,
        recent_responses=recent_responses
    )


@app_pages_bp.route('/memorywall/create', methods=['GET', 'POST'])
@auth_required
def memorywall_create():
    """Create a new MemoryWall."""
    from methods.know_me import get_wall_by_user, create_wall
    user = session.get('user', {})
    user_id = user.get('uid')

    existing = get_wall_by_user(user_id)
    if existing.get('success') and existing.get('data'):
        return redirect(url_for('app_pages.memorywall_dashboard'))

    if request.method == 'POST':
        title = (request.form.get('title') or '').strip()[:80]
        college = (request.form.get('college') or '').strip()[:100]
        branch = (request.form.get('branch') or '').strip()[:100]
        try:
            grad_year = int(request.form.get('graduation_year') or 0) or None
        except ValueError:
            grad_year = None

        if not title:
            return render_template('know_me/create.html', error='Please enter a title.', user=user)

        result = create_wall(user_id, title, college, branch, grad_year)
        if result.get('success') or result.get('message') == 'already_exists':
            return redirect(url_for('app_pages.memorywall_dashboard'))
        else:
            return render_template('know_me/create.html',
                                   error='Something went wrong. Please try again.', user=user)

    return render_template('know_me/create.html', user=user)


@app_pages_bp.route('/m/<slug>')
def memorywall_public(slug):
    """Public submission page — no auth required."""
    from methods.know_me import get_wall_by_slug
    from flask import abort
    result = get_wall_by_slug(slug)
    if not result.get('success') or not result.get('data'):
        abort(404)
    wall = result['data']
    if wall.get('status') == 'closed':
        return render_template('know_me/closed.html', wall=wall), 410
    return render_template('know_me/public_wall.html', wall=wall)


@app_pages_bp.route('/memorywall/reveal/<wall_id>')
@auth_required
def memorywall_reveal(wall_id):
    """Reveal page — authenticated wall owner only."""
    from flask import abort
    from methods.know_me import reveal_wall, get_wall_by_user, get_dashboard_metrics, generate_personality_summary
    from methods.know_me_generator import generate_wordcloud, generate_signature_wall, upload_to_firebase

    user = session.get('user', {})
    user_id = user.get('uid')

    owner_check = get_wall_by_user(user_id)
    if not owner_check.get('success') or not owner_check.get('data'):
        abort(403)
    if owner_check['data']['id'] != wall_id:
        abort(403)

    data = reveal_wall(wall_id)
    responses = data.get('responses', [])
    word_list = data.get('word_list', [])
    words = data.get('words', [])

    try:
        from methods.know_me import increment_view_count
        increment_view_count(wall_id)
    except Exception:
        pass

    metrics = get_dashboard_metrics(wall_id)
    personality_summary = generate_personality_summary(metrics)

    from methods.redis_client import cache_get_json, cache_set_json
    cached_know_me = cache_get_json(f"cache:know_me:{wall_id}")
    if cached_know_me and isinstance(cached_know_me, dict):
        wc_path = cached_know_me.get('wc_path', '')
        sw_path = cached_know_me.get('sw_path', '')
        wc_firebase = cached_know_me.get('wc_firebase', '')
        sw_firebase = cached_know_me.get('sw_firebase', '')
    else:
        wc_path = generate_wordcloud(word_list, wall_id)
        sig_urls = [
            r['signature'][0]['signature_url']
            for r in responses
            if r.get('signature') and r['signature'][0].get('signature_url')
        ]
        sw_path = generate_signature_wall(sig_urls, wall_id)

        wc_firebase = ""
        sw_firebase = ""
        try:
            if wc_path:
                wc_firebase = upload_to_firebase(wc_path, f"know_me/{wall_id}/wordcloud.png")
            if sw_path:
                sw_firebase = upload_to_firebase(sw_path, f"know_me/{wall_id}/signature_wall.png")
        except Exception as e:
            logging.warning(f"[MemoryWall] Firebase upload skipped: {e}")

        cache_set_json(f"cache:know_me:{wall_id}", {
            'wc_path': wc_path,
            'sw_path': sw_path,
            'wc_firebase': wc_firebase,
            'sw_firebase': sw_firebase
        }, ttl_seconds=86400 * 7)

    wall = owner_check['data']
    return render_template('know_me/reveal.html',
                           wall=wall, user=user,
                           responses=responses,
                           words=words,
                           wc_path=wc_path,
                           sw_path=sw_path,
                           wc_firebase=wc_firebase,
                           sw_firebase=sw_firebase,
                           metrics=metrics,
                           personality_summary=personality_summary)


@app_pages_bp.route('/profile/<user_id>')
@app_pages_bp.route('/peer/<user_id>')
def peer_profile(user_id):
    """Legacy peer profile route — permanent 301 redirect to canonical /u/<user_id>."""
    return redirect(url_for('app_pages.instagram_profile', user_id=user_id), code=301)


@app_pages_bp.route('/u/<user_id>')
def instagram_profile(user_id):
    """Public, Instagram-friendly profile page with OG meta tags for sharing."""
    from flask import abort
    import app
    from methods.supabase_helper import init_supabase, init_supabase_admin
    from methods.payment_plans import is_user_premium

    client = init_supabase_admin() or init_supabase()
    if not client:
        abort(500)

    cache = None
    try:
        from cache_manager import get_cache
        cache = get_cache()
    except Exception:
        pass

    target_id = user_id
    if not app.validate_uuid(user_id):
        h_c_key = f"u_handle:{user_id.lower()}"
        cached_tid, _ = cache.l1.get(h_c_key) if cache else (None, False)
        if cached_tid is not None:
            target_id = cached_tid
        else:
            clean_name = user_id.lstrip('@').strip().lower()
            spaced_name = clean_name.replace('-', ' ').replace('_', ' ')
            try:
                m1 = client.table('profiles').select('id').ilike('email', f"{clean_name}@%").limit(1).execute()
                if m1.data:
                    target_id = m1.data[0]['id']
                else:
                    m2 = client.table('profiles').select('id').ilike('full_name', f"%{spaced_name}%").limit(1).execute()
                    if m2.data:
                        target_id = m2.data[0]['id']
                    else:
                        abort(404)
                if cache:
                    cache.l1.set(h_c_key, target_id, ttl=600)
            except Exception:
                abort(404)

    prof_c_key = f"u_profile:{target_id}"
    cached_bundle, _ = cache.l1.get(prof_c_key) if cache else (None, False)
    if cached_bundle is not None:
        peer = cached_bundle['peer']
        uploads = cached_bundle['uploads']
        referred = cached_bundle['referred']
        memory_wall = cached_bundle['memory_wall']
        campus_peers = cached_bundle['campus_peers']
        user_badges = cached_bundle['user_badges']
        is_founding_ambassador = cached_bundle['is_founding_ambassador']
        buyer_reviews = cached_bundle['buyer_reviews']
        is_private = cached_bundle['is_private']
        og_title = cached_bundle['og_title']
        og_description = cached_bundle['og_description']
    else:
      try:
        pr = None
        for sel in (
            'id, full_name, email, rank_title, reputation_score, is_verified, referral_code, college_id, department_id, show_identity, is_private, subscription_tier, subscription_expires_at, colleges(name), departments(name, abbreviation)',
            'id, full_name, email, rank_title, reputation_score, is_verified, referral_code, college_id, department_id, subscription_tier, subscription_expires_at',
        ):
            try:
                pr = client.table('profiles').select(sel).eq('id', target_id).limit(1).execute()
                break
            except Exception:
                pr = None
        if not pr or not pr.data:
            abort(404)
        p = pr.data[0]

        show_id = bool(p.get('show_identity', True))
        is_private = bool(p.get('is_private', False))
        email_prefix = (p.get('email') or '').split('@')[0]
        display_name = (p.get('full_name') if show_id else email_prefix) or email_prefix or 'Student'

        academic = {}
        try:
            st = client.table('students') \
                .select('pursuing_year, year_of_joining') \
                .eq('profile_id', target_id).limit(1).execute()
            if st.data:
                academic = st.data[0]
        except Exception:
            pass
        col_rel = p.get('colleges') if isinstance(p.get('colleges'), dict) else {}
        dept_rel = p.get('departments') if isinstance(p.get('departments'), dict) else {}
        college_name = col_rel.get('name', '')
        dept_name = dept_rel.get('name') or dept_rel.get('abbreviation') or ''
        peer = {
            'id': p.get('id'),
            'name': display_name,
            'display_name': display_name,
            'username': email_prefix or str(p.get('id'))[:8],
            'email': p.get('email', '') if show_id else '',  # Never leak unless opted in
            'rank_title': p.get('rank_title', 'Student'),
            'reputation_score': p.get('reputation_score', 0),
            'is_verified': p.get('is_verified', False),
            'is_premium': is_user_premium(p)[0],
            'referral_code': p.get('referral_code', ''),
            'college_name': college_name,
            'department_name': dept_name,
            'pursuing_year': academic.get('pursuing_year') or '',
            'year_of_joining': academic.get('year_of_joining') or '',
            'is_private': is_private,
        }
      except Exception as e:
        logging.error(f"[u/profile] {e}")
        abort(404)

    if cached_bundle is None:
      uploads = []
      buyer_reviews = []
      try:
        docs = client.table('documents') \
            .select('id, title, document_category, view_count, subjects(name)') \
            .eq('uploader_id', target_id).eq('status', 'approved') \
            .order('created_at', desc=True).limit(12).execute()
        for d in (docs.data or []):
            uploads.append({
                'record_id': d.get('id'),
                'file-name': d.get('title') or 'Untitled',
                'type': d.get('document_category') or 'papers',
                'subject': (d.get('subjects') or {}).get('name', ''),
                'views': d.get('view_count', 0),
            })
      except Exception:
        pass

      memory_wall = {'exists': False, 'is_open': False, 'url': '', 'response_count': 0}
      try:
        from methods.know_me import get_wall_by_user
        wall_result = get_wall_by_user(target_id)
        wall = wall_result.get('data') if wall_result.get('success') else None
        if wall:
            memory_wall = {
                'exists': True,
                'is_open': wall.get('status', 'open') != 'closed',
                'url': url_for('app_pages.memorywall_public', slug=wall.get('slug')),
                'response_count': wall.get('response_count') or 0,
            }
      except Exception:
        pass

      referred = []
      try:
        views = client.table('document_views') \
            .select('document_id, documents(id, title, document_category, subjects(name))') \
            .eq('user_id', target_id).order('accessed_at', desc=True).limit(8).execute()
        seen = set()
        for v in (views.data or []):
            doc = v.get('documents') or {}
            did = doc.get('id')
            if did and did not in seen:
                seen.add(did)
                referred.append({
                    'record_id': did,
                    'file-name': doc.get('title') or 'Untitled',
                    'type': doc.get('document_category') or 'notes',
                    'subject': (doc.get('subjects') or {}).get('name', ''),
                })
      except Exception:
        pass

    crush_state = {'is_crush': False, 'is_match': False, 'crushes_remaining': 2, 'is_self': False}
    viewer_id = session.get('user', {}).get('uid')
    if viewer_id:
        if viewer_id == target_id:
            crush_state['is_self'] = True
        else:
            year = datetime.utcnow().year
            try:
                ac = init_supabase_admin() or client
                i_crushed = bool(ac.table('user_crushes').select('id')
                    .eq('from_user', viewer_id).eq('to_user', target_id).eq('year', year).execute().data)
                they_crushed = bool(ac.table('user_crushes').select('id')
                    .eq('from_user', target_id).eq('to_user', viewer_id).eq('year', year).execute().data)
                used = (ac.table('user_crushes').select('id', count='exact')
                    .eq('from_user', viewer_id).eq('year', year).execute().count or 0)
                crush_state = {
                    'is_crush': i_crushed,
                    'is_match': i_crushed and they_crushed,
                    'crushes_remaining': max(0, 2 - used),
                    'is_self': False,
                }
            except Exception:
                pass

    if cached_bundle is None:
      campus_peers = []
      try:
        col_id = p.get('college_id')
        dept_id = p.get('department_id')
        seen_ids = {target_id}

        def _format_cp(cp, tag):
            c_name = ((cp.get('colleges') or {}).get('name') or '').strip()
            d_obj = cp.get('departments') or {}
            d_name = (d_obj.get('abbreviation') or d_obj.get('name') or '').strip()
            return {
                'id': cp.get('id'),
                'name': cp.get('full_name') or 'Student',
                'rank_title': cp.get('rank_title') or 'Student',
                'reputation_score': int(cp.get('reputation_score') or 0),
                'is_verified': bool(cp.get('is_verified', False)),
                'is_premium': is_user_premium(cp)[0],
                'college_name': c_name,
                'department_name': d_name,
                'network_tag': tag,
            }

        # 1. Classmates from same department
        if dept_id:
            try:
                res_d = client.table('profiles').select(
                    'id, full_name, role, rank_title, reputation_score, is_verified, subscription_tier, subscription_expires_at, college_id, colleges(name), department_id, departments(name, abbreviation)'
                ).neq('id', target_id).eq('department_id', dept_id).order('reputation_score', desc=True).limit(6).execute()
                for cp in (res_d.data or []):
                    if cp.get('id') not in seen_ids:
                        seen_ids.add(cp.get('id'))
                        campus_peers.append(_format_cp(cp, 'Classmate'))
            except Exception:
                pass

        # 2. Campus peers from same college
        if col_id and len(campus_peers) < 6:
            try:
                res_c = client.table('profiles').select(
                    'id, full_name, rank_title, reputation_score, is_verified, subscription_tier, subscription_expires_at, college_id, colleges(name), department_id, departments(name, abbreviation)'
                ).neq('id', target_id).eq('college_id', col_id).order('reputation_score', desc=True).limit(6).execute()
                for cp in (res_c.data or []):
                    if cp.get('id') not in seen_ids:
                        seen_ids.add(cp.get('id'))
                        campus_peers.append(_format_cp(cp, 'Campus Peer'))
            except Exception:
                pass

        # 3. Fill up to 6 with top platform study peers
        if len(campus_peers) < 6:
            try:
                res_top = client.table('profiles').select(
                    'id, full_name, rank_title, reputation_score, is_verified, subscription_tier, subscription_expires_at, college_id, colleges(name), department_id, departments(name, abbreviation)'
                ).neq('id', target_id).order('reputation_score', desc=True).limit(10).execute()
                for cp in (res_top.data or []):
                    if cp.get('id') not in seen_ids and len(campus_peers) < 6:
                        seen_ids.add(cp.get('id'))
                        campus_peers.append(_format_cp(cp, 'Study Network'))
            except Exception:
                pass
      except Exception as e:
        logging.error(f"[campus_peers] {e}")

      og_title = f"{peer['name']} on AbhiHub"
      og_description = f"{peer['name']} has shared {len(uploads)} study materials on AbhiHub."

      from methods.gamification_service import get_user_badges, get_college_ambassador_status
      user_badges = get_user_badges(target_id)
      amb_info = get_college_ambassador_status(p.get('college_id')) if p.get('college_id') else {}
      is_founding_ambassador = bool((amb_info.get('founding_ambassador') or {}).get('id') == target_id)

      if uploads:
        try:
            doc_ids = [u['record_id'] for u in uploads]
            rev_res = client.table('document_comments') \
                .select('id, content, created_at, user_id, profiles(full_name, email)') \
                .in_('document_id', doc_ids).eq('is_deleted', False).limit(6).execute()
            for r in (rev_res.data or []):
                rp = r.get('profiles') or {}
                reviewer_name = rp.get('full_name') or (rp.get('email', '').split('@')[0]) or 'Student'
                buyer_reviews.append({
                    'id': r.get('id'),
                    'content': r.get('content'),
                    'reviewer_name': reviewer_name,
                    'created_at': (r.get('created_at') or '')[:10]
                })
        except Exception:
            pass

      if cache:
        cache.l1.set(prof_c_key, {
            'peer': peer,
            'uploads': uploads,
            'referred': referred,
            'memory_wall': memory_wall,
            'campus_peers': campus_peers,
            'user_badges': user_badges,
            'is_founding_ambassador': is_founding_ambassador,
            'buyer_reviews': buyer_reviews,
            'is_private': is_private,
            'og_title': og_title,
            'og_description': og_description,
        }, ttl=180)

    og_img_url = url_for('seo.og_image_default', _external=True) if is_private else url_for('seo.og_image_profile', username=peer['username'], _external=True)
    return render_template('profile_instagram.html',
                           peer=peer,
                           uploads=uploads,
                           referred=referred,
                           memory_wall=memory_wall,
                           crush_state=crush_state,
                           campus_peers=campus_peers,
                           og_title=og_title,
                           og_description=og_description,
                           og_image=og_img_url,
                           noindex=True,
                           badges=user_badges,
                           is_founding_ambassador=is_founding_ambassador,
                           buyer_reviews=buyer_reviews)


# Backwards compatibility alias
dashboard = home


# ─── Notes in Demand & Exam Forecast ──────────────────────────────────────────

@app_pages_bp.route('/requests')
def requests_redirect():
    """301 permanent redirect from /requests to canonical /notes-in-demand."""
    return redirect(url_for('app_pages.notes_in_demand_page'), code=301)


@app_pages_bp.route('/notes-in-demand')
@sitemap_page()
def notes_in_demand_page():
    """Notes in Demand and Exam Forecast page."""
    user_info = session.get('user', {})
    return render_template('app/notes_in_demand.html', user_info=user_info)


@app_pages_bp.route('/api/notes-in-demand/forecast', methods=['GET'])
def api_get_demand_forecast():
    """Retrieve 30-day exam course demand forecast with pagination and caching."""
    from services.demand_service import compute_course_demand_forecast
    from cache_manager import get_cache

    cache = get_cache()
    college_id = request.args.get('college_id') or "87928d20-edb3-4185-94e3-b0678470e850"
    cache_key = f"demand_forecast:{college_id}"

    # Cache calculation for 10 minutes (600s)
    forecast = cache.get_cached(cache_key, ttl=600, fetcher=lambda: compute_course_demand_forecast(college_id=college_id)) or []

    try:
        page = max(1, int(request.args.get('page', 1)))
    except (ValueError, TypeError):
        page = 1

    try:
        limit = max(0, int(request.args.get('limit', 0)))
    except (ValueError, TypeError):
        limit = 0

    total = len(forecast)
    if limit > 0:
        start = (page - 1) * limit
        end = start + limit
        items = forecast[start:end]
        total_pages = max(1, (total + limit - 1) // limit)
    else:
        items = forecast
        total_pages = 1
        page = 1

    resp = jsonify({
        'success': True,
        'forecast': items,
        'pagination': {
            'page': page,
            'limit': limit,
            'total': total,
            'total_pages': total_pages
        }
    })
    return cache.set_cache_headers(resp, max_age=300)


@app_pages_bp.route('/api/notes-in-demand/requests', methods=['GET'])
def api_get_demand_requests():
    """Retrieve active and fulfilled material requests with caching."""
    from cache_manager import get_cache
    cache = get_cache()
    status = request.args.get('status') or 'ALL'
    cache_key = f"demand_requests:{status}"

    def fetch_requests():
        client = init_supabase()
        if not client:
            return []
        try:
            q = client.table('material_requests').select(
                'id, subject_id, department_id, subject, details, exam_type, status, upvotes_count, created_at, profiles!material_requests_requester_id_fkey(full_name)'
            ).order('created_at', desc=True)
            if status and status != 'ALL':
                q = q.eq('status', status)
            res = q.limit(50).execute()
            return res.data or []
        except Exception as e:
            logging.warning(f"[DemandRequests] query error: {e}")
            return []

    requests_data = cache.get_cached(cache_key, ttl=60, fetcher=fetch_requests) or []
    resp = jsonify({'success': True, 'requests': requests_data})
    return cache.set_cache_headers(resp, max_age=30)


@app_pages_bp.route('/api/notes-in-demand/requests', methods=['POST'])
@auth_required
def api_create_demand_request():
    """Submit a student study material request."""
    from services.demand_service import create_material_request
    user_info = session.get('user', {})
    user_id = user_info.get('uid') or user_info.get('id')
    payload = request.get_json() or {}
    subject_input = payload.get('subject', '').strip()
    details = payload.get('details', '').strip()
    exam_type = payload.get('exam_type', 'THEORY')

    if not subject_input:
        return jsonify({'success': False, 'message': 'Subject name is required'}), 400

    # Resolve subject_id
    client = init_supabase()
    subject_id = None
    if client:
        s_res = client.table('subjects').select('id').ilike('name', f"%{subject_input}%").limit(1).execute()
        if s_res.data:
            subject_id = s_res.data[0]['id']

    res = create_material_request(
        requester_id=user_id,
        subject_id=subject_id,
        title=subject_input,
        details=details,
        exam_type=exam_type
    )
    if res.get('success'):
        from cache_manager import get_cache
        get_cache().invalidate_pattern("demand_requests:*")
    return jsonify(res), (200 if res.get('success') else 400)


@app_pages_bp.route('/api/notes-in-demand/requests/<request_id>/vote', methods=['POST'])
@auth_required
def api_vote_demand_request(request_id):
    """Toggle upvote on a material request."""
    from services.demand_service import toggle_request_vote
    from cache_manager import get_cache
    user_info = session.get('user', {})
    user_id = user_info.get('uid') or user_info.get('id')
    res = toggle_request_vote(request_id, user_id)
    if res.get('success'):
        get_cache().invalidate_pattern("demand_requests:*")
    return jsonify(res), (200 if res.get('success') else 400)


# ─── Academic Timetables, Syllabus & College Schedule ─────────────────────────

FACULTY_ROLES = {'faculty', 'teacher', 'professor', 'mentor', 'admin', 'superadmin'}


def _can_edit_college_timetable(user_info: dict, prof: dict, target_college_id: str):
    """Return (is_admin, is_faculty, can_edit_target_college)."""
    from routes.auth import is_admin_user
    from services.admin_service import get_user_role
    u_role = get_user_role(user_info)
    p_role = get_user_role(prof)
    role = str((prof or {}).get('role') or (user_info or {}).get('role') or 'student').strip().lower()
    is_admin = (
        bool(session.get('is_admin', False))
        or is_admin_user(user_info)
        or bool((prof or {}).get('is_admin'))
        or u_role in ('superadmin', 'admin', 'moderator')
        or p_role in ('superadmin', 'admin', 'moderator')
        or role in ('admin', 'superadmin', 'moderator')
    )
    is_faculty = (not is_admin) and role in FACULTY_ROLES
    user_college = str((prof or {}).get('college_id') or '').strip()
    target = str(target_college_id or '').strip()
    can_edit = is_admin or (is_faculty and bool(user_college) and bool(target) and user_college == target)
    return is_admin, is_faculty, can_edit


@app_pages_bp.route('/timetables', methods=['GET'])
@auth_required
def student_timetables_page():
    """Student-facing timetable, curriculum syllabus, and academic calendar page."""
    from methods.supabase_helper import init_supabase, init_supabase_admin
    from services.academic_calendar_service import get_college_academic_schedule, DEFAULT_GHRCE_ID
    client = init_supabase_admin() or init_supabase()

    user_info = session.get('user', {})
    uid = user_info.get('uid') or user_info.get('id')
    from methods.supabase_helper import get_student_profile
    prof = session.get('profile') or (get_student_profile(uid).get('data') if uid else {}) or {}

    is_admin_prelim, is_faculty_prelim, _ = _can_edit_college_timetable(user_info, prof, prof.get('college_id') or '')
    if not is_admin_prelim and prof.get('college_id'):
        college_id = prof.get('college_id')
        user_branch_id = prof.get('branch_id') or prof.get('department_id')
        user_sem = prof.get('semester')
    else:
        college_id = request.args.get('college_id') or prof.get('college_id') or DEFAULT_GHRCE_ID
        user_branch_id = None
        user_sem = None

    is_admin, is_faculty, can_edit_college_schedule = _can_edit_college_timetable(user_info, prof, college_id)
    if is_faculty:
        # Faculty can view/edit all branches & semesters, but strictly within their own college
        user_branch_id = None
        user_sem = None

    colleges = []
    departments = []
    cache = None
    try:
        from cache_manager import get_cache
        cache = get_cache()
    except Exception:
        pass
    if client:
        col_c_key = "timetables:colleges"
        cached_cols, _ = cache.l1.get(col_c_key) if cache else (None, False)
        if cached_cols is not None:
            colleges = cached_cols
        else:
            try:
                colleges = client.table('colleges').select('id, name, abbreviation, city').order('name').execute().data or []
                if cache and colleges:
                    cache.l1.set(col_c_key, colleges, ttl=1800)
            except Exception:
                colleges = []

        dept_c_key = f"timetables:depts:{college_id}"
        cached_depts, _ = cache.l1.get(dept_c_key) if cache else (None, False)
        if cached_depts is not None:
            departments = cached_depts
        else:
            try:
                # Fetch departments linked to this college
                cd = client.table('college_departments').select('department_id, departments(id, name, abbreviation)').eq('college_id', college_id).execute().data or []
                departments = [c['departments'] for c in cd if c.get('departments')]
                if not departments:
                    departments = client.table('departments').select('id, name, abbreviation').order('name').execute().data or []
                if cache and departments:
                    cache.l1.set(dept_c_key, departments, ttl=1800)
            except Exception:
                departments = []

    schedule_res = get_college_academic_schedule(college_id=college_id)
    schedule = schedule_res.get('schedule') or {}

    return render_template(
        'app/timetables.html',
        colleges=colleges,
        departments=departments,
        selected_college_id=college_id,
        user_branch_id=user_branch_id,
        user_sem=user_sem,
        is_locked_to_student=(not is_admin and not is_faculty and bool(prof.get('college_id'))),
        is_college_locked=(not is_admin and bool(prof.get('college_id'))),
        is_faculty=is_faculty,
        is_admin=is_admin,
        can_edit_college_schedule=can_edit_college_schedule,
        student_profile=prof,
        academic_schedule=schedule,
        current_user=user_info
    )


@app_pages_bp.route('/api/colleges/<college_id>/departments', methods=['GET'])
def api_get_college_departments(college_id):
    """Returns branches/departments linked to a specific college."""
    from methods.supabase_helper import init_supabase, init_supabase_admin
    client = init_supabase_admin() or init_supabase()
    if not client:
        return jsonify({'success': False, 'departments': []})

    try:
        cd = client.table('college_departments').select('department_id, departments(id, name, abbreviation)').eq('college_id', college_id).execute().data or []
        departments = [c['departments'] for c in cd if c.get('departments')]
        if not departments:
            departments = client.table('departments').select('id, name, abbreviation').order('name').execute().data or []
        return jsonify({'success': True, 'departments': departments})
    except Exception as e:
        return jsonify({'success': False, 'message': str(e), 'departments': []})


@app_pages_bp.route('/api/colleges/<college_id>/schedule', methods=['GET', 'POST'])
def api_college_academic_schedule(college_id):
    """Fetch or update college-wise semester schedule (start date, submission, exams)."""
    from services.academic_calendar_service import get_college_academic_schedule, save_college_academic_schedule
    if request.method == 'POST':
        user_info = session.get('user')
        if not user_info:
            return jsonify({'success': False, 'message': 'Authentication required.'}), 401
        uid = user_info.get('uid') or user_info.get('id')
        from methods.supabase_helper import get_student_profile
        prof = session.get('profile') or (get_student_profile(uid).get('data') if uid else {}) or {}
        _, _, can_edit = _can_edit_college_timetable(user_info, prof, college_id)
        if not can_edit:
            return jsonify({
                'success': False,
                'message': 'Forbidden: Only faculty from this college or admins can edit its timetable.'
            }), 403
        data = request.get_json() or {}
        res = save_college_academic_schedule(college_id=college_id, data=data, user=user_info)
        if res.get('success'):
            try:
                from cache_manager import get_cache
                cache = get_cache()
                if cache:
                    cache.l1.delete(f"timetables:schedule:{college_id}")
            except Exception:
                pass
        return jsonify(res), (200 if res.get('success') else 400)

    term = request.args.get('term') or None
    res = get_college_academic_schedule(college_id=college_id, term=term)
    return jsonify(res)


@app_pages_bp.route('/api/colleges/<college_id>/subjects', methods=['GET', 'POST'])
def api_college_subjects(college_id):
    """Fetch or upsert college-specific subjects and syllabus."""
    from services.academic_calendar_service import get_college_subjects, save_college_subject
    if request.method == 'POST':
        user_info = session.get('user')
        if not user_info:
            return jsonify({'success': False, 'message': 'Authentication required.'}), 401
        uid = user_info.get('uid') or user_info.get('id')
        from methods.supabase_helper import get_student_profile
        prof = session.get('profile') or (get_student_profile(uid).get('data') if uid else {}) or {}
        _, _, can_edit = _can_edit_college_timetable(user_info, prof, college_id)
        if not can_edit:
            return jsonify({
                'success': False,
                'message': 'Forbidden: Only faculty from this college or admins can edit its subjects.'
            }), 403
        data = request.get_json() or {}
        res = save_college_subject(college_id=college_id, data=data)
        return jsonify(res), (200 if res.get('success') else 400)

    dept_id = request.args.get('department_id')
    sem = request.args.get('semester')
    search = request.args.get('q')
    res = get_college_subjects(college_id=college_id, department_id=dept_id, semester=sem, search=search)
    return jsonify(res)


@app_pages_bp.route('/api/timetables/subjects', methods=['GET'])
@auth_required
def api_timetable_subject_suggestions():
    from methods.supabase_helper import init_supabase_admin, init_supabase
    from services.timetable_service import _parse_semester_num
    client = init_supabase_admin() or init_supabase()
    college = request.args.get('college_id', '').strip()
    department = request.args.get('department_id', '').strip()
    semester = request.args.get('semester', '').strip()
    if not client or not college or not department:
        return jsonify({'success': False, 'subjects': []})
    try:
        try:
            rows = client.table('college_subjects').select('subject_name, subject_code, semester') \
                .eq('college_id', college).eq('department_id', department).execute().data or []
        except Exception as e:
            logging.debug("[Timetable] College subject lookup unavailable: %s", e)
            rows = []
        canonical = client.table('subjects').select('name, subject_code, semester') \
            .eq('department_id', department).execute().data or []
        target = _parse_semester_num(semester) if semester else None
        suggestions = {}
        for row in rows + canonical:
            semesters = row.get('semester')
            values = semesters if isinstance(semesters, list) else [semesters]
            if target and not any(v is not None and _parse_semester_num(v) == target for v in values):
                continue
            name = row.get('subject_name') or row.get('name')
            code = row.get('subject_code') or ''
            if name:
                suggestions.setdefault((name.lower(), code.lower()), {'name': name, 'code': code})
        return jsonify({'success': True, 'subjects': sorted(suggestions.values(), key=lambda s: s['name'].lower())})
    except Exception as e:
        logging.warning("[Timetable] Subject suggestions unavailable: %s", e)
        return jsonify({'success': False, 'subjects': []})


@app_pages_bp.route('/api/timetables', methods=['GET'])
def api_get_student_timetables():
    """Fetch timetable filtered strictly to student's college, department, and semester."""
    from services.timetable_service import get_timetables
    user_info = session.get('user', {})
    uid = user_info.get('uid') or user_info.get('id')

    from methods.supabase_helper import get_student_profile
    prof = session.get('profile') or (get_student_profile(uid).get('data') if uid else {}) or {}
    is_admin, is_faculty, _ = _can_edit_college_timetable(user_info, prof, prof.get('college_id') or '')

    filters = {
        'academic_term': request.args.get('academic_term') or None,
        'exam_type': request.args.get('exam_type'),
        'viewer_user_id': uid,
        'viewer_profile': prof,
        'is_admin': is_admin
    }

    req_sec = request.args.get('section')
    if req_sec is not None:
        sec_filter = None if req_sec.strip().lower() in ('', 'all') else req_sec.strip().upper()
    else:
        sec_filter = prof.get('section')

    req_sem = request.args.get('semester')
    sem_filter = req_sem.strip() if (req_sem is not None and req_sem.strip()) else prof.get('semester')
    teacher_view = request.args.get('teacher_view') == '1' and (is_admin or is_faculty)
    faculty_name = (request.args.get('faculty_name') or '').strip() if (is_admin or is_faculty) else ''
    if faculty_name:
        filters['faculty_name'] = faculty_name

    if teacher_view:
        filters['college_id'] = request.args.get('college_id') or prof.get('college_id')
        filters['department_id'] = request.args.get('department_id') or None
        filters['semester'] = req_sem.strip() if (req_sem is not None and req_sem.strip()) else None
        filters['section'] = None if (req_sec is None or req_sec.strip().lower() in ('', 'all')) else req_sec.strip().upper()
    elif is_admin:
        filters['college_id'] = request.args.get('college_id') or prof.get('college_id')
        filters['department_id'] = request.args.get('department_id') or prof.get('branch_id')
        filters['semester'] = sem_filter
        filters['section'] = sec_filter
    elif is_faculty:
        # Faculty: strictly pinned to their own college, can filter departments & semesters
        filters['college_id'] = prof.get('college_id')
        filters['department_id'] = request.args.get('department_id') or None
        filters['semester'] = req_sem.strip() if (req_sem is not None and req_sem.strip()) else None
        filters['section'] = sec_filter
    else:
        # Regular student: STRICTLY locked to their own college, department, and semester
        if not prof.get('college_id') or not (prof.get('branch_id') or prof.get('department_id')):
            return jsonify({'success': False, 'message': 'Set your college and department first.', 'exams': [], 'classes': []})
        filters['college_id'] = prof.get('college_id')
        filters['department_id'] = prof.get('branch_id') or prof.get('department_id')
        filters['semester'] = sem_filter
        filters['section'] = sec_filter

    res = get_timetables(filters)
    res['default_section'] = (prof.get('section') or '').strip().upper()
    res['can_edit'] = bool(is_admin or is_faculty)
    resp = jsonify(res)
    resp.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
    return resp


@app_pages_bp.route('/api/timetables/academic-profile', methods=['POST'])
@auth_required
def api_save_timetable_academic_profile():
    """Save student's college, department, joining-year-derived semester, and section for timetable grouping."""
    from datetime import datetime, timezone
    from methods.supabase_helper import init_supabase_admin, init_supabase, get_student_profile
    user_info = session.get('user', {})
    uid = user_info.get('uid') or user_info.get('id')
    if not uid:
        return jsonify({'success': False, 'message': 'Authentication required.'}), 401

    data = request.get_json(silent=True) or {}
    college_id = str(data.get('college_id') or '').strip()
    department_id = str(data.get('department_id') or '').strip()
    section = str(data.get('section') or '').strip().upper()[:16]
    joining_year = data.get('joining_year')
    semester_raw = data.get('semester')

    if semester_raw is not None and str(semester_raw).strip() != '':
        try:
            sem_num = max(1, min(8, int(semester_raw)))
        except (ValueError, TypeError):
            sem_num = 1
    elif joining_year:
        try:
            jy = int(joining_year)
            now = datetime.now(timezone.utc)
            sem_num = (now.year - jy) * 2 + (1 if now.month >= 7 else 0)
            sem_num = max(1, min(8, sem_num))
        except (ValueError, TypeError):
            sem_num = 1
    else:
        sem_num = 1

    if not college_id or not department_id:
        return jsonify({'success': False, 'message': 'College and department are required.'}), 400

    client = init_supabase_admin() or init_supabase()
    if not client:
        return jsonify({'success': False, 'message': 'Database unavailable.'}), 503

    try:
        client.table('profiles').update({
            'college_id': college_id,
            'department_id': department_id,
            'semester': sem_num,
            'section': section or None,
        }).eq('id', str(uid)).execute()

        # Refresh session profile & invalidate caches
        try:
            from methods.redis_client import cache_delete
            cache_delete(f"user:profile:{uid}")
            cache_delete(f"user:{uid}")
        except Exception:
            pass
        fresh = get_student_profile(uid)
        if fresh and fresh.get('success') and fresh.get('data'):
            session['profile'] = fresh['data']
            session.modified = True
        elif isinstance(session.get('profile'), dict):
            session['profile'].update({
                'college_id': college_id,
                'department_id': department_id,
                'branch_id': department_id,
                'semester': sem_num,
                'section': section or None,
            })
            session.modified = True

        return jsonify({
            'success': True,
            'profile': {
                'college_id': college_id,
                'department_id': department_id,
                'semester': sem_num,
                'section': section,
            }
        })
    except Exception as exc:
        logging.error("[TimetableProfile] update failed (%s)", type(exc).__name__)
        return jsonify({'success': False, 'message': 'Could not save academic group.'}), 500


@app_pages_bp.route('/api/timetables/default-section', methods=['POST'])
@auth_required
def api_set_default_timetable_section():
    """Save the user's chosen section as their default timetable section."""
    from methods.supabase_helper import init_supabase_admin, init_supabase, get_student_profile
    user_info = session.get('user', {})
    uid = user_info.get('uid') or user_info.get('id')
    if not uid:
        return jsonify({'success': False, 'message': 'Authentication required.'}), 401

    data = request.get_json(silent=True) or {}
    section = str(data.get('section') or '').strip().upper()[:16]
    if section == 'ALL':
        section = ''

    client = init_supabase_admin() or init_supabase()
    if not client:
        return jsonify({'success': False, 'message': 'Database unavailable.'}), 503

    try:
        client.table('profiles').update({'section': section or None}).eq('id', str(uid)).execute()
        try:
            from methods.redis_client import cache_delete
            cache_delete(f"user:profile:{uid}")
            cache_delete(f"user:{uid}")
        except Exception:
            pass
        fresh = get_student_profile(uid)
        if fresh and fresh.get('success') and fresh.get('data'):
            session['profile'] = fresh['data']
            session.modified = True
        elif isinstance(session.get('profile'), dict):
            session['profile']['section'] = section or None
            session.modified = True
        return jsonify({'success': True, 'section': section})
    except Exception as exc:
        logging.error("[TimetableDefaultSection] update failed (%s)", type(exc).__name__)
        return jsonify({'success': False, 'message': 'Could not update default section.'}), 500


@app_pages_bp.route('/api/timetables/submit', methods=['POST'])
@auth_required
def api_submit_student_timetable():
    """Allows student/user to add an exam or class timetable entry for their college, branch & semester."""
    from services.timetable_service import submit_user_timetable_entry, submit_user_class_entry
    from methods.supabase_helper import get_student_profile
    user_info = session.get('user', {})
    uid = user_info.get('uid') or user_info.get('id')
    prof = session.get('profile') or (get_student_profile(uid).get('data') if uid else {}) or {}
    data = request.get_json() or {}
    if str(data.get('type') or '').strip().lower() == 'class':
        res = submit_user_class_entry(data=data, user=user_info, profile=prof)
    else:
        res = submit_user_timetable_entry(data=data, user=user_info, profile=prof)
    return jsonify(res), (200 if res.get('success') else 400)


@app_pages_bp.route('/api/timetables/report', methods=['POST'])
@auth_required
def api_report_or_update_timetable():
    """Allow users to report wrong exam/class timetable data and update entries when authorized."""
    from services.timetable_service import report_or_update_timetable_entry
    from methods.supabase_helper import get_student_profile
    user_info = session.get('user', {})
    uid = user_info.get('uid') or user_info.get('id')
    prof = session.get('profile') or (get_student_profile(uid).get('data') if uid else {}) or {}
    data = request.get_json(silent=True) or {}
    schedule_id = str(data.get('schedule_id') or '').strip()
    schedule_type = str(data.get('schedule_type') or 'exam').strip().lower()
    if not schedule_id:
        return jsonify({'success': False, 'message': 'schedule_id is required.'}), 400
    is_admin, is_faculty, can_edit_college = _can_edit_college_timetable(user_info, prof, prof.get('college_id') or '')
    res = report_or_update_timetable_entry(
        schedule_type=schedule_type,
        schedule_id=schedule_id,
        data=data,
        user=user_info,
        profile=prof,
        can_edit_direct=bool(is_admin or (is_faculty and can_edit_college)),
    )
    return jsonify(res), (200 if res.get('success') else 400)


@app_pages_bp.route('/api/timetables/verify', methods=['POST'])
@auth_required
def api_verify_student_timetable():
    """Allows a peer student with the same college, branch & semester to confirm or dispute an exam date."""
    from services.timetable_service import verify_user_timetable_entry
    from methods.supabase_helper import get_student_profile
    user_info = session.get('user', {})
    uid = user_info.get('uid') or user_info.get('id')
    prof = session.get('profile') or (get_student_profile(uid).get('data') if uid else {}) or {}
    data = request.get_json() or {}
    schedule_id = data.get('schedule_id')
    vote = data.get('vote', 'confirm')
    if not schedule_id:
        return jsonify({'success': False, 'message': 'schedule_id is required.'}), 400
    res = verify_user_timetable_entry(schedule_id=schedule_id, vote=vote, user=user_info, profile=prof)
    return jsonify(res), (200 if res.get('success') else 400)


