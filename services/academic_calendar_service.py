"""
College-Wise Academic Schedule & Curriculum Syllabus Service.
Manages semester timelines (start, submission deadline, mid/end-sem exams, results)
and college-specific subjects, subject codes, and syllabi.
"""
import logging
from datetime import datetime, timezone
from typing import Dict, List, Optional, Any

from methods.supabase_helper import init_supabase, init_supabase_admin

DEFAULT_GHRCE_ID = "87928d20-edb3-4185-94e3-b0678470e850"

# In-memory fallback defaults for GHRCE when table migration is pending
DEFAULT_GHRCE_SCHEDULE = {
    'college_id': DEFAULT_GHRCE_ID,
    'college_name': 'G H Raisoni College of Engineering (GHRCE Nagpur)',
    'academic_year': '2025-2026',
    'term': 'Winter 2026',
    'semester': 'All',
    'semester_start_date': '2025-07-15',
    'semester_end_date': '2025-12-15',
    'submission_start_date': '2025-10-25',
    'submission_deadline': '2025-11-10',
    'mid_sem_start_date': '2025-09-15',
    'mid_sem_end_date': '2025-09-22',
    'exam_start_date': '2025-11-18',
    'exam_end_date': '2025-12-12',
    'result_date': '2026-01-10',
    'notes': 'Autonomous Examination Cell - Winter 2026 Schedule'
}


def get_college_academic_schedule(college_id: str = DEFAULT_GHRCE_ID, term: Optional[str] = None) -> Dict[str, Any]:
    """
    Retrieves the semester schedule (start date, submission deadline, exam dates, results).
    """
    client = init_supabase_admin() or init_supabase()
    target_college_id = college_id or DEFAULT_GHRCE_ID

    if client:
        try:
            query = client.table('college_academic_schedules').select('*').eq('college_id', target_college_id)
            if term:
                query = query.eq('term', term)
            res = query.order('updated_at', desc=True).limit(1).execute()

            if res.data and len(res.data) > 0:
                schedule = res.data[0]
                schedule['milestones'] = [
                    {'title': title, 'date': schedule[key]}
                    for key, title in (
                        ('semester_start_date', 'Semester begins'),
                        ('mid_sem_start_date', 'Mid-sem exams'),
                        ('submission_deadline', 'Term submission'),
                        ('exam_start_date', 'Final exam window'),
                        ('result_date', 'Results'),
                    ) if schedule.get(key)
                ]
                return {'success': True, 'schedule': schedule}
        except Exception as e:
            logging.error("[AcademicSchedule] Schedule query failed: %s", e)
            return {'success': False, 'schedule': {}, 'message': 'Could not load the academic calendar.'}
    else:
        return {'success': False, 'schedule': {}, 'message': 'Database unavailable'}

    return {'success': True, 'schedule': {}, 'not_found': True}


def save_college_academic_schedule(college_id: str, data: dict, user: Optional[dict] = None) -> Dict[str, Any]:
    """
    Creates or updates the college-wise academic schedule.
    """
    client = init_supabase_admin() or init_supabase()
    if not client:
        return {'success': False, 'message': 'Database client unavailable'}

    record = {
        'college_id': college_id or DEFAULT_GHRCE_ID,
        'academic_year': data.get('academic_year') or '2025-2026',
        'term': data.get('term') or 'Winter 2026',
        'semester': data.get('semester') or 'All',
        'semester_start_date': data.get('semester_start_date') or None,
        'semester_end_date': data.get('semester_end_date') or None,
        'submission_start_date': data.get('submission_start_date') or None,
        'submission_deadline': data.get('submission_deadline') or None,
        'mid_sem_start_date': data.get('mid_sem_start_date') or None,
        'mid_sem_end_date': data.get('mid_sem_end_date') or None,
        'exam_start_date': data.get('exam_start_date') or None,
        'exam_end_date': data.get('exam_end_date') or None,
        'result_date': data.get('result_date') or None,
        'notes': data.get('notes') or None,
        'updated_at': datetime.now(timezone.utc).isoformat()
    }

    try:
        res = client.table('college_academic_schedules').upsert(
            record, on_conflict='college_id,academic_year,term,semester'
        ).execute()
        return {'success': True, 'data': res.data}
    except Exception as e:
        logging.error(f"[AcademicSchedule] Save error: {e}")
        return {'success': False, 'message': str(e)}


def get_college_subjects(college_id: str = DEFAULT_GHRCE_ID, department_id: Optional[str] = None, semester: Optional[str] = None, search: Optional[str] = None) -> Dict[str, Any]:
    """
    Fetches curriculum subjects, codes, credits, and syllabus details for a college branch & sem.
    """
    client = init_supabase_admin() or init_supabase()
    target_college_id = college_id or DEFAULT_GHRCE_ID

    if not client:
        return {'success': False, 'subjects': [], 'total': 0}

    # 1. Try querying college_subjects table
    try:
        q = client.table('college_subjects')\
            .select('id, college_id, department_id, semester, subject_name, subject_code, syllabus_text, syllabus_pdf_url, credits, regulation')\
            .eq('college_id', target_college_id)

        if department_id:
            q = q.eq('department_id', department_id)
        if semester:
            q = q.eq('semester', semester)
        if search:
            q = q.or_(f"subject_name.ilike.%{search}%,subject_code.ilike.%{search}%")

        res = q.order('subject_code').execute()
        return {'success': True, 'subjects': res.data or [], 'total': len(res.data or [])}
    except Exception as e:
        logging.error("[AcademicSchedule] College subjects query failed: %s", e)
        return {'success': False, 'subjects': [], 'total': 0, 'message': 'Could not load college subjects.'}


def save_college_subject(college_id: str, data: dict) -> Dict[str, Any]:
    """
    Upserts a college curriculum subject with syllabus content and course code.
    """
    client = init_supabase_admin() or init_supabase()
    if not client:
        return {'success': False, 'message': 'Database client unavailable'}

    record = {
        'college_id': college_id or DEFAULT_GHRCE_ID,
        'department_id': data.get('department_id') or None,
        'semester': str(data.get('semester', '1')).strip(),
        'subject_name': data.get('subject_name', '').strip(),
        'subject_code': data.get('subject_code', '').strip().upper(),
        'syllabus_text': data.get('syllabus_text') or None,
        'syllabus_pdf_url': data.get('syllabus_pdf_url') or None,
        'credits': float(data.get('credits', 3) or 3),
        'academic_year': data.get('academic_year') or '2025-2026',
        'regulation': data.get('regulation') or 'Autonomous',
        'updated_at': datetime.now(timezone.utc).isoformat()
    }

    try:
        res = client.table('college_subjects').upsert(
            record, on_conflict='college_id,department_id,semester,subject_code'
        ).execute()
        return {'success': True, 'data': res.data}
    except Exception as e:
        logging.error("[AcademicSchedule] Save subject failed: %s", e)
        return {'success': False, 'message': 'Could not save the college subject details.'}


def get_missing_papers(subject_id: str, academic_year: Optional[str] = None) -> Dict[str, Any]:
    """Fetch missing/requested paper slots (MSE1, MSE2, ESE, REEXAM) for a subject."""
    client = init_supabase_admin() or init_supabase()
    if not client:
        return {'success': False, 'missing': [], 'total': 0}
    try:
        params = {'p_subject_id': subject_id, 'p_academic_year': academic_year}
        res = client.rpc('get_missing_papers', params).execute()
        rows = res.data or []
        return {'success': True, 'missing': rows, 'total': len(rows)}
    except Exception:
        try:
            q = client.table('paper_slots').select('id, subject_id, academic_year, exam_type, is_required, status, request_count') \
                .eq('subject_id', subject_id).in_('status', ['missing', 'requested'])
            if academic_year:
                q = q.eq('academic_year', academic_year)
            rows = q.execute().data or []
            return {'success': True, 'missing': rows, 'total': len(rows)}
        except Exception as e:
            logging.error("[AcademicSchedule] get_missing_papers failed: %s", e)
            return {'success': False, 'missing': [], 'total': 0}


def get_subject_resources(subject_id: str) -> Dict[str, Any]:
    """Fetch approved papers (MSE1/MSE2/ESE/REEXAM), notes, and syllabus for a subject."""
    client = init_supabase_admin() or init_supabase()
    if not client:
        return {'success': False, 'resources': [], 'total': 0}
    try:
        res = client.rpc('get_subject_resources', {'p_subject_id': subject_id}).execute()
        rows = res.data or []
        return {'success': True, 'resources': rows, 'total': len(rows)}
    except Exception:
        try:
            rows = client.table('documents').select(
                'id, title, document_category, exam_type, file_url, file_type, view_count, created_at'
            ).eq('subject_id', subject_id).eq('status', 'approved').order('created_at', desc=True).execute().data or []
            return {'success': True, 'resources': rows, 'total': len(rows)}
        except Exception as e:
            logging.error("[AcademicSchedule] get_subject_resources failed: %s", e)
            return {'success': False, 'resources': [], 'total': 0}
