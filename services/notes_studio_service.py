"""
Admin Notes Studio Service.
Ranks subjects by missing notes + view demand, manages syllabus lookup/creation,
parses syllabus units, and generates structured LLM prompts for Markdown notes.
"""
import logging
import re
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from methods.supabase_helper import init_supabase, init_supabase_admin
from services.academic_calendar_service import DEFAULT_GHRCE_ID

_UNIT_HEADER_RE = re.compile(
    r'(?im)^\s*(?:#{1,4}\s*)?(?:unit|module|chapter|section)\s*[-–—:]?\s*([0-9]+|[ivxlcdm]+)\b[.:–—\-\s]*(.*)$'
)

_STUDIO_CACHE: Dict[str, Any] = {'subjects': None, 'ts': 0.0}
_STUDIO_CACHE_TTL = 120.0


def invalidate_studio_cache() -> None:
    _STUDIO_CACHE['subjects'] = None
    _STUDIO_CACHE['ts'] = 0.0


def _fetch_all_rows(client: Any, table: str, columns: str, page_size: int = 1000, max_rows: int = 20000) -> List[Dict[str, Any]]:
    """Paginate Supabase PostgREST queries beyond the 1000-row cap."""
    rows: List[Dict[str, Any]] = []
    offset = 0
    while offset < max_rows:
        res = client.table(table).select(columns).order('id').range(offset, offset + page_size - 1).execute()
        batch = res.data or []
        rows.extend(batch)
        if len(batch) < page_size:
            break
        offset += page_size
    return rows


def _split_codes(raw: Optional[str]) -> List[str]:
    if not raw:
        return []
    parts = re.split(r'[,/;|\s]+', str(raw).upper())
    return [p.strip() for p in parts if len(p.strip()) >= 2]


def _norm_name(raw: Optional[str]) -> str:
    return re.sub(r'[^a-z0-9]+', ' ', (raw or '').lower()).strip()


def parse_syllabus_units(syllabus_text: Optional[str]) -> List[Dict[str, str]]:
    """Parse syllabus text into a list of {unit_number, title, content} dicts."""
    text = (syllabus_text or '').strip()
    if not text:
        return []

    lines = text.splitlines()
    units: List[Dict[str, str]] = []
    current: Optional[Dict[str, Any]] = None

    for line in lines:
        match = _UNIT_HEADER_RE.match(line)
        if match:
            if current:
                units.append({
                    'unit_number': current['unit_number'],
                    'title': current['title'],
                    'content': '\n'.join(current['lines']).strip(),
                })
            unit_num = match.group(1).upper()
            unit_title = (match.group(2) or '').strip() or f"Unit {unit_num}"
            current = {
                'unit_number': unit_num,
                'title': unit_title,
                'lines': [],
            }
        elif current is not None:
            current['lines'].append(line)

    if current:
        units.append({
            'unit_number': current['unit_number'],
            'title': current['title'],
            'content': '\n'.join(current['lines']).strip(),
        })

    if not units:
        units.append({
            'unit_number': '1',
            'title': 'Full Syllabus',
            'content': text,
        })

    return units


def build_unit_prompt(subject_name: str, subject_code: str, unit: Dict[str, str]) -> str:
    """Build a detailed Markdown-note prompt for an LLM, including PenGPT diagram markers."""
    code_part = f" ({subject_code})" if subject_code else ""
    return (
        f"You are an expert university professor writing exam-ready handwritten study notes for "
        f"{subject_name}{code_part}.\n\n"
        f"Target Unit: Unit {unit['unit_number']} — {unit['title']}\n"
        f"Syllabus Topics:\n{unit['content'] or unit['title']}\n\n"
        "Output ONLY a clean Markdown (.md) document following these rules:\n"
        "1. Use `#` for the unit title, `##` for major topics, and `###` for subtopics.\n"
        "2. Explain every topic clearly in concise, human-notebook bullet points, definitions, "
        "formulas, and step-by-step worked examples.\n"
        "3. Avoid complex HTML or wide markdown tables; keep lines concise so they render cleanly "
        "in a handwritten notebook.\n"
        "4. Wherever a diagram, flowchart, architecture, or graph helps understanding, insert a "
        "standalone marker on its own line in this exact format:\n"
        "   [diagram: concise description of the hand-drawn sketch, e.g., 'labeled block diagram of CPU with ALU, CU, and Registers']\n"
        "5. End with a `## Quick Revision & Important Exam Questions` section."
    )


def get_subjects_priority_list(limit: int = 2000, force_refresh: bool = False) -> List[Dict[str, Any]]:
    """
    Return subjects sorted with:
      1. Subjects without approved notes on top (has_notes == False first)
      2. Highest total document view_count descending
      3. Subject name ascending
    """
    now = time.monotonic()
    if not force_refresh and _STUDIO_CACHE['subjects'] is not None and (now - _STUDIO_CACHE['ts']) < _STUDIO_CACHE_TTL:
        return _STUDIO_CACHE['subjects'][:max(1, min(limit, 5000))]

    client = init_supabase_admin() or init_supabase()
    if not client:
        return []

    try:
        subjects = _fetch_all_rows(client, 'subjects', 'id, name, subject_code, abbreviation, semester')
    except Exception as exc:
        logging.error("[NotesStudio] Failed to load subjects: %s", exc)
        return []

    if not subjects:
        return []

    stats: Dict[str, Dict[str, Any]] = {}
    try:
        all_docs = _fetch_all_rows(client, 'documents', 'subject_id, document_category, view_count, status, file_url')
        for doc in all_docs:
            sid = doc.get('subject_id')
            if not sid:
                continue
            entry = stats.setdefault(sid, {
                'total_views': 0,
                'total_docs': 0,
                'notes_count': 0,
                'syllabus_doc_url': None,
            })
            entry['total_views'] += int(doc.get('view_count') or 0)
            entry['total_docs'] += 1
            cat = (doc.get('document_category') or '').strip().lower()
            status = (doc.get('status') or '').strip().lower()
            if cat in ('notes', 'note', 'handwritten_notes') and status in ('approved', 'published', ''):
                entry['notes_count'] += 1
            elif cat == 'syllabus' and not entry['syllabus_doc_url'] and doc.get('file_url'):
                entry['syllabus_doc_url'] = doc.get('file_url')
    except Exception as exc:
        logging.warning("[NotesStudio] Failed to aggregate document stats: %s", exc)

    syllabus_by_code: Dict[str, Dict[str, Any]] = {}
    syllabus_by_name: Dict[str, Dict[str, Any]] = {}
    try:
        cs_rows = _fetch_all_rows(client, 'college_subjects', 'subject_code, subject_name, syllabus_text, syllabus_pdf_url')
        for row in cs_rows:
            has_content = bool((row.get('syllabus_text') or '').strip() or row.get('syllabus_pdf_url'))
            for token in _split_codes(row.get('subject_code')):
                existing = syllabus_by_code.get(token)
                if not existing or (row.get('syllabus_text') and not existing.get('syllabus_text')):
                    syllabus_by_code[token] = row
            n_key = _norm_name(row.get('subject_name'))
            if n_key and has_content and n_key not in syllabus_by_name:
                syllabus_by_name[n_key] = row
    except Exception as exc:
        logging.warning("[NotesStudio] Failed to load college_subjects: %s", exc)

    enriched: List[Dict[str, Any]] = []
    for subj in subjects:
        name = subj.get('name') or 'Untitled Subject'
        if '(merged ' in name.lower():
            continue
        sid = subj['id']
        raw_code = (subj.get('subject_code') or subj.get('abbreviation') or '').strip().upper()
        codes = _split_codes(raw_code)
        st = stats.get(sid, {})

        cs = {}
        for c in codes:
            if c in syllabus_by_code:
                cs = syllabus_by_code[c]
                if (cs.get('syllabus_text') or '').strip():
                    break
        if not cs:
            cs = syllabus_by_name.get(_norm_name(name), {})

        notes_count = st.get('notes_count', 0)
        has_syllabus = bool((cs.get('syllabus_text') or '').strip() or cs.get('syllabus_pdf_url') or st.get('syllabus_doc_url'))
        enriched.append({
            'id': sid,
            'name': name,
            'subject_code': raw_code,
            'semester': subj.get('semester') or '',
            'total_views': st.get('total_views', 0),
            'total_docs': st.get('total_docs', 0),
            'notes_count': notes_count,
            'has_notes': notes_count > 0,
            'has_syllabus': has_syllabus,
        })

    enriched.sort(key=lambda item: (item['has_notes'], -item['total_views'], item['name'].lower()))
    _STUDIO_CACHE['subjects'] = enriched
    _STUDIO_CACHE['ts'] = now
    return enriched[:max(1, min(limit, 5000))]


def get_subject_syllabus_detail(subject_id: str) -> Dict[str, Any]:
    """Fetch subject metadata, syllabus text/PDF, parsed units, and per-unit prompts."""
    client = init_supabase_admin() or init_supabase()
    if not client:
        return {'success': False, 'message': 'Database unavailable'}

    try:
        subj_res = client.table('subjects').select(
            'id, name, subject_code, abbreviation, semester, department_id'
        ).eq('id', subject_id).limit(1).execute()
        if not subj_res.data:
            return {'success': False, 'message': 'Subject not found'}
        subj = subj_res.data[0]
    except Exception as exc:
        logging.error("[NotesStudio] Subject lookup failed: %s", exc)
        return {'success': False, 'message': 'Failed to load subject'}

    code = (subj.get('subject_code') or subj.get('abbreviation') or '').strip().upper()
    codes = _split_codes(code)
    syllabus_text = ''
    syllabus_pdf_url = None

    try:
        cs_rows = _fetch_all_rows(client, 'college_subjects', 'id, subject_code, subject_name, syllabus_text, syllabus_pdf_url, semester')
        target_name = _norm_name(subj.get('name'))
        for row in cs_rows:
            row_codes = set(_split_codes(row.get('subject_code')))
            if (codes and row_codes.intersection(codes)) or (target_name and _norm_name(row.get('subject_name')) == target_name):
                if (row.get('syllabus_text') or '').strip():
                    syllabus_text = row['syllabus_text'].strip()
                    syllabus_pdf_url = row.get('syllabus_pdf_url')
                    break
                if not syllabus_pdf_url and row.get('syllabus_pdf_url'):
                    syllabus_pdf_url = row.get('syllabus_pdf_url')
    except Exception as exc:
        logging.warning("[NotesStudio] college_subjects lookup failed: %s", exc)

    if not syllabus_pdf_url:
        try:
            doc_res = client.table('documents').select('file_url').eq(
                'subject_id', subject_id
            ).eq('document_category', 'syllabus').limit(1).execute()
            if doc_res.data:
                syllabus_pdf_url = doc_res.data[0].get('file_url')
        except Exception as exc:
            logging.warning("[NotesStudio] syllabus document lookup failed: %s", exc)

    units = parse_syllabus_units(syllabus_text)
    for unit in units:
        unit['prompt'] = build_unit_prompt(subj.get('name') or 'Subject', code, unit)

    invalidate_studio_cache()
    return {
        'success': True,
        'subject': {
            'id': subj['id'],
            'name': subj.get('name') or '',
            'subject_code': code,
            'semester': subj.get('semester') or '',
        },
        'syllabus_text': syllabus_text,
        'syllabus_pdf_url': syllabus_pdf_url,
        'units': units,
    }


def save_subject_syllabus(subject_id: str, syllabus_text: str, semester: Optional[str] = None) -> Dict[str, Any]:
    """Save or update syllabus_text for a subject in college_subjects."""
    text = (syllabus_text or '').strip()
    if not text:
        return {'success': False, 'message': 'Syllabus text cannot be empty'}

    client = init_supabase_admin() or init_supabase()
    if not client:
        return {'success': False, 'message': 'Database unavailable'}

    try:
        subj_res = client.table('subjects').select(
            'id, name, subject_code, abbreviation, semester, department_id'
        ).eq('id', subject_id).limit(1).execute()
        if not subj_res.data:
            return {'success': False, 'message': 'Subject not found'}
        subj = subj_res.data[0]
    except Exception as exc:
        logging.error("[NotesStudio] Subject lookup for save failed: %s", exc)
        return {'success': False, 'message': 'Failed to load subject'}

    code = (subj.get('subject_code') or subj.get('abbreviation') or subj['name'][:20]).strip().upper()
    sem_val = str(semester or subj.get('semester') or '1').strip()
    now_iso = datetime.now(timezone.utc).isoformat()

    try:
        existing = client.table('college_subjects').select('id').eq(
            'college_id', DEFAULT_GHRCE_ID
        ).eq('subject_code', code).limit(1).execute()

        if existing.data:
            client.table('college_subjects').update({
                'syllabus_text': text,
                'subject_name': subj.get('name') or code,
                'semester': sem_val,
                'updated_at': now_iso,
            }).eq('id', existing.data[0]['id']).execute()
        else:
            client.table('college_subjects').insert({
                'college_id': DEFAULT_GHRCE_ID,
                'semester': sem_val,
                'subject_name': subj.get('name') or code,
                'subject_code': code,
                'syllabus_text': text,
                'updated_at': now_iso,
            }).execute()
        invalidate_studio_cache()
        return {'success': True}
    except Exception as exc:
        logging.error("[NotesStudio] Save syllabus failed: %s", exc)
        return {'success': False, 'message': 'Failed to save syllabus'}


def publish_studio_note(
    subject_id: str,
    pdf_bytes: bytes,
    title: str,
    admin_user_id: str,
    admin_email: str,
    markdown_text: str = '',
    units: Optional[List[int]] = None,
) -> Dict[str, Any]:
    """Upload generated handwritten PDF to storage and publish directly as an approved AbhiHub note."""
    if not pdf_bytes:
        return {'success': False, 'message': 'Empty PDF payload'}

    client = init_supabase_admin() or init_supabase()
    if not client:
        return {'success': False, 'message': 'Database unavailable'}

    try:
        subj_res = client.table('subjects').select(
            'id, name, subject_code, abbreviation, semester, department_id'
        ).eq('id', subject_id).limit(1).execute()
        if not subj_res.data:
            return {'success': False, 'message': 'Subject not found'}
        subj = subj_res.data[0]
    except Exception as exc:
        logging.error("[NotesStudio] Subject lookup for publish failed: %s", exc)
        return {'success': False, 'message': 'Failed to load subject'}

    subj_name = subj.get('name') or 'Subject'
    subj_code = (subj.get('subject_code') or subj.get('abbreviation') or '').strip().upper()
    clean_title = (title or f"{subj_name} Handwritten Notes").strip()
    safe_slug = re.sub(r'[^a-zA-Z0-9_-]+', '_', clean_title).strip('_') or 'handwritten_notes'
    filename = f"{safe_slug}.pdf"

    from methods.cloudinary_upload import upload_file_to_cloudinary
    from methods.supabase_helper import save_file_record

    upload_res = upload_file_to_cloudinary(
        file_data=pdf_bytes,
        filename=filename,
        user_id=admin_user_id,
        folder='notes_studio',
        compress=False,
    )
    if not upload_res.get('success'):
        return {'success': False, 'message': upload_res.get('error') or 'Storage upload failed'}

    file_url = upload_res.get('secure_url') or upload_res.get('url') or upload_res.get('supabase_url')
    public_id = upload_res.get('public_id') or ''
    file_size = int(upload_res.get('bytes') or len(pdf_bytes))

    raw_sem = subj.get('semester')
    sem_list = [int(x) for x in re.findall(r'\d+', str(raw_sem or '')) if 1 <= int(x) <= 12]
    sem_int = sem_list[0] if sem_list else None

    units_list = sorted({int(u) for u in (units or []) if str(u).isdigit() and 1 <= int(u) <= 5})
    if not units_list:
        found_units = re.findall(r'\bunit\s*[-:]?\s*([1-5])\b', f"{clean_title} {markdown_text[:600]}", re.I)
        units_list = sorted({int(u) for u in found_units})

    import hashlib
    from datetime import datetime
    now = datetime.now()
    file_hash = hashlib.sha256(pdf_bytes).hexdigest()
    academic_session = f"{now.year - 1}-{str(now.year)[-2:]}"

    save_res = save_file_record(
        user_id=admin_user_id,
        user_email=admin_email,
        file_name=filename,
        file_url=file_url,
        file_type='pdf',
        file_size=file_size,
        cloudinary_public_id=public_id,
        subject_name=subj_name,
        document_type='notes',
        year=str(now.year),
        college_id=subj.get('college_id') or DEFAULT_GHRCE_ID,
        branch_id=subj.get('department_id'),
        subject_code=subj_code,
        semesters=sem_list,
        title=clean_title,
        description='Handwritten notes generated via Admin Notes Studio (PenGPT).',
        subject_id=subject_id,
        semester=sem_int,
        file_hash=file_hash,
        session=academic_session,
        material_date=now.strftime('%Y-%m-%d'),
        units=units_list,
        author='AbhiHub Studio',
    )
    if not save_res.get('success'):
        return {'success': False, 'message': save_res.get('error') or 'Failed to save document record'}

    doc = save_res.get('data') or {}
    doc_id = doc.get('id')
    if doc_id:
        try:
            upd = {'status': 'approved'}
            if markdown_text:
                upd['image_alt'] = markdown_text
            client.table('documents').update(upd).eq('id', doc_id).execute()
        except Exception as exc:
            logging.warning("[NotesStudio] Could not auto-approve published note %s: %s", doc_id, exc)
        if markdown_text:
            try:
                existing = client.table('document_ocr').select('file_id').eq('file_id', str(doc_id)).limit(1).execute()
                if existing.data:
                    client.table('document_ocr').update({
                        'extracted_text': markdown_text,
                        'status': 'done',
                    }).eq('file_id', str(doc_id)).execute()
                else:
                    client.table('document_ocr').insert({
                        'file_id': str(doc_id),
                        'extracted_text': markdown_text,
                        'status': 'done',
                    }).execute()
            except Exception as exc:
                logging.warning("[NotesStudio] Could not store markdown in document_ocr for %s: %s", doc_id, exc)

    invalidate_studio_cache()
    url_slug = re.sub(r'[^a-z0-9]+', '-', clean_title.lower()).strip('-') or 'notes'
    resource_url = f"/resources/{url_slug}-{doc_id}" if doc_id else ''
    return {
        'success': True,
        'document_id': doc_id,
        'file_url': file_url,
        'resource_url': resource_url,
        'title': clean_title,
    }


def list_recent_studio_uploads(subject_id: Optional[str] = None, limit: int = 12) -> List[Dict[str, Any]]:
    """Return recent documents uploaded via Admin Notes Studio."""
    client = init_supabase_admin() or init_supabase()
    if not client:
        return []
    try:
        q = client.table('documents').select(
            'id, title, file_url, file_size_bytes, subject_id, status, created_at, description'
        ).ilike('description', '%Admin Notes Studio%')
        if subject_id:
            q = q.eq('subject_id', subject_id)
        res = q.order('created_at', desc=True).limit(limit).execute()
        rows = []
        for r in (res.data or []):
            desc_obj: Dict[str, Any] = {}
            desc_raw = r.get('description') or ''
            if isinstance(desc_raw, str) and desc_raw.startswith('{'):
                try:
                    desc_obj = json.loads(desc_raw)
                except Exception:
                    desc_obj = {}
            doc_id = r.get('id')
            title_val = r.get('title') or 'notes'
            slug = re.sub(r'[^a-z0-9]+', '-', str(title_val).lower()).strip('-') or 'notes'
            rows.append({
                'id': doc_id,
                'title': title_val,
                'file_url': r.get('file_url'),
                'resource_url': f"/resources/{slug}-{doc_id}" if doc_id else '',
                'file_size': r.get('file_size_bytes'),
                'subject_id': r.get('subject_id'),
                'subject_name': desc_obj.get('subject') or '',
                'subject_code': desc_obj.get('subject_code') or '',
                'semester': desc_obj.get('semester'),
                'units': desc_obj.get('units') or [],
                'status': r.get('status'),
                'created_at': r.get('created_at'),
            })
        return rows
    except Exception as exc:
        logging.error("[NotesStudio] Failed to list recent uploads: %s", exc)
        return []


_PENGPT_HAND_INSTANCE = None
_PENGPT_MODULE = None


def _get_pengpt_hand(static_folder: str = 'static'):
    """Lazy-load greydanus/pengpt Pen('hand.npz') once in memory."""
    global _PENGPT_HAND_INSTANCE, _PENGPT_MODULE
    if _PENGPT_HAND_INSTANCE is not None and _PENGPT_MODULE is not None:
        return _PENGPT_MODULE, _PENGPT_HAND_INSTANCE

    import importlib.util
    import os
    import urllib.request

    model_dir = os.path.join(static_folder or 'static', 'models', 'pengpt')
    os.makedirs(model_dir, exist_ok=True)
    pen_path = os.path.join(model_dir, 'pen.py')
    hand_path = os.path.join(model_dir, 'hand.npz')

    if not os.path.exists(pen_path) or os.path.getsize(pen_path) == 0:
        urllib.request.urlretrieve('https://raw.githubusercontent.com/greydanus/pengpt/main/inference/pen.py', pen_path)
    if not os.path.exists(hand_path) or os.path.getsize(hand_path) == 0:
        urllib.request.urlretrieve('https://github.com/greydanus/pengpt/releases/download/models-2026-11-16/hand.npz', hand_path)

    spec = importlib.util.spec_from_file_location('pengpt_pen', pen_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    _PENGPT_MODULE = mod
    _PENGPT_HAND_INSTANCE = mod.Pen(hand_path)
    return _PENGPT_MODULE, _PENGPT_HAND_INSTANCE


def get_pengpt_writers(static_folder: str = 'static') -> List[str]:
    """Return available PenGPT writer style IDs from hand.npz."""
    _, hand = _get_pengpt_hand(static_folder)
    return [w for w in getattr(hand, 'writers', []) if w]


_PEN_SAFE_TOKEN_RE = re.compile(r"^[A-Za-z0-9.,:;?!'\"()\[\]{}%#+\-]+$")


def _is_pen_safe_token(tok: str) -> bool:
    if not tok or not _PEN_SAFE_TOKEN_RE.match(tok):
        return False
    if '.' in tok and ('/' in tok or tok.lower().endswith(('.com', '.org', '.net', '.edu', '.io', '.in'))):
        return False
    return True


def render_pengpt_lines(
    lines: List[Dict[str, Any]],
    writer: str = '',
    seed_offset: int = 0,
    static_folder: str = 'static',
) -> List[Dict[str, Any]]:
    """Render a batch of text lines into PenGPT SVG paths + SVG text fallbacks for non-ASCII/math tokens."""
    pen_mod, hand = _get_pengpt_hand(static_folder)
    safe_writer = writer if writer in getattr(hand, 'writers', []) else ''
    rendered: List[Dict[str, Any]] = []
    space = 0.34

    for idx, item in enumerate(lines[:120]):
        raw_text = (item.get('text') or '').strip()
        text = re.sub(r'^[•·→⇒>*]+\s*', '', raw_text).strip()
        scale = float(item.get('scale') or 26.0)
        if not text:
            rendered.append({'paths': [], 'fallbacks': []})
            continue

        tokens = text.split()
        # Render safe ASCII tokens via PenGPT in contiguous runs, keep math/Greek/URLs as crisp fallbacks
        token_items: List[Any] = []
        run: List[str] = []

        def flush_run(run_idx_offset: int) -> None:
            if not run:
                return
            words = hand.write(' '.join(run), writer=safe_writer, temperature=0.10, seed=seed_offset + idx + run_idx_offset)
            for k, orig_tok in enumerate(run):
                w = words[k] if k < len(words) else None
                if w is not None and len(w):
                    h = float(w[:, 1].max() - w[:, 1].min())
                    width = float(w[:, 0].max() - w[:, 0].min())
                    if h < 0.025 and width > 0.7:
                        token_items.append(('fb', orig_tok))
                    else:
                        if h > 1e-4:
                            if h < 0.15:
                                w = w.copy()
                                w[:, :2] *= (0.17 / h)
                            elif h > 0.36:
                                w = w.copy()
                                w[:, :2] *= (0.34 / h)
                        token_items.append(('pen', w))
                else:
                    token_items.append(('fb', orig_tok))
            run.clear()

        for t_idx, tok in enumerate(tokens):
            if _is_pen_safe_token(tok):
                run.append(tok)
            else:
                flush_run(t_idx)
                token_items.append(('fb', tok))
        flush_run(len(tokens))

        paths: List[str] = []
        fallbacks: List[Dict[str, Any]] = []
        x = 0.0
        for kind, val in token_items:
            if kind == 'pen':
                p = val - [val[:, 0].min(), 0, 0]
                placed_p = p + [x, 0.0, 0.0]
                for a, b in pen_mod.strokes(placed_p):
                    xy = placed_p[a:b, :2] * scale
                    if len(xy) == 1:
                        xy = [xy[0], [xy[0][0] + 0.3, xy[0][1] + 0.3]]
                    paths.append('M ' + ' L '.join(f'{u:.1f} {v:.1f}' for u, v in xy))
                x += float(p[:, 0].max()) + space
            else:
                fallbacks.append({'text': val, 'x': round(x * scale, 1)})
                x += max(0.22, len(val) * 0.21) + space * 0.85

        rendered.append({'paths': paths, 'fallbacks': fallbacks})
    return rendered
