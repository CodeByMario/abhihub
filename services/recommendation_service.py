"""
Timetable-Based Exam Recommendation Engine for AbhiHub.
Provides personalized document recommendations aligned with upcoming university examination schedules.
Timezone: Asia/Kolkata.
"""
import logging
from datetime import datetime, timezone, timedelta
from typing import Dict, List, Optional
import zoneinfo

import re
from urllib.parse import quote
from methods.supabase_helper import init_supabase, init_supabase_admin, get_peer_recommended_files

KOLKATA_TZ = zoneinfo.ZoneInfo("Asia/Kolkata")

def get_current_kolkata_date() -> datetime:
    """Returns current datetime in Asia/Kolkata timezone."""
    return datetime.now(KOLKATA_TZ)

def calculate_file_exam_match_score(doc: dict, exam: dict) -> float:
    """
    Ranks a document for a specific exam:
    1. PYQ / Question Papers first, then Notes.
    2. Most recent files first (by year / created_at).
    3. Quality score (likes, views) as secondary tie-breakers.
    """
    score = 0.0
    exam_type = (exam.get('exam_type') or 'THEORY').upper()
    doc_cat = (doc.get('document_category') or '').lower()
    doc_title = (doc.get('title') or '').lower()

    # 1. Tier Priority:
    # For PRACTICAL exams: lab manuals/viva first; For THEORY exams: PYQ first, then notes
    if exam_type == 'PRACTICAL':
        if doc_cat in ['practical'] or any(w in doc_title or w in doc_cat for w in ['practical', 'lab', 'manual', 'viva', 'experiment', 'code']):
            score += 250.0
        elif doc_cat in ['papers', 'pyq']:
            score += 50.0
        elif doc_cat in ['notes']:
            score += 30.0
        else:
            score += 10.0
    else:
        # THEORY / ESE exams: PYQ/Papers first (200), Notes second (100), others third (30)
        if doc_cat in ['papers', 'pyq', 'question_banks'] or any(w in doc_title for w in ['pyq', 'question paper', 'paper', 'previous year', 'solved paper']):
            score += 200.0
        elif doc_cat in ['notes'] or any(w in doc_title for w in ['note', 'handwritten', 'module', 'unit', 'formula']):
            score += 100.0
        else:
            score += 30.0

    # 2. Recency boost (most recent year first)
    doc_year = None
    year_match = re.search(r'\b(202[0-9])\b', doc_title)
    if year_match:
        try:
            doc_year = int(year_match.group(1))
        except ValueError:
            pass
    if not doc_year and doc.get('created_at'):
        try:
            doc_year = int(str(doc['created_at'])[:4])
        except (ValueError, TypeError):
            pass

    if doc_year:
        if doc_year >= 2026:
            score += 40.0
        elif doc_year == 2025:
            score += 30.0
        elif doc_year == 2024:
            score += 20.0
        elif doc_year == 2023:
            score += 10.0

    # Created_at sub-ranking for newer uploads
    if doc.get('created_at'):
        try:
            c_date = datetime.fromisoformat(str(doc['created_at']).replace('Z', '+00:00'))
            age_days = (datetime.now(timezone.utc) - c_date).days
            score += max(0.0, min(15.0, 15.0 - (age_days * 0.05)))
        except Exception:
            pass

    # 3. Proximity score
    days_left = exam.get('days_until_exam', 30)
    if days_left <= 0:
        score += 50.0
    elif days_left <= 3:
        score += 40.0
    elif days_left <= 7:
        score += 30.0
    elif days_left <= 14:
        score += 20.0
    elif days_left <= 30:
        score += 10.0

    # 4. Paid-first priority + quality score (views and likes)
    if doc.get('is_paid') or float(doc.get('price') or 0) > 0:
        score += 150.0
    likes = int(doc.get('like_count') or 0)
    views = int(doc.get('view_count') or 0)
    score += min(15.0, (likes * 1.5) + (views * 0.02))

    return score

def get_exam_based_recommendations(user_id: Optional[str] = None, limit_per_exam: int = 4) -> Dict:
    """
    Returns upcoming, today's, and recently completed exam schedules and ranked file recommendations for the user.
    Prioritizes:
    1. PYQ / Previous Year Papers (recent years first)
    2. Notes & Topper Guides (recent first)
    3. Post-exam question paper upload prompt for completed exams.
    """
    client = init_supabase_admin() or init_supabase()
    if not client:
        return {'source': 'fallback', 'exams': [], 'recommended_files': []}

    now_kolkata = get_current_kolkata_date()
    today_str = now_kolkata.strftime('%Y-%m-%d')
    past_7_days_str = (now_kolkata - timedelta(days=7)).strftime('%Y-%m-%d')
    future_limit_str = (now_kolkata + timedelta(days=45)).strftime('%Y-%m-%d')

    user_profile = None
    if user_id:
        try:
            p_res = client.table('profiles').select(
                'id, college_id, department_id, semester, section'
            ).eq('id', user_id).limit(1).execute()
            if p_res.data:
                user_profile = p_res.data[0]
        except Exception as e:
            logging.warning(f"[ExamRecommender] Failed to load profile: {e}")

    # Fall back if no semester info
    user_sem = str(user_profile.get('semester') or '').strip().upper() if user_profile else ''
    if not user_sem and user_profile:
        user_sem = 'FIRST'

    if not user_sem:
        peer_doc_ids = get_peer_recommended_files(user_id=user_id, limit=8) if user_id else []
        return {
            'source': 'peer_fallback',
            'exams': [],
            'peer_doc_ids': peer_doc_ids,
            'message': 'Profile incomplete (semester missing); using peer recommendations.'
        }

    department_id = user_profile.get('department_id') if user_profile else None
    college_id = user_profile.get('college_id') if user_profile else None
    user_sec = str(user_profile.get('section', '')).strip().upper() if (user_profile and user_profile.get('section')) else None

    # Resolve matching department IDs (e.g. AI matches Artificial Intelligence, CSE (AI), etc.)
    target_dept_ids = []
    if department_id:
        target_dept_ids.append(department_id)
        try:
            dept_res = client.table('departments').select('id, name, abbreviation').execute().data or []
            user_dept = next((d for d in dept_res if d['id'] == department_id), None)
            if user_dept:
                abbr = (user_dept.get('abbreviation') or '').lower()
                name = (user_dept.get('name') or '').lower()
                for d in dept_res:
                    d_abbr = (d.get('abbreviation') or '').lower()
                    d_name = (d.get('name') or '').lower()
                    if abbr and (abbr in d_abbr or abbr in d_name):
                        target_dept_ids.append(d['id'])
                    elif ('artificial' in name and 'artificial' in d_name) or ('computer' in name and 'computer' in d_name):
                        target_dept_ids.append(d['id'])
            
            # If First Year, include First Year / All Branches common departments
            if user_sem in ['FIRST', 'I', '1']:
                for d in dept_res:
                    if 'first year' in (d.get('name') or '').lower() or 'all branches' in (d.get('name') or '').lower():
                        target_dept_ids.append(d['id'])
        except Exception as e:
            logging.warning(f"[ExamRecommender] Department expansion error: {e}")

    target_dept_ids = list(set(target_dept_ids))

    # Fetch exam schedules in date window (past 7 days to next 45 days)
    try:
        q = client.table('exam_schedules').select(
            'id, subject_id, department_id, programme, semester, section, exam_date, start_time, end_time, exam_type, academic_term, is_reregistration, offered_in_semester, notes_flags, subjects(id, name, subject_code), departments(id, name, abbreviation)'
        ).eq('is_active', True)\
         .gte('exam_date', past_7_days_str)\
         .lte('exam_date', future_limit_str)\
         .order('exam_date', desc=False)

        if college_id:
            q = q.eq('college_id', college_id)
        if target_dept_ids:
            q = q.in_('department_id', target_dept_ids)

        schedules_res = q.execute()
        raw_schedules = schedules_res.data or []
    except Exception as e:
        logging.error(f"[ExamRecommender] Failed querying exam_schedules: {e}")
        raw_schedules = []

    matched_exams = []
    completed_exams_today = []
    today_exams = []
    upcoming_exams = []

    current_time_str = now_kolkata.strftime('%H:%M:%S')

    sem_norm_map = {'1': 'I', 'FIRST': 'I', '2': 'II', 'SECOND': 'II', '3': 'III', 'THIRD': 'III', '4': 'IV', 'FOURTH': 'IV', '5': 'V', 'FIFTH': 'V', '6': 'VI', 'SIXTH': 'VI', '7': 'VII', 'SEVENTH': 'VII', '8': 'VIII', 'EIGHTH': 'VIII'}
    user_sem_norm = sem_norm_map.get(user_sem, user_sem)

    for s in raw_schedules:
        sem_str = str(s.get('semester') or '').strip().upper()
        sem_str_norm = sem_norm_map.get(sem_str, sem_str)
        offered_str = str(s.get('offered_in_semester') or '').strip().upper()
        offered_norm = sem_norm_map.get(offered_str, offered_str)
        sec_str = str(s.get('section') or '').strip().upper() if s.get('section') else None

        # Matches normalized semester for equality only (never substring or blank)
        sem_match = bool(user_sem_norm) and (
            (bool(sem_str_norm) and sem_str_norm == user_sem_norm)
            or (bool(offered_norm) and offered_norm == user_sem_norm)
        )
        if not sem_match:
            continue

        if sec_str and user_sec and sec_str != 'ALL':
            if user_sec not in sec_str and sec_str not in user_sec:
                continue

        exam_date_obj = datetime.strptime(s['exam_date'], '%Y-%m-%d').date()
        days_left = (exam_date_obj - now_kolkata.date()).days
        s['days_until_exam'] = days_left

        sub_name = s.get('subjects', {}).get('name') if s.get('subjects') else 'Subject'
        sub_code = s.get('subjects', {}).get('subject_code') if s.get('subjects') else ''
        sid = s.get('subject_id')

        # Check completion state (today after end_time, or past 7 days)
        end_t = str(s.get('end_time') or '17:30:00')
        is_finished = False
        if days_left < 0:
            is_finished = True
        elif days_left == 0 and current_time_str >= end_t:
            is_finished = True

        if is_finished and days_left >= -7:
            days_ago = abs(days_left)
            s['is_completed_past_7_days'] = True
            s['status'] = 'COMPLETED'
            s['days_ago'] = days_ago
            s['countdown_label'] = 'Completed Today' if days_left == 0 else f"Completed {days_ago} day{'s' if days_ago > 1 else ''} ago"
            s['post_exam_prompt'] = {
                'subject_id': sid,
                'subject_name': sub_name,
                'subject_code': sub_code,
                'semester': s.get('semester'),
                'exam_type': s.get('exam_type', 'THEORY'),
                'academic_term': s.get('academic_term', 'Winter 2026'),
                'days_ago': days_ago,
                'upload_prefill_url': f"/upload?subject_id={sid}&subject_name={quote(sub_name)}&category=papers&title={quote(sub_name + ' — Winter 2026 ESE Question Paper')}&year=2026&semester={quote(s.get('semester') or '')}&exam_type={s.get('exam_type', 'THEORY')}"
            }
            completed_exams_today.append(s)
        elif days_left == 0:
            s['is_today'] = True
            s['status'] = 'TODAY'
            s['countdown_label'] = 'Exam is TODAY!'
            today_exams.append(s)
            upcoming_exams.append(s)
        elif days_left == 1:
            s['is_upcoming'] = True
            s['status'] = 'TOMORROW'
            s['countdown_label'] = 'Tomorrow'
            upcoming_exams.append(s)
        elif days_left > 1:
            s['is_upcoming'] = True
            s['status'] = 'UPCOMING'
            s['countdown_label'] = f"In {days_left} days"
            upcoming_exams.append(s)

        matched_exams.append(s)

    # Deduplicate upcoming exams by subject name/id so each distinct course appears only ONCE
    seen_subject_keys = set()
    deduped_upcoming = []
    for ex in upcoming_exams:
        sub_key = (ex.get('subjects', {}).get('name') or '').strip().lower() or ex.get('subject_id')
        if sub_key not in seen_subject_keys:
            seen_subject_keys.add(sub_key)
            deduped_upcoming.append(ex)
    upcoming_exams = deduped_upcoming

    seen_comp_keys = set()
    deduped_comp = []
    for ex in completed_exams_today:
        sub_key = (ex.get('subjects', {}).get('name') or '').strip().lower() or ex.get('subject_id')
        if sub_key not in seen_comp_keys:
            seen_comp_keys.add(sub_key)
            deduped_comp.append(ex)
    completed_exams_today = deduped_comp

    # Duplicate Prevention: Check if question paper was already uploaded for any completed or today's exam
    all_active_subject_ids = list({e['subject_id'] for e in (completed_exams_today + today_exams) if e.get('subject_id')})
    if all_active_subject_ids and client:
        try:
            q_res = client.table('documents').select(
                'id, title, document_category, file_url, created_at, uploader_id, subject_id, profiles!documents_uploader_id_fkey(full_name)'
            ).in_('subject_id', all_active_subject_ids)\
             .in_('document_category', ['papers', 'question_bank'])\
             .order('created_at', desc=True)\
             .execute()

            existing_by_subject = {}
            for doc in (q_res.data or []):
                sid = doc.get('subject_id')
                if sid and sid not in existing_by_subject:
                    existing_by_subject[sid] = doc

            for cex in (completed_exams_today + upcoming_exams):
                csid = cex.get('subject_id')
                if csid in existing_by_subject:
                    edoc = existing_by_subject[csid]
                    uploader_name = (edoc.get('profiles') or {}).get('full_name') or 'A classmate'
                    is_me = bool(user_id and edoc.get('uploader_id') == user_id)
                    cex['already_uploaded'] = True
                    cex['is_uploaded_by_current_user'] = is_me
                    cex['existing_paper'] = {
                        'id': edoc['id'],
                        'title': edoc.get('title') or 'Question Paper',
                        'uploader_name': uploader_name,
                        'uploader_id': edoc.get('uploader_id'),
                        'file_url': edoc.get('file_url'),
                        'created_at': (edoc.get('created_at') or '')[:10]
                    }
        except Exception as err:
            logging.warning(f"[ExamRecommender] Duplicate paper check error: {err}")

    # Fetch relevant files for these subjects
    subject_ids = list({e['subject_id'] for e in matched_exams if e.get('subject_id')})
    docs_by_subject: Dict[str, List[dict]] = {}

    if subject_ids:
        try:
            docs_q = client.table('documents').select(
                'id, title, description, file_url, document_category, file_type, view_count, like_count, uploader_id, subject_id, exam_type, created_at, price, is_paid, profiles!documents_uploader_id_fkey(full_name)'
            ).in_('subject_id', subject_ids).eq('status', 'approved')

            docs_res = docs_q.execute()
            for doc in (docs_res.data or []):
                if user_id and doc.get('uploader_id') == user_id:
                    continue
                sid = doc.get('subject_id')
                docs_by_subject.setdefault(sid, []).append(doc)
        except Exception as e:
            logging.warning(f"[ExamRecommender] Docs query error: {e}")

    # Build ranked recommendations: PYQs first, then Notes (recent first)
    all_recommended_ids = set()
    flat_recommendations = []

    for exam in (upcoming_exams or matched_exams):
        sid = exam.get('subject_id')
        candidate_docs = list(docs_by_subject.get(sid, []))

        # Fallback keyword search only if subject_id has fewer than 4 direct matches
        if len(candidate_docs) < 4:
            sub_name = (exam.get('subjects', {}).get('name') or '').strip()
            sub_code = (exam.get('subjects', {}).get('subject_code') or '').strip()
            search_terms = []
            if sub_name:
                clean = re.sub(r'(?i)\b(and|of|for|to|in|the)\b', ' ', sub_name)
                parts = [p.strip() for p in clean.split() if len(p.strip()) >= 3]
                if len(parts) >= 2:
                    search_terms.append(f"{parts[0]} {parts[1]}")
                elif len(parts) == 1:
                    search_terms.append(parts[0])
            if sub_code:
                search_terms.append(sub_code)

            for term in search_terms:
                try:
                    sq = client.table('documents').select(
                        'id, title, description, file_url, document_category, file_type, view_count, like_count, uploader_id, subject_id, exam_type, created_at, price, is_paid, profiles!documents_uploader_id_fkey(full_name)'
                    ).ilike('title', f"%{term}%").eq('status', 'approved').limit(15)
                    for d in (sq.execute().data or []):
                        if user_id and d.get('uploader_id') == user_id:
                            continue
                        if not any(cd['id'] == d['id'] for cd in candidate_docs):
                            candidate_docs.append(d)
                except Exception as err:
                    logging.warning(f"[ExamRecommender] Search fallback error: {err}")

        scored_docs = []
        exam_subj = exam.get('subjects') or {}
        sub_name = (exam_subj.get('name') or exam.get('subject_name') or 'Subject').strip()
        sub_code = (exam_subj.get('subject_code') or exam.get('subject_code') or '').strip()

        for doc in candidate_docs:
            d_copy = dict(doc)
            d_copy['match_score'] = calculate_file_exam_match_score(d_copy, exam)
            # Rule: Always show subject and subject code, never file title
            d_copy['subject'] = sub_name
            d_copy['subject_name'] = sub_name
            d_copy['subject_code'] = sub_code
            d_copy['subjects'] = {'name': sub_name, 'subject_code': sub_code}
            d_copy['for_exam'] = {
                'subject_name': sub_name,
                'subject_code': sub_code,
                'exam_type': exam.get('exam_type'),
                'exam_date': exam.get('exam_date'),
                'countdown': exam.get('countdown_label')
            }
            scored_docs.append(d_copy)

        scored_docs.sort(key=lambda x: x['match_score'], reverse=True)
        top_docs = scored_docs[:16]  # Allow pagination on client
        exam['top_files'] = top_docs

        for td in top_docs[:limit_per_exam]:
            did = td['id']
            if did not in all_recommended_ids:
                all_recommended_ids.add(did)
                flat_recommendations.append(td)

    flat_recommendations.sort(key=lambda x: x['match_score'], reverse=True)

    return {
        'source': 'timetable',
        'timezone': 'Asia/Kolkata',
        'as_of_date': today_str,
        'exams': upcoming_exams or matched_exams,
        'today_exams': today_exams,
        'completed_exams_today': completed_exams_today,
        'upcoming_exams': upcoming_exams,
        'recommended_files': flat_recommendations[:12]
    }


def rank_premium_home_documents(documents, profile=None, recommended_ids=None, limit=6):
    """Split Premium-included files into profile-relevant picks and a non-duplicated trending list."""
    profile = profile or {}
    recommended_ids = set(recommended_ids or [])
    college_id = str(profile.get('college_id') or '')
    department_id = str(profile.get('department_id') or profile.get('branch_id') or '')

    def popularity(doc):
        try:
            return int(doc.get('view_count') or 0)
        except (TypeError, ValueError):
            return 0

    relevant = sorted(
        documents,
        key=lambda doc: (
            0 if str(doc.get('id')) in recommended_ids else 1,
            0 if department_id and str(doc.get('department_id') or '') == department_id else 1,
            0 if college_id and str(doc.get('college_id') or '') == college_id else 1,
            -popularity(doc),
            str(doc.get('created_at') or ''),
        ),
    )[:limit]
    relevant_ids = {str(doc.get('id')) for doc in relevant}
    trending = sorted(
        (doc for doc in documents if str(doc.get('id')) not in relevant_ids),
        key=lambda doc: (-popularity(doc), str(doc.get('created_at') or '')),
    )[:limit]
    return relevant, trending


def get_premium_home_recommendations(profile=None, recommended_files=None, limit=6):
    """Load paid files admins included with Premium and personalize the home-page selections."""
    profile = profile or {}
    limit = min(max(int(limit), 1), 8)
    client = init_supabase_admin() or init_supabase()
    empty_result = {'relevant_files': [], 'trending_files': []}
    if not client:
        logging.warning("[PremiumHome] Database client unavailable")
        return empty_result

    projection = (
        'id, title, document_category, file_type, file_url, price, is_paid, '
        'premium_free_access, view_count, like_count, created_at, file_size_bytes, '
        'description, college_id, department_id, subjects(name, subject_code), '
        'profiles!documents_uploader_id_fkey(full_name, email), colleges(name, abbreviation)'
    )

    def base_query():
        return client.table('documents').select(projection) \
            .eq('status', 'approved') \
            .eq('premium_free_access', True) \
            .eq('is_paid', True) \
            .gt('price', 0)

    try:
        candidates = {}

        def add_rows(rows):
            for row in rows or []:
                if row.get('id'):
                    candidates[str(row['id'])] = row

        recommended_ids = []
        for item in recommended_files or []:
            if isinstance(item, dict):
                doc_id = item.get('record_id') or item.get('document_id') or item.get('id')
                if doc_id and str(doc_id) not in recommended_ids:
                    recommended_ids.append(str(doc_id))
        if recommended_ids:
            add_rows(base_query().in_('id', recommended_ids[:30]).limit(30).execute().data)

        department_id = profile.get('department_id') or profile.get('branch_id')
        college_id = profile.get('college_id')
        if department_id:
            add_rows(
                base_query().eq('department_id', department_id)
                .order('view_count', desc=True).limit(limit * 3).execute().data
            )
        if college_id and len(candidates) < limit * 2:
            add_rows(
                base_query().eq('college_id', college_id)
                .order('view_count', desc=True).limit(limit * 3).execute().data
            )

        trending_rows = base_query().order('view_count', desc=True).limit(limit * 3).execute().data or []
        add_rows(trending_rows)
        relevant, trending = rank_premium_home_documents(
            list(candidates.values()),
            profile=profile,
            recommended_ids=recommended_ids,
            limit=limit,
        )

        from methods.supabase_helper import _doc_to_json

        def to_card(doc):
            card = _doc_to_json(doc)
            card.update({
                'is_paid': True,
                'price': float(doc.get('price') or 0),
                'price_inr': float(doc.get('price') or 0),
                'premium_free_access': True,
                'premium_included_for_viewer': True,
            })
            return card

        return {
            'relevant_files': [to_card(doc) for doc in relevant],
            'trending_files': [to_card(doc) for doc in trending],
        }
    except Exception as exc:
        error_text = str(exc)
        if 'premium_free_access' in error_text and (
            '42703' in error_text or 'does not exist' in error_text.lower()
        ):
            logging.warning(
                "[PremiumHome] Premium file access migration 052 is required before recommendations can load"
            )
        else:
            logging.warning(
                "[PremiumHome] Could not load Premium recommendations (%s)",
                type(exc).__name__,
            )
        return empty_result


def dispatch_exam_countdown_reminders():
    """
    Periodic job: Scans upcoming exam schedules and notifies students at 14, 7, and 3 days before exams.
    Timezone: Asia/Kolkata.
    """
    client = init_supabase_admin() or init_supabase()
    if not client:
        return {'success': False, 'message': 'Client unavailable'}

    now_kolkata = get_current_kolkata_date()
    target_intervals = [14, 7, 3]
    notifications_sent = 0

    for days in target_intervals:
        target_date_str = (now_kolkata + timedelta(days=days)).strftime('%Y-%m-%d')
        try:
            s_res = client.table('exam_schedules').select(
                'id, subject_id, department_id, semester, exam_type, exam_date, subjects(name, subject_code)'
            ).eq('exam_date', target_date_str).eq('is_active', True).execute()

            schedules = s_res.data or []
            for s in schedules:
                dept_id = s.get('department_id')
                sem = s.get('semester')
                sub_name = s.get('subjects', {}).get('name') if s.get('subjects') else 'Upcoming Exam'
                sub_code = s.get('subjects', {}).get('subject_code') if s.get('subjects') else ''

                # Find students in this cohort (indexed IN lookup instead of leading-wildcard ilike)
                sem_candidates = [str(sem).strip()] if sem else []
                sem_no = s.get('semester_no')
                if sem_no and str(sem_no) not in sem_candidates:
                    sem_candidates.append(str(sem_no))
                stud_q = client.table('profiles').select('id').eq('department_id', dept_id)
                if sem_candidates:
                    stud_q = stud_q.in_('semester', sem_candidates)
                stud_res = stud_q.execute()

                for st in (stud_res.data or []):
                    uid = st.get('id')
                    if uid:
                        try:
                            from methods.supabase_helper import log_notification
                            log_notification(
                                uid,
                                'exam_reminder',
                                f"{sub_code or sub_name} exam in {days} days!",
                                f"Scheduled for {s['exam_date']} — we picked top notes and PYQs to help you breeze through it.",
                                url="/#section-recommended"
                            )
                            notifications_sent += 1
                            # At most 1 paid-pick notification/week unless opted out
                            try:
                                week_ago = (now_kolkata - timedelta(days=7)).isoformat()
                                recent = client.table('notifications').select('id').eq('user_id', uid).eq('type', 'paid_rec_weekly').gte('created_at', week_ago).limit(1).execute().data
                                opted_out = client.table('notifications').select('id').eq('user_id', uid).eq('type', 'paid_rec_opt_out').limit(1).execute().data
                                if not recent and not opted_out:
                                    from services.paid_recommender import get_paid_recommendations
                                    top = get_paid_recommendations(uid, limit=1)
                                    if top:
                                        p = top[0]
                                        log_notification(
                                            uid,
                                            'paid_rec_weekly',
                                            f"Exam pick: {p['title']}",
                                            f"{p['reason']} · ₹{p['price']}",
                                            url=f"/resources/{p['document_id']}"
                                        )
                            except Exception:
                                pass
                        except Exception:
                            pass
        except Exception as e:
            logging.warning(f"[ExamReminders] Error checking {days}-day interval: {e}")

    return {'success': True, 'notifications_sent': notifications_sent}


def get_completed_exam_subjects_for_user(user_id: Optional[str] = None, prof_data: Optional[Dict] = None) -> List[Dict]:
    """
    Returns subjects for exams that the user has ALREADY COMPLETED based on their profile.
    Strictly excludes ongoing, upcoming, and unattempted exams.
    Timezone: Asia/Kolkata.
    """
    if not prof_data and user_id:
        try:
            from methods.supabase_helper import get_student_profile
            res = get_student_profile(user_id)
            if res and res.get('success'):
                prof_data = res.get('data')
        except Exception as e:
            logging.warning(f"[ExamRecommender] Failed loading profile for {user_id}: {e}")

    if not prof_data:
        return []

    client = init_supabase()
    if not client:
        return []

    now_kolkata = get_current_kolkata_date()
    today_str = now_kolkata.strftime('%Y-%m-%d')
    time_str = now_kolkata.strftime('%H:%M:%S')

    college_id = prof_data.get('college_id')
    branch_id = prof_data.get('branch_id')
    branch_name = (prof_data.get('branch_name') or '').lower()
    user_sem = str(prof_data.get('semester') or '').strip().upper()
    is_all_branches = any(w in branch_name for w in ['all branches', 'all', 'common', 'first year']) or not branch_id

    try:
        q = client.table('exam_schedules').select(
            'id, college_id, department_id, semester, exam_date, start_time, end_time, exam_type, academic_term, programme, subject_id, subjects(id, name, subject_code), colleges(id, name, abbreviation), departments(id, name, abbreviation)'
        ).eq('is_active', True).lte('exam_date', today_str).order('exam_date', desc=True)

        if college_id:
            q = q.eq('college_id', college_id)

        res = q.execute()
        raw = res.data or []
    except Exception as e:
        logging.error(f"[ExamRecommender] Error fetching completed exam schedules: {e}")
        return []

    # Map semester variations (e.g. '3' <-> 'III')
    num_to_roman = {'1': 'I', '2': 'II', '3': 'III', '4': 'IV', '5': 'V', '6': 'VI', '7': 'VII', '8': 'VIII'}
    roman_to_num = {v: k for k, v in num_to_roman.items()}
    sem_variants = set()
    if user_sem:
        sem_digits = ''.join(c for c in user_sem if c.isdigit())
        if sem_digits:
            sem_variants.add(sem_digits)
            if sem_digits in num_to_roman:
                sem_variants.add(num_to_roman[sem_digits])
        if user_sem in roman_to_num:
            sem_variants.add(user_sem)
            sem_variants.add(roman_to_num[user_sem])
        sem_variants.add(user_sem)

    completed_primary = []
    completed_secondary = []
    seen_subjects = set()

    for item in raw:
        e_date = item.get('exam_date')
        if not e_date or e_date > today_str:
            continue

        e_end = str(item.get('end_time') or '17:30:00')
        # If exam is today, must strictly be past end_time to be considered completed (exclude ongoing & upcoming)
        if e_date == today_str and time_str < e_end:
            continue

        item_dept = item.get('department_id')
        dept = item.get('departments') or {}
        dept_name = (dept.get('name') or '').lower()
        dept_match = is_all_branches or not branch_id or item_dept == branch_id or any(w in dept_name for w in ['all branches', 'all', 'common', 'first year'])

        item_sem = str(item.get('semester') or '').strip().upper()
        sem_match = True
        if sem_variants:
            item_sem_digits = ''.join(c for c in item_sem if c.isdigit())
            sem_match = (item_sem in sem_variants or (item_sem_digits and item_sem_digits in sem_variants))

        sub = item.get('subjects') or {}
        sub_id = item.get('subject_id') or sub.get('id')
        if not sub_id or sub_id in seen_subjects:
            continue
        seen_subjects.add(sub_id)

        col = item.get('colleges') or {}
        record = {
            'schedule_id': item.get('id'),
            'subject_id': sub_id,
            'subject_name': sub.get('name') or 'Subject',
            'subject_code': sub.get('subject_code') or '',
            'exam_date': e_date,
            'exam_type': (item.get('exam_type') or 'THEORY').upper(),
            'academic_term': item.get('academic_term') or 'Winter 2026',
            'semester': item_sem,
            'college_id': item.get('college_id'),
            'college_name': col.get('name') or prof_data.get('college_name') or '',
            'college_abbreviation': col.get('abbreviation') or prof_data.get('college_abbreviation') or '',
            'department_id': item_dept or branch_id,
            'department_name': dept.get('name') or prof_data.get('branch_name') or '',
            'department_abbreviation': dept.get('abbreviation') or '',
            'programme': item.get('programme') or prof_data.get('degree') or 'B.Tech',
        }

        if dept_match and sem_match:
            completed_primary.append(record)
        elif dept_match:
            completed_secondary.append(record)
        else:
            completed_secondary.append(record)

    return completed_primary if completed_primary else completed_secondary

