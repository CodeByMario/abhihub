"""
Academic Timetable Management Service for AbhiHub.
Provides CRUD, bulk CSV/JSON import, alias merging, audit logging,
and date-shift change notifications.
"""
import io
import csv
import json
import re
import logging
from datetime import datetime, timezone, timedelta
from typing import Dict, List, Optional, Tuple

from methods.supabase_helper import init_supabase, init_supabase_admin, log_notification
from routes.auth import log_admin_action
from scripts.seed_timetable import parse_dates, parse_time_range, parse_sem_and_section, resolve_department, resolve_or_create_subject

DEFAULT_COLLEGE_ID = "87928d20-edb3-4185-94e3-b0678470e850" # GHRCE

def _tt_cache():
    try:
        from cache_manager import get_cache
        return get_cache()
    except Exception:
        return None


def _tt_cache_ver() -> int:
    c = _tt_cache()
    if not c:
        return 0
    v, _ = c.l1.get('tt:ver')
    return int(v or 1)


def _invalidate_tt_cache():
    c = _tt_cache()
    if c:
        c.l1.set('tt:ver', _tt_cache_ver() + 1, ttl=86400)


def _apply_semester_filter(query, sem):
    """Apply semester filter matching Roman numerals, digit strings, and semester_no."""
    if not sem:
        return query
    sem_str = str(sem).strip()
    roman_to_digit = {'I': 1, 'II': 2, 'III': 3, 'IV': 4, 'V': 5, 'VI': 6, 'VII': 7, 'VIII': 8}
    digit_to_roman = {1: 'I', 2: 'II', 3: 'III', 4: 'IV', 5: 'V', 6: 'VI', 7: 'VII', 8: 'VIII'}
    m = re.search(r'\d+', sem_str)
    s_num = int(m.group()) if m else roman_to_digit.get(sem_str.upper())
    s_rom = digit_to_roman.get(s_num) if s_num else sem_str.upper()
    if s_num and s_rom:
        return query.or_(f"semester.eq.{s_rom},semester.eq.{s_num},semester_no.eq.{s_num}")
    return query.eq('semester', sem_str)


def _section_matches(row_section: Optional[str], target_section: Optional[str]) -> bool:
    """Match exact section, combined sections (e.g. 'A/B'), or unsectioned rows."""
    if not target_section:
        return True
    rs = str(row_section or '').strip().upper()
    if not rs:
        return True
    ts = str(target_section).strip().upper()
    if rs == ts:
        return True
    parts = [p.strip() for p in re.split(r'[/,&+\s]+', rs) if p.strip()]
    return ts in parts


def get_timetables(filters: dict) -> Dict:
    """Query exam schedules and class schedules with filtering."""
    client = init_supabase_admin() or init_supabase()
    if not client:
        return {'exams': [], 'classes': [], 'available_sections': [], 'total': 0}

    college_id = filters.get('college_id') or DEFAULT_COLLEGE_ID
    dept_id = filters.get('department_id')
    sem = filters.get('semester')
    term = filters.get('academic_term')
    exam_type = filters.get('exam_type')
    programme = filters.get('programme')
    target_section = str(filters.get('section') or '').strip().upper()
    target_faculty = str(filters.get('faculty_name') or '').strip()

    try:
        c = _tt_cache()
        ver = _tt_cache_ver()
        c_key = f"tt:raw:{ver}:{college_id}:{dept_id}:{sem}:{term}:{exam_type}:{programme}"
        cached_raw, _ = c.l1.get(c_key) if c else (None, False)
        if isinstance(cached_raw, dict):
            exams = [dict(x) for x in cached_raw.get('exams', [])]
            all_classes = [dict(x) for x in cached_raw.get('all_classes', [])]
        else:
            # 1. Exams (exam_schedules)
            eq = client.table('exam_schedules').select(
                'id, college_id, subject_id, department_id, programme, semester, section, exam_date, start_time, end_time, exam_type, academic_term, is_reregistration, offered_in_semester, notes_flags, created_by, is_active, subjects(id, name, subject_code), departments(id, name, abbreviation)'
            ).eq('is_active', True)

            if college_id:
                eq = eq.eq('college_id', college_id)
            if dept_id:
                eq = eq.eq('department_id', dept_id)
            eq = _apply_semester_filter(eq, sem)
            if term:
                eq = eq.eq('academic_term', term)
            if exam_type:
                eq = eq.eq('exam_type', exam_type)
            if programme:
                eq = eq.eq('programme', programme)

            exams = eq.order('exam_date', desc=False).limit(400).execute().data or []
            if not exams and sem:
                s_num = _parse_semester_num(sem)
                alt_sem = s_num - 1 if s_num % 2 == 0 and s_num > 1 else (s_num + 1 if s_num % 2 == 1 and s_num < 8 else None)
                if alt_sem:
                    eq_alt = client.table('exam_schedules').select(
                        'id, college_id, subject_id, department_id, programme, semester, section, exam_date, start_time, end_time, exam_type, academic_term, is_reregistration, offered_in_semester, notes_flags, created_by, is_active, subjects(id, name, subject_code), departments(id, name, abbreviation)'
                    ).eq('is_active', True)
                    if college_id:
                        eq_alt = eq_alt.eq('college_id', college_id)
                    if dept_id:
                        eq_alt = eq_alt.eq('department_id', dept_id)
                    eq_alt = _apply_semester_filter(eq_alt, alt_sem)
                    if term:
                        eq_alt = eq_alt.eq('academic_term', term)
                    if exam_type:
                        eq_alt = eq_alt.eq('exam_type', exam_type)
                    if programme:
                        eq_alt = eq_alt.eq('programme', programme)
                    exams = eq_alt.order('exam_date', desc=False).limit(400).execute().data or []

            # 2. Classes (class_schedules)
            cq = client.table('class_schedules').select(
                'id, college_id, subject_id, department_id, semester, section, day_of_week, start_time, end_time, room_number, academic_term, session_type, batch, faculty_name, created_by, is_active, subjects(id, name, subject_code), departments(id, name, abbreviation)'
            ).eq('is_active', True)

            if college_id:
                cq = cq.eq('college_id', college_id)
            if dept_id:
                cq = cq.eq('department_id', dept_id)
            cq = _apply_semester_filter(cq, sem)
            if term:
                cq = cq.eq('academic_term', term)

            all_classes = cq.limit(400).execute().data or []
            if not all_classes and sem:
                s_num = _parse_semester_num(sem)
                alt_sem = s_num + 1 if s_num % 2 == 1 and s_num < 8 else (s_num - 1 if s_num % 2 == 0 and s_num > 1 else None)
                if alt_sem:
                    cq_alt = client.table('class_schedules').select(
                        'id, college_id, subject_id, department_id, semester, section, day_of_week, start_time, end_time, room_number, academic_term, session_type, batch, faculty_name, created_by, is_active, subjects(id, name, subject_code), departments(id, name, abbreviation)'
                    ).eq('is_active', True)
                    if college_id:
                        cq_alt = cq_alt.eq('college_id', college_id)
                    if dept_id:
                        cq_alt = cq_alt.eq('department_id', dept_id)
                    cq_alt = _apply_semester_filter(cq_alt, alt_sem)
                    if term:
                        cq_alt = cq_alt.eq('academic_term', term)
                    all_classes = cq_alt.limit(400).execute().data or []

            if c:
                c.l1.set(c_key, {'exams': exams, 'all_classes': all_classes}, ttl=300)

        viewer_uid = filters.get('viewer_user_id')
        viewer_prof = filters.get('viewer_profile') or {}
        is_admin = bool(filters.get('is_admin'))
        verified_keys = set()
        for e in exams:
            meta = _parse_peer_meta(e.get('notes_flags'), e.get('created_by'))
            if meta['status'] == 'verified':
                verified_keys.add((
                    e.get('subject_id'),
                    (e.get('exam_type') or '').upper(),
                    e.get('academic_term') or '',
                    _parse_semester_num(e.get('semester')),
                ))

        enriched_exams = []
        for e in exams:
            if not _section_matches(e.get('section'), target_section):
                continue
            meta = _parse_peer_meta(e.get('notes_flags'), e.get('created_by'))
            key = (
                e.get('subject_id'),
                (e.get('exam_type') or '').upper(),
                e.get('academic_term') or '',
                _parse_semester_num(e.get('semester')),
            )
            if meta['status'] == 'disputed' and key in verified_keys:
                continue
            confirms = meta.get('confirmations') or []
            disputes = meta.get('disputes') or []
            user_vote = 'confirm' if viewer_uid in confirms else ('dispute' if viewer_uid in disputes else None)
            same_props = _matches_student_properties(e, viewer_prof) if viewer_prof else False
            can_verify = bool(
                viewer_uid
                and not meta.get('is_official')
                and e.get('created_by') != viewer_uid
                and (is_admin or same_props)
            )
            e['verification_status'] = meta['status']
            e['is_official'] = bool(meta.get('is_official'))
            e['confirm_count'] = len(confirms)
            e['dispute_count'] = len(disputes)
            e['verification_threshold'] = meta.get('threshold', 2)
            e['user_vote'] = user_vote
            e['can_verify'] = can_verify
            enriched_exams.append(e)
        exams = enriched_exams

        section_tokens = set()
        programme_tokens = set()
        teacher_tokens = set()
        for row in all_classes + exams:
            prog_val = str(row.get('programme') or row.get('program') or '').strip()
            if prog_val:
                programme_tokens.add(prog_val)
            fac_val = str(row.get('faculty_name') or '').strip()
            if fac_val:
                teacher_tokens.add(fac_val)
            sec_val = str(row.get('section') or '').strip().upper()
            if not sec_val:
                continue
            for part in re.split(r'[/,&+\s]+', sec_val):
                if part.strip():
                    section_tokens.add(part.strip())
        available_sections = sorted(section_tokens)
        available_programmes = sorted(programme_tokens)
        available_teachers = sorted(teacher_tokens, key=lambda x: x.lower())

        classes = [
            c for c in all_classes
            if _section_matches(c.get('section'), target_section)
            and (not target_faculty or target_faculty.lower() in str(c.get('faculty_name') or '').lower())
        ]

        return {
            'success': True,
            'exams': exams,
            'classes': classes,
            'available_sections': available_sections,
            'available_programmes': available_programmes,
            'available_teachers': available_teachers,
            'active_section': target_section,
            'total_exams': len(exams),
            'total_classes': len(classes)
        }
    except Exception as e:
        logging.error(f"[TimetableService] get_timetables error: {e}")
        return {'success': False, 'message': str(e), 'exams': [], 'classes': [], 'available_sections': [], 'available_programmes': [], 'available_teachers': []}

def _parse_semester_num(sem_val) -> int:
    """Parse Roman numeral, word, or digit semester into integer 1..8 (default 1)."""
    s = str(sem_val or '').strip().upper()
    roman_map = {
        'I': 1, 'FIRST': 1, 'II': 2, 'SECOND': 2, 'III': 3, 'THIRD': 3,
        'IV': 4, 'FOURTH': 4, 'V': 5, 'FIFTH': 5, 'VI': 6, 'SIXTH': 6,
        'VII': 7, 'SEVENTH': 7, 'VIII': 8, 'EIGHTH': 8
    }
    if s in roman_map:
        return roman_map[s]
    import re
    m = re.search(r'\d+', s)
    return int(m.group(0)) if m else 1

def _validate_exam_times(start_time: Optional[str], end_time: Optional[str]) -> Optional[str]:
    """Validate that end_time is strictly after start_time when both are provided."""
    if not start_time or not end_time:
        return None
    s = str(start_time).strip()[:5]
    e = str(end_time).strip()[:5]
    if len(s) == 5 and len(e) == 5 and e <= s:
        return "End time must be after start time (use 24h/PM, e.g. 12:30 instead of 00:30)."
    return None

def save_exam_schedule(data: dict, admin_user: dict, schedule_id: Optional[str] = None) -> Dict:
    """Create or update exam schedule with audit log & student notifications on date change."""
    client = init_supabase_admin() or init_supabase()
    if not client:
        return {'success': False, 'message': 'Database unavailable'}

    time_err = _validate_exam_times(data.get('start_time'), data.get('end_time'))
    if time_err:
        return {'success': False, 'message': time_err}

    college_id = data.get('college_id') or DEFAULT_COLLEGE_ID
    try:
        subject_id = data.get('subject_id')
        if not subject_id:
            code = (data.get('course_code') or data.get('subject_code') or '').strip().upper()
            name = (data.get('course_name') or data.get('subject_name') or code).strip()
            if code or name:
                if code:
                    s_res = client.table('subjects').select('id').ilike('subject_code', code).limit(1).execute()
                else:
                    s_res = client.table('subjects').select('id').ilike('name', name).limit(1).execute()
                if s_res.data:
                    subject_id = s_res.data[0]['id']
                else:
                    sem_num = _parse_semester_num(data.get('semester'))
                    ins = client.table('subjects').insert({
                        'name': name or code,
                        'subject_code': code or name[:8].upper(),
                        'department_id': data.get('department_id'),
                        'semester': [sem_num]
                    }).execute()
                    subject_id = ins.data[0]['id'] if ins.data else None

        record = {
            'college_id': college_id,
            'subject_id': subject_id,
            'department_id': data['department_id'],
            'programme': data.get('programme', 'B.Tech'),
            'semester': data['semester'],
            'section': data.get('section') or None,
            'exam_date': data['exam_date'],
            'start_time': data.get('start_time') or None,
            'end_time': data.get('end_time') or None,
            'exam_type': data.get('exam_type', 'THEORY'),
            'academic_term': data.get('academic_term', 'Winter 2026'),
            'is_reregistration': bool(data.get('is_reregistration', False)),
            'offered_in_semester': data.get('offered_in_semester') or None,
            'notes_flags': data.get('notes_flags') or None,
            'is_active': True
        }

        old_date = None
        if schedule_id:
            existing = client.table('exam_schedules').select('exam_date, department_id, semester, subject_id').eq('id', schedule_id).limit(1).execute()
            if existing.data:
                old_date = existing.data[0].get('exam_date')

            try:
                res = client.table('exam_schedules').update(record).eq('id', schedule_id).execute()
            except Exception as up_err:
                if 'college_id' in str(up_err):
                    record.pop('college_id', None)
                    res = client.table('exam_schedules').update(record).eq('id', schedule_id).execute()
                else:
                    raise up_err
            action_type = "update_exam_schedule"
        else:
            record['created_by'] = admin_user.get('id') or admin_user.get('uid')
            try:
                res = client.table('exam_schedules').insert(record).execute()
            except Exception as ins_err:
                if 'college_id' in str(ins_err):
                    record.pop('college_id', None)
                    res = client.table('exam_schedules').insert(record).execute()
                else:
                    raise ins_err
            schedule_id = res.data[0]['id'] if res.data else None
            action_type = "create_exam_schedule"

        # Log admin audit
        try:
            log_admin_action(
                admin_id=admin_user.get('id') or admin_user.get('uid'),
                admin_email=admin_user.get('email', 'admin'),
                action=action_type,
                target_type="exam_schedule",
                target_id=schedule_id,
                details=f"Exam on {record['exam_date']} ({record['exam_type']})"
            )
        except Exception:
            pass

        # If date moved, notify affected students
        if old_date and old_date != record['exam_date']:
            notify_students_of_schedule_change(
                department_id=record['department_id'],
                semester=record['semester'],
                subject_id=record['subject_id'],
                old_date=old_date,
                new_date=record['exam_date']
            )

        return {'success': True, 'id': schedule_id, 'data': res.data}
    except Exception as e:
        logging.error(f"[TimetableService] save_exam_schedule error: {e}")
        return {'success': False, 'message': str(e)}

def delete_exam_schedule(schedule_id: str, admin_user: dict) -> Dict:
    """Soft delete / deactivate exam schedule."""
    client = init_supabase_admin() or init_supabase()
    if not client:
        return {'success': False, 'message': 'Database unavailable'}
    try:
        res = client.table('exam_schedules').update({'is_active': False}).eq('id', schedule_id).execute()
        log_admin_action(
            admin_id=admin_user.get('id') or admin_user.get('uid'),
            admin_email=admin_user.get('email', 'admin'),
            action="archive_exam_schedule",
            target_type="exam_schedule",
            target_id=schedule_id
        )
        return {'success': True}
    except Exception as e:
        return {'success': False, 'message': str(e)}

def notify_students_of_schedule_change(department_id: str, semester: str, subject_id: str, old_date: str, new_date: str):
    """Notifies students enrolled in affected department/semester that an exam date moved."""
    client = init_supabase_admin() or init_supabase()
    if not client:
        return

    try:
        sub_name = "Exam"
        sub_res = client.table('subjects').select('name, subject_code').eq('id', subject_id).limit(1).execute()
        if sub_res.data:
            sub_name = sub_res.data[0].get('name') or sub_res.data[0].get('subject_code')

        # Find affected students
        students = client.table('profiles').select('id')\
            .eq('department_id', department_id)\
            .ilike('semester', f"%{semester}%").execute()

        for s in (students.data or []):
            uid = s.get('id')
            if uid:
                log_notification(
                    uid,
                    'timetable',
                    f"Heads up: {sub_name} date updated",
                    f"Moved from {old_date} to {new_date} — check out your updated study picks!",
                    url="/#section-recommended"
                )
    except Exception as e:
        logging.warning(f"[TimetableService] Notification dispatch error: {e}")

def parse_and_preview_import(file_stream, college_id: str = DEFAULT_COLLEGE_ID) -> Dict:
    """
    Validates CSV import rows against departments, courses, and dates.
    Flags invalid branches, bad dates, and duplicate rows.
    """
    client = init_supabase_admin() or init_supabase()
    if not client:
        return {'success': False, 'message': 'Database unavailable'}

    stream = io.StringIO(file_stream.read().decode('utf-8', errors='ignore'))
    reader = csv.DictReader(stream)

    departments_map = {d['name'].lower(): d['id'] for d in (client.table('departments').select('id, name').execute().data or [])}
    subjects_map = {s['subject_code'].upper(): s['id'] for s in (client.table('subjects').select('id, subject_code').execute().data or [])}

    preview_rows = []
    valid_count = 0
    error_count = 0

    for idx, row in enumerate(reader):
        branch_raw = (row.get('branch') or row.get('department') or '').strip()
        code_raw = (row.get('course_code') or row.get('code') or '').strip().upper()
        course_name = (row.get('course_name') or row.get('course') or '').strip()
        sem_raw = (row.get('semester') or row.get('sem') or '').strip()
        date_raw = (row.get('exam_date') or row.get('date') or '').strip()
        time_raw = (row.get('time') or '').strip()
        exam_type = (row.get('exam_type') or 'THEORY').strip().upper()

        status = 'VALID'
        issues = []

        # Validate Branch
        dept_id = None
        for b_name, d_id in departments_map.items():
            if branch_raw.lower() in b_name or b_name in branch_raw.lower():
                dept_id = d_id
                break
        if not dept_id:
            status = 'WARNING'
            issues.append(f"Branch '{branch_raw}' will be auto-created.")

        # Validate Course Code
        sub_id = subjects_map.get(code_raw)
        if not sub_id:
            status = 'WARNING'
            issues.append(f"Course '{code_raw}' will be auto-created.")

        # Validate Date
        parsed_dates = parse_dates(date_raw)
        if not parsed_dates:
            status = 'ERROR'
            issues.append(f"Invalid date format: {date_raw}")

        if status == 'ERROR':
            error_count += 1
        else:
            valid_count += 1

        preview_rows.append({
            'row_num': idx + 1,
            'branch': branch_raw,
            'course_code': code_raw,
            'course_name': course_name,
            'semester': sem_raw,
            'exam_date': parsed_dates[0] if parsed_dates else date_raw,
            'time': time_raw,
            'exam_type': exam_type,
            'status': status,
            'issues': issues
        })

    return {
        'success': True,
        'preview_rows': preview_rows,
        'total': len(preview_rows),
        'valid_count': valid_count,
        'error_count': error_count
    }

def merge_course_aliases(canonical_subject_id: str, alias_code: str, admin_user: dict) -> Dict:
    """Associates an alternative course code variant to a canonical subject."""
    client = init_supabase_admin() or init_supabase()
    if not client:
        return {'success': False, 'message': 'Database unavailable'}

    code_norm = alias_code.strip().upper()
    try:
        client.table('subject_aliases').upsert({
            'subject_id': canonical_subject_id,
            'alias': code_norm,
            'alias_norm': code_norm.lower(),
            'priority': 2
        }).execute()

        log_admin_action(
            admin_id=admin_user.get('id') or admin_user.get('uid'),
            admin_email=admin_user.get('email', 'admin'),
            action="merge_course_alias",
            target_type="subject_alias",
            target_id=canonical_subject_id,
            details=f"Merged alias {code_norm} into subject {canonical_subject_id}"
        )
        return {'success': True, 'message': f"Alias '{code_norm}' mapped successfully."}
    except Exception as e:
        return {'success': False, 'message': str(e)}

def _parse_peer_meta(notes_flags: Optional[str], created_by: Optional[str] = None) -> Dict:
    """Parse verification metadata from notes_flags while staying backward-compatible."""
    raw = str(notes_flags or '').strip()
    if raw.startswith('PEER:'):
        try:
            parsed = json.loads(raw[5:])
            if isinstance(parsed, dict):
                return {
                    'status': parsed.get('status', 'pending'),
                    'confirmations': list(dict.fromkeys(parsed.get('confirmations') or [])),
                    'disputes': list(dict.fromkeys(parsed.get('disputes') or [])),
                    'threshold': int(parsed.get('threshold') or 2),
                    'is_official': False,
                }
        except Exception:
            pass
    if raw.lower().startswith('student contributed'):
        return {
            'status': 'pending',
            'confirmations': [created_by] if created_by else [],
            'disputes': [],
            'threshold': 2,
            'is_official': False,
        }
    return {
        'status': 'verified',
        'confirmations': [],
        'disputes': [],
        'threshold': 0,
        'is_official': True,
    }


def _serialize_peer_meta(meta: Dict) -> str:
    payload = {
        'status': meta.get('status', 'pending'),
        'confirmations': list(dict.fromkeys(meta.get('confirmations') or [])),
        'disputes': list(dict.fromkeys(meta.get('disputes') or [])),
        'threshold': int(meta.get('threshold') or 2),
    }
    return 'PEER:' + json.dumps(payload, separators=(',', ':'))


def _matches_student_properties(exam_row: Dict, profile: Dict) -> bool:
    """Check whether a student's profile matches the exam's college, branch, and semester."""
    if not profile:
        return False
    p_col = str(profile.get('college_id') or '').strip()
    p_dept = str(profile.get('branch_id') or profile.get('department_id') or '').strip()
    p_sem = profile.get('semester')
    e_col = str(exam_row.get('college_id') or '').strip()
    e_dept = str(exam_row.get('department_id') or '').strip()
    if not p_col or not p_dept or not p_sem:
        return False
    if e_col and p_col != e_col:
        return False
    if e_dept and p_dept != e_dept:
        return False
    return _parse_semester_num(p_sem) == _parse_semester_num(exam_row.get('semester'))


def _validate_exam_date(exam_date_str: str, is_admin: bool = False) -> Optional[str]:
    """Validate YYYY-MM-DD exam date and guard against stale/distant dates."""
    try:
        dt = datetime.strptime(str(exam_date_str).strip(), '%Y-%m-%d').date()
    except ValueError:
        return 'Invalid exam_date format. Expected YYYY-MM-DD.'
    if not is_admin:
        today = datetime.now(timezone.utc).date()
        if dt < (today - timedelta(days=90)):
            return 'Exam date cannot be more than 90 days in the past.'
        if dt > (today + timedelta(days=365)):
            return 'Exam date cannot be more than 1 year in the future.'
    return None


def submit_user_timetable_entry(data: dict, user: Optional[dict] = None, profile: Optional[dict] = None) -> Dict:
    """
    Allows a student/user to submit an exam timetable entry for their college, branch, and semester.
    Handles duplicates, competing dates, time-slot collisions, and initializes peer verification.
    """
    client = init_supabase_admin() or init_supabase()
    if not client:
        return {'success': False, 'message': 'Database client unavailable'}

    user_id = (user or {}).get('id') or (user or {}).get('uid')
    is_admin = bool((user or {}).get('role') == 'admin')
    prof = profile or {}
    college_id = str(data.get('college_id') or prof.get('college_id') or (user or {}).get('college_id') or DEFAULT_COLLEGE_ID).strip()
    department_id = str(data.get('department_id') or prof.get('branch_id') or prof.get('department_id') or (user or {}).get('department_id') or '').strip()
    semester = str(data.get('semester') or prof.get('semester') or '').strip()
    subject_name = str(data.get('subject_name', '')).strip()
    subject_code = str(data.get('subject_code', '')).strip().upper()
    exam_date = str(data.get('exam_date') or '').strip()
    start_time = data.get('start_time') or None
    end_time = data.get('end_time') or None
    exam_type = (data.get('exam_type') or 'THEORY').strip().upper()
    academic_term = data.get('academic_term') or 'Winter 2026'

    if not department_id or not semester or not exam_date or not subject_name:
        return {'success': False, 'message': 'Missing required fields: branch, semester, exam date, or subject name.'}

    if not user_id:
        return {'success': False, 'message': 'Authentication required to submit exam dates.'}

    if not is_admin and prof.get('college_id') and prof.get('branch_id') and prof.get('semester'):
        if not _matches_student_properties({'college_id': college_id, 'department_id': department_id, 'semester': semester}, prof):
            return {'success': False, 'message': 'You can only submit exam dates for your own college, branch, and semester.'}

    date_err = _validate_exam_date(exam_date, is_admin=is_admin)
    if date_err:
        return {'success': False, 'message': date_err}

    time_err = _validate_exam_times(start_time, end_time)
    if time_err:
        return {'success': False, 'message': time_err}

    sem_num = _parse_semester_num(semester)

    try:
        # 1. Ensure college_department mapping exists
        try:
            client.table('college_departments').upsert({
                'college_id': college_id,
                'department_id': department_id
            }).execute()
        except Exception:
            pass

        # 2. Resolve or create subject
        subject_id = data.get('subject_id')
        if not subject_id:
            sub_res = client.table('subjects').select('id')\
                .ilike('subject_code', subject_code if subject_code else subject_name)\
                .limit(1).execute()
            if sub_res.data:
                subject_id = sub_res.data[0]['id']
            else:
                ins_sub = client.table('subjects').insert({
                    'name': subject_name,
                    'subject_code': subject_code or subject_name[:8].upper(),
                    'department_id': department_id,
                    'semester': [sem_num]
                }).execute()
                subject_id = ins_sub.data[0]['id'] if ins_sub.data else None

        # 3. Check existing active entries for duplicate / competing date / slot collision
        competing_date = False
        slot_warning = None
        if subject_id:
            existing_rows = client.table('exam_schedules').select(
                'id, exam_date, start_time, semester, exam_type, academic_term, notes_flags, created_by'
            ).eq('college_id', college_id).eq('department_id', department_id).eq('subject_id', subject_id)\
             .eq('exam_type', exam_type).eq('academic_term', academic_term).eq('is_active', True).execute().data or []

            for ex in existing_rows:
                if _parse_semester_num(ex.get('semester')) != sem_num:
                    continue
                if str(ex.get('exam_date')) == exam_date:
                    if ex.get('created_by') == user_id:
                        return {'success': False, 'message': 'You already submitted this exam date.'}
                    return verify_user_timetable_entry(ex['id'], 'confirm', user=user, profile=prof)
                competing_date = True

        # Check same-day slot collision for different subject in same college/branch/semester
        same_day_rows = client.table('exam_schedules').select('id, subject_id, start_time, semester')\
            .eq('college_id', college_id).eq('department_id', department_id)\
            .eq('exam_date', exam_date).eq('is_active', True).execute().data or []
        for s_row in same_day_rows:
            if _parse_semester_num(s_row.get('semester')) == sem_num and s_row.get('subject_id') != subject_id:
                if not start_time or not s_row.get('start_time') or s_row.get('start_time') == start_time:
                    slot_warning = 'Another exam for this branch & semester is already scheduled on this date/time.'
                    break

        # 4. Also register in college_subjects with syllabus if provided
        try:
            from services.academic_calendar_service import save_college_subject
            save_college_subject(college_id=college_id, data={
                'department_id': department_id,
                'semester': semester,
                'subject_name': subject_name,
                'subject_code': subject_code or subject_name[:8].upper(),
                'syllabus_text': data.get('syllabus_text') or None,
                'syllabus_pdf_url': data.get('syllabus_pdf_url') or None,
                'credits': data.get('credits', 3)
            })
        except Exception:
            pass

        # 5. Insert into exam_schedules with pending peer verification metadata
        init_meta = {
            'status': 'verified' if is_admin else 'pending',
            'confirmations': [user_id],
            'disputes': [],
            'threshold': 0 if is_admin else 2,
        }
        sched_record = {
            'college_id': college_id,
            'department_id': department_id,
            'subject_id': subject_id,
            'programme': data.get('programme', 'B.Tech'),
            'semester': str(sem_num),
            'section': data.get('section') or None,
            'exam_date': exam_date,
            'start_time': start_time,
            'end_time': end_time,
            'exam_type': exam_type,
            'academic_term': academic_term,
            'is_reregistration': bool(data.get('is_reregistration', False)),
            'notes_flags': 'Official' if is_admin else _serialize_peer_meta(init_meta),
            'created_by': user_id,
            'is_active': True
        }

        try:
            res = client.table('exam_schedules').insert(sched_record).execute()
        except Exception as ins_err:
            if 'college_id' in str(ins_err):
                sched_record.pop('college_id', None)
                res = client.table('exam_schedules').insert(sched_record).execute()
            else:
                raise ins_err

        sched_id = res.data[0]['id'] if res.data else None
        msg = 'Exam date added successfully! Waiting for 1 more student in your college, branch & semester to verify.'
        if is_admin:
            msg = 'Exam timetable entry added and verified.'
        elif competing_date:
            msg = 'Alternative exam date submitted for peer verification against the existing date.'
        return {
            'success': True,
            'id': sched_id,
            'verification_status': init_meta['status'],
            'competing_date': competing_date,
            'warning': slot_warning,
            'message': msg,
            'entry': res.data[0] if res.data else sched_record
        }
    except Exception as e:
        logging.error(f"[TimetableService] submit_user_timetable_entry error: {e}")
        return {'success': False, 'message': str(e)}


def verify_user_timetable_entry(schedule_id: str, vote: str, user: Optional[dict] = None, profile: Optional[dict] = None) -> Dict:
    """
    Allows a peer student with the same (college, branch, semester) to confirm or dispute
    a student-submitted exam date. Promotes to verified at 2 confirmations; deactivates at 3 disputes.
    """
    client = init_supabase_admin() or init_supabase()
    if not client:
        return {'success': False, 'message': 'Database client unavailable'}

    user_id = (user or {}).get('id') or (user or {}).get('uid')
    if not user_id:
        return {'success': False, 'message': 'Authentication required to verify exam dates.'}

    vote_norm = str(vote or '').strip().lower()
    if vote_norm not in ('confirm', 'dispute'):
        return {'success': False, 'message': 'Vote must be "confirm" or "dispute".'}

    is_admin = bool((user or {}).get('role') == 'admin')
    prof = profile or {}

    try:
        row_res = client.table('exam_schedules').select(
            'id, college_id, department_id, subject_id, semester, exam_date, exam_type, academic_term, notes_flags, created_by, is_active'
        ).eq('id', schedule_id).limit(1).execute()
        if not row_res.data:
            return {'success': False, 'message': 'Exam schedule entry not found.'}
        row = row_res.data[0]
        if not row.get('is_active'):
            return {'success': False, 'message': 'This exam schedule entry is no longer active.'}

        if not is_admin and not _matches_student_properties(row, prof):
            return {'success': False, 'message': 'Only students from the same college, branch, and semester can verify this exam date.'}

        if row.get('created_by') == user_id and vote_norm == 'confirm' and not is_admin:
            return {'success': False, 'message': 'You cannot verify your own submission. Another classmate must confirm it.'}

        meta = _parse_peer_meta(row.get('notes_flags'), row.get('created_by'))
        if meta.get('is_official') and not is_admin:
            return {'success': False, 'message': 'Official schedules are already verified.'}

        confirms = [u for u in (meta.get('confirmations') or []) if u != user_id]
        disputes = [u for u in (meta.get('disputes') or []) if u != user_id]
        if vote_norm == 'confirm':
            confirms.append(user_id)
        else:
            disputes.append(user_id)

        threshold = int(meta.get('threshold') or 2)
        deactivate = False
        if len(confirms) >= threshold and len(confirms) > len(disputes):
            new_status = 'verified'
        elif len(disputes) >= 3 and len(disputes) > len(confirms):
            new_status = 'disputed'
            deactivate = True
        elif len(disputes) >= len(confirms) and len(disputes) > 0:
            new_status = 'disputed'
        else:
            new_status = 'pending'

        meta['status'] = new_status
        meta['confirmations'] = confirms
        meta['disputes'] = disputes

        update_payload = {'notes_flags': _serialize_peer_meta(meta)}
        if deactivate:
            update_payload['is_active'] = False
        client.table('exam_schedules').update(update_payload).eq('id', schedule_id).execute()

        # If newly verified, deactivate competing unverified candidates for the same subject/term/semester
        if new_status == 'verified' and row.get('subject_id'):
            sem_num = _parse_semester_num(row.get('semester'))
            peers = client.table('exam_schedules').select('id, semester, notes_flags, created_by')\
                .eq('college_id', row['college_id']).eq('department_id', row['department_id'])\
                .eq('subject_id', row['subject_id']).eq('exam_type', row['exam_type'])\
                .eq('academic_term', row['academic_term']).eq('is_active', True).neq('id', schedule_id).execute().data or []
            deactivate_ids = []
            for p in peers:
                if _parse_semester_num(p.get('semester')) == sem_num:
                    p_meta = _parse_peer_meta(p.get('notes_flags'), p.get('created_by'))
                    if not p_meta.get('is_official') and p_meta.get('status') != 'verified':
                        deactivate_ids.append(p['id'])
            if deactivate_ids:
                client.table('exam_schedules').update({'is_active': False}).in_('id', deactivate_ids).execute()

        return {
            'success': True,
            'id': schedule_id,
            'verification_status': new_status,
            'confirm_count': len(confirms),
            'dispute_count': len(disputes),
            'deactivated': deactivate,
            'message': 'Exam date verified!' if new_status == 'verified' else ('Marked as disputed.' if new_status == 'disputed' else 'Confirmation recorded.')
        }
    except Exception as e:
        logging.error(f"[TimetableService] verify_user_timetable_entry error: {e}")
        return {'success': False, 'message': str(e)}


_DAY_NAMES = {
    '1': 'Monday', '2': 'Tuesday', '3': 'Wednesday',
    '4': 'Thursday', '5': 'Friday', '6': 'Saturday',
    'MON': 'Monday', 'MONDAY': 'Monday',
    'TUE': 'Tuesday', 'TUESDAY': 'Tuesday',
    'WED': 'Wednesday', 'WEDNESDAY': 'Wednesday',
    'THU': 'Thursday', 'THURSDAY': 'Thursday',
    'FRI': 'Friday', 'FRIDAY': 'Friday',
    'SAT': 'Saturday', 'SATURDAY': 'Saturday',
}


def submit_user_class_entry(data: dict, user: Optional[dict] = None, profile: Optional[dict] = None) -> Dict:
    """Insert a regular class entry into class_schedules for the student's college, branch, semester & section."""
    client = init_supabase_admin() or init_supabase()
    if not client:
        return {'success': False, 'message': 'Database client unavailable'}

    user_id = (user or {}).get('id') or (user or {}).get('uid')
    if not user_id:
        return {'success': False, 'message': 'Authentication required.'}

    prof = profile or {}
    college_id = data.get('college_id') or prof.get('college_id') or DEFAULT_COLLEGE_ID
    department_id = data.get('department_id') or prof.get('branch_id') or prof.get('department_id')
    semester = data.get('semester') or prof.get('semester')
    section = str(data.get('section') or prof.get('section') or '').strip().upper() or None
    day_raw = str(data.get('day_of_week') or data.get('day') or '').strip().upper()
    day_of_week = _DAY_NAMES.get(day_raw)
    start_time = str(data.get('start_time') or '').strip()
    end_time = str(data.get('end_time') or '').strip()
    subject_name = str(data.get('subject_name') or data.get('name') or '').strip()
    if not (department_id and semester and day_of_week and start_time and end_time and subject_name):
        return {'success': False, 'message': 'Department, semester, day, start/end time, and subject are required.'}
    time_err = _validate_exam_times(start_time, end_time)
    if time_err:
        return {'success': False, 'message': time_err}

    sem_num = _parse_semester_num(semester)
    digit_to_roman = {1: 'I', 2: 'II', 3: 'III', 4: 'IV', 5: 'V', 6: 'VI', 7: 'VII', 8: 'VIII'}
    try:
        subject_id = data.get('subject_id')
        if not subject_id:
            s_res = client.table('subjects').select('id').ilike('name', subject_name).limit(1).execute()
            if s_res.data:
                subject_id = s_res.data[0]['id']
            else:
                code = (data.get('subject_code') or subject_name[:8]).strip().upper()
                ins = client.table('subjects').insert({
                    'name': subject_name,
                    'subject_code': code,
                    'department_id': department_id,
                    'semester': [sem_num]
                }).execute()
                subject_id = ins.data[0]['id'] if ins.data else None

        record = {
            'college_id': college_id,
            'department_id': department_id,
            'subject_id': subject_id,
            'semester': digit_to_roman.get(sem_num, str(sem_num)),
            'semester_no': sem_num,
            'section': section,
            'day_of_week': day_of_week,
            'start_time': start_time,
            'end_time': end_time,
            'room_number': (data.get('room_number') or data.get('room') or '').strip() or None,
            'faculty_name': (data.get('faculty_name') or '').strip() or None,
            'session_type': (data.get('session_type') or 'Lecture').strip(),
            'academic_term': data.get('academic_term') or 'Even Term - Summer 2027',
            'created_by': user_id,
            'is_active': True,
        }
        res = client.table('class_schedules').insert(record).execute()
        _invalidate_tt_cache()
        return {'success': True, 'id': res.data[0]['id'] if res.data else None, 'entry': res.data[0] if res.data else record}
    except Exception as e:
        logging.error(f"[TimetableService] submit_user_class_entry error: {e}")
        return {'success': False, 'message': str(e)}


def report_or_update_timetable_entry(
    schedule_type: str,
    schedule_id: str,
    data: dict,
    user: Optional[dict] = None,
    profile: Optional[dict] = None,
    can_edit_direct: bool = False,
) -> Dict:
    """Allow users to report wrong exam/class data and update the schedule row when authorized."""
    client = init_supabase_admin() or init_supabase()
    if not client:
        return {'success': False, 'message': 'Database client unavailable'}

    user_id = (user or {}).get('id') or (user or {}).get('uid')
    if not user_id:
        return {'success': False, 'message': 'Authentication required.'}

    stype = str(schedule_type or '').strip().lower()
    table = 'class_schedules' if stype == 'class' else 'exam_schedules'
    reason = str(data.get('reason') or '').strip()

    try:
        row_res = client.table(table).select('*').eq('id', schedule_id).limit(1).execute()
        if not row_res.data:
            return {'success': False, 'message': 'Schedule entry not found.'}
        row = row_res.data[0]

        is_owner = bool(row.get('created_by') and str(row.get('created_by')) == str(user_id))
        allow_update = bool(can_edit_direct or is_owner)
        updates = {}

        if stype == 'class':
            if data.get('day_of_week') or data.get('day'):
                d = _DAY_NAMES.get(str(data.get('day_of_week') or data.get('day')).strip().upper())
                if d:
                    updates['day_of_week'] = d
            if data.get('start_time'):
                updates['start_time'] = str(data['start_time']).strip()
            if data.get('end_time'):
                updates['end_time'] = str(data['end_time']).strip()
            if 'room_number' in data or 'room' in data:
                updates['room_number'] = str(data.get('room_number') if 'room_number' in data else data.get('room') or '').strip() or None
            if 'section' in data:
                updates['section'] = str(data.get('section') or '').strip().upper() or None
            if 'faculty_name' in data:
                updates['faculty_name'] = str(data.get('faculty_name') or '').strip() or None
        else:
            if data.get('exam_date'):
                updates['exam_date'] = str(data['exam_date']).strip()[:10]
            if data.get('start_time'):
                updates['start_time'] = str(data['start_time']).strip()
            if data.get('end_time'):
                updates['end_time'] = str(data['end_time']).strip()
            if data.get('exam_type'):
                updates['exam_type'] = str(data['exam_type']).strip().upper()
            if 'section' in data:
                updates['section'] = str(data.get('section') or '').strip().upper() or None

        time_err = _validate_exam_times(updates.get('start_time') or row.get('start_time'), updates.get('end_time') or row.get('end_time'))
        if time_err and updates:
            return {'success': False, 'message': time_err}

        updated = False
        if updates and allow_update:
            client.table(table).update(updates).eq('id', schedule_id).execute()
            updated = True
        elif updates and stype == 'exam' and not _parse_peer_meta(row.get('notes_flags'), row.get('created_by')).get('is_official'):
            # Student-submitted exam: allow direct update if no other confirmations yet, otherwise flag
            meta = _parse_peer_meta(row.get('notes_flags'), row.get('created_by'))
            if len(meta.get('confirmations') or []) <= 1:
                client.table(table).update(updates).eq('id', schedule_id).execute()
                updated = True

        # Record report/correction in audit/activity log for review
        try:
            from services.admin_service import log_user_activity
            log_user_activity(
                user_id=user_id,
                event_type='timetable_wrong_data_report',
                entity_id=schedule_id,
                metadata={
                    'table': table,
                    'reason': reason or 'Wrong timetable data reported',
                    'suggested_updates': updates,
                    'applied_directly': updated,
                },
            )
        except Exception:
            pass

        if not updated and stype == 'exam' and not _parse_peer_meta(row.get('notes_flags'), row.get('created_by')).get('is_official'):
            meta = _parse_peer_meta(row.get('notes_flags'), row.get('created_by'))
            disputes = list(dict.fromkeys([*(meta.get('disputes') or []), str(user_id)]))
            meta['disputes'] = disputes
            if len(disputes) >= 3:
                meta['status'] = 'disputed'
            client.table('exam_schedules').update({'notes_flags': _serialize_peer_meta(meta)}).eq('id', schedule_id).execute()

        msg = 'Timetable entry updated.' if updated else 'Report submitted! Our team and class reps will review and update this entry.'
        _invalidate_tt_cache()
        return {'success': True, 'updated': updated, 'message': msg}
    except Exception as e:
        logging.error(f"[TimetableService] report_or_update_timetable_entry error: {e}")
        return {'success': False, 'message': str(e)}


def save_class_schedule(data: dict, admin_user: dict, schedule_id: Optional[str] = None) -> Dict:
    """Create or update a regular class schedule in class_schedules."""
    client = init_supabase_admin() or init_supabase()
    if not client:
        return {'success': False, 'message': 'Database unavailable'}

    time_err = _validate_exam_times(data.get('start_time'), data.get('end_time'))
    if time_err:
        return {'success': False, 'message': time_err}

    day_raw = str(data.get('day_of_week') or data.get('day') or '').strip().upper()
    day_of_week = _DAY_NAMES.get(day_raw, data.get('day_of_week'))
    if not day_of_week:
        return {'success': False, 'message': 'Day of week is required.'}

    college_id = data.get('college_id') or DEFAULT_COLLEGE_ID
    dept_id = data.get('department_id')
    if not dept_id:
        return {'success': False, 'message': 'Department is required.'}

    sem_num = _parse_semester_num(data.get('semester'))
    digit_to_roman = {1: 'I', 2: 'II', 3: 'III', 4: 'IV', 5: 'V', 6: 'VI', 7: 'VII', 8: 'VIII'}
    try:
        subject_id = data.get('subject_id')
        if not subject_id:
            code = (data.get('course_code') or data.get('subject_code') or '').strip().upper()
            name = (data.get('course_name') or data.get('subject_name') or code).strip()
            if code or name:
                s_res = (client.table('subjects').select('id').ilike('subject_code', code).limit(1).execute()
                         if code else client.table('subjects').select('id').ilike('name', name).limit(1).execute())
                if s_res.data:
                    subject_id = s_res.data[0]['id']
                else:
                    ins = client.table('subjects').insert({
                        'name': name or code,
                        'subject_code': code or name[:8].upper(),
                        'department_id': dept_id,
                        'semester': [sem_num]
                    }).execute()
                    subject_id = ins.data[0]['id'] if ins.data else None

        record = {
            'college_id': college_id,
            'subject_id': subject_id,
            'department_id': dept_id,
            'program': data.get('program') or data.get('programme') or 'B.Tech',
            'semester': digit_to_roman.get(sem_num, str(sem_num)),
            'semester_no': sem_num,
            'section': (data.get('section') or '').strip().upper() or None,
            'day_of_week': day_of_week,
            'start_time': data.get('start_time') or None,
            'end_time': data.get('end_time') or None,
            'room_number': (data.get('room_number') or '').strip() or None,
            'faculty_name': (data.get('faculty_name') or '').strip() or None,
            'session_type': (data.get('session_type') or 'TH').strip(),
            'batch': (data.get('batch') or '').strip() or None,
            'academic_term': data.get('academic_term') or 'Even Term - Summer 2027',
            'is_active': True,
        }
        if schedule_id:
            res = client.table('class_schedules').update(record).eq('id', schedule_id).execute()
        else:
            res = client.table('class_schedules').insert(record).execute()
        _invalidate_tt_cache()
        log_admin_action(
            admin_id=admin_user.get('id') or admin_user.get('uid'),
            admin_email=admin_user.get('email', 'admin'),
            action="update_class_schedule" if schedule_id else "create_class_schedule",
            target_type="class_schedule",
            target_id=schedule_id or (res.data[0]['id'] if res.data else 'new'),
            details=f"Saved class schedule {record.get('day_of_week')} {record.get('start_time')}"
        )
        return {'success': True, 'data': res.data[0] if res.data else record}
    except Exception as e:
        logging.error(f"[TimetableService] save_class_schedule error: {e}")
        return {'success': False, 'message': str(e)}


def delete_class_schedule(schedule_id: str, admin_user: dict) -> Dict:
    """Soft-archive a class schedule."""
    client = init_supabase_admin() or init_supabase()
    if not client:
        return {'success': False, 'message': 'Database unavailable'}
    try:
        client.table('class_schedules').update({'is_active': False}).eq('id', schedule_id).execute()
        _invalidate_tt_cache()
        log_admin_action(
            admin_id=admin_user.get('id') or admin_user.get('uid'),
            admin_email=admin_user.get('email', 'admin'),
            action="delete_class_schedule",
            target_type="class_schedule",
            target_id=schedule_id,
            details="Archived class schedule"
        )
        return {'success': True}
    except Exception as e:
        return {'success': False, 'message': str(e)}
