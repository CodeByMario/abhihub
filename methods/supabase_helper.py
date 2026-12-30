"""
Supabase Helper Module
Provides functions to interact with Supabase for storing labeled papers and documents.
"""

import os
import json
import logging
import traceback
import time
import re
from datetime import datetime
from typing import Dict, Optional, List, Any
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

log = logging.getLogger(__name__)

# Try to import supabase
try:
    from supabase import create_client, Client, ClientOptions
    SUPABASE_AVAILABLE = True
except ImportError:
    SUPABASE_AVAILABLE = False
    Client = None
    ClientOptions = None
    logging.warning("Warning: supabase-py not installed. Install with: pip install supabase")

SUPABASE_URL = os.getenv("SUPABASE_URL")
# Public/anon key — accepts legacy name SUPABASE_KEY or new SUPABASE_PUBLIC_API_KEY
SUPABASE_KEY = os.getenv("SUPABASE_KEY") or os.getenv("SUPABASE_PUBLIC_API_KEY") or ""
# Supabase secret key for server-side admin access. Keep it out of browser code.
SUPABASE_SECRET_API_KEY = os.getenv("SUPABASE_SECRET_API_KEY") or ""

def _resolve_admin_key() -> str:
    """Return the explicitly configured server-side Supabase secret key.

    Never derive an elevated credential from the project JWT signing secret,
    accept ambiguous legacy environment variables, or fall back to the public
    key for an admin client.
    """
    return SUPABASE_SECRET_API_KEY

import threading

_local_context = threading.local()
_supabase_client = None
_supabase_admin_client = None


def reset_thread_client():
    """Reset thread-local client if a socket connection was corrupted."""
    _local_context.client = None
    _local_context.admin_client = None


def init_supabase_admin():
    """Supabase client using the server-side secret key (bypasses RLS).

    Use ONLY for tables blocked by RLS for the anon key (e.g. user_crushes).
    Thread-safe: assigns each thread its own client to avoid WinError 10035.
    """
    global _supabase_admin_client
    if not SUPABASE_AVAILABLE:
        logging.error("❌ init_supabase_admin: supabase-py not installed")
        return None
    admin_key = _resolve_admin_key()
    if not SUPABASE_URL or not admin_key:
        logging.error("❌ init_supabase_admin: SUPABASE_URL or SUPABASE_SECRET_API_KEY missing")
        return None

    client = getattr(_local_context, 'admin_client', None)
    if client is None:
        try:
            client = create_client(
                SUPABASE_URL,
                admin_key,
                options=ClientOptions(
                    schema="abhihub",
                    postgrest_client_timeout=int(os.getenv("SUPABASE_TIMEOUT", "10"))
                )
            )
            _local_context.admin_client = client
        except Exception as e:
            traceback.print_exc()
            logging.error(f"Error initializing Supabase admin client: {e}")
            return None

    _supabase_admin_client = client
    return client


def init_supabase():
    """Thread-safe Supabase client on abhihub schema.
    
    Uses threading.local() so background worker threads (APScheduler) and
    Flask request threads do not share non-blocking HTTP/2 sockets under Windows.
    """
    global _supabase_client
    if not SUPABASE_AVAILABLE:
        logging.error("❌ list_supabase: SUPABASE_AVAILABLE is False")
        return None
    if not SUPABASE_URL:
        logging.error("❌ list_supabase: SUPABASE_URL is empty")
        return None
    active_key = _resolve_admin_key() or SUPABASE_KEY
    if not active_key:
        logging.error("❌ list_supabase: SUPABASE_KEY is empty")
        return None

    client = getattr(_local_context, 'client', None)
    if client is None:
        try:
            client = create_client(
                SUPABASE_URL, 
                active_key,
                options=ClientOptions(
                    schema="abhihub",
                    postgrest_client_timeout=int(os.getenv("SUPABASE_TIMEOUT", "10"))
                )
            )
            _local_context.client = client
        except Exception as e:
            traceback.print_exc()
            logging.error(f"Error initializing Supabase client: {e}")
            return None

    _supabase_client = client
    return client


class _SupabaseProxy:
    """Thread-safe proxy delegating to init_supabase()."""
    def __getattr__(self, name):
        client = init_supabase()
        if client is None:
            raise RuntimeError("Supabase client is not available")
        return getattr(client, name)

supabase = _SupabaseProxy()


def get_device_type(user_agent: str) -> str:
    """Detect device type from user agent string."""
    ua = (user_agent or '').lower()
    if 'mobile' in ua or 'android' in ua or 'iphone' in ua:
        return 'mobile'
    if 'tablet' in ua or 'ipad' in ua:
        return 'tablet'
    return 'desktop'


from data.db import format_file_size, validate_uuid

_DEGREE_ONLY_NAMES = {
    'btech', 'b.tech', 'b tech', 'mtech', 'm.tech', 'm tech',
    'bsc', 'b.sc', 'b sc', 'msc', 'm.sc', 'm sc',
    'bca', 'mca', 'mba', 'bba', 'diploma', 'phd', 'ph.d', 'ph d',
    'be', 'b.e', 'me', 'm.e', 'bcom', 'b.com', 'mcom', 'm.com',
}


def is_degree_only_name(name: str) -> bool:
    """Return True if name is solely a degree label (e.g. B.Tech, M.Tech, B.Sc)."""
    if not name:
        return False
    cleaned = re.sub(r'\s+', ' ', str(name).strip().lower())
    return cleaned in _DEGREE_ONLY_NAMES or re.sub(r'[^a-z0-9]', '', cleaned) in _DEGREE_ONLY_NAMES


def clean_subject_name(name: str) -> str:
    """Strip leading OCR/import artifacts like 'a ', 'a- ', 'a oe ' from subject names."""
    s = re.sub(r'\s+', ' ', str(name or '').strip())
    if not s:
        return ''
    cleaned = re.sub(r'^(?:a\s+oe\s+|a\s*-\s*|a\s+)', '', s, flags=re.IGNORECASE).strip()
    return cleaned or s


def norm_taxonomy_name(name: str) -> str:
    """Normalize an entity name for uniqueness/deduplication."""
    return re.sub(r'\s+', ' ', str(name or '').strip().lower())


def canon_subject_key(name: str) -> str:
    """Canonical key for subject deduplication (strips stopwords, punctuation, and simple plurals)."""
    s = clean_subject_name(name).lower()
    s = re.sub(r'[&/\-_,.:()]+', ' ', s)
    words = [w for w in s.split() if w and w not in ('and', 'of', 'the', 'for', 'in', 'to', 'a', 'an')]
    out = []
    for w in words:
        if len(w) > 4 and w.endswith('s') and not w.endswith(('ss', 'is', 'us')):
            w = w[:-1]
        out.append(w)
    return ' '.join(out)


def parse_taxonomy_codes(raw) -> List[str]:
    """Parse single, list, or delimited subject/college codes into a unique uppercase list."""
    items = raw if isinstance(raw, (list, tuple, set)) else re.split(r'[,;|/]+', str(raw or ''))
    seen, out = set(), []
    for item in items:
        c = str(item or '').strip().upper()
        if c and c not in seen:
            seen.add(c)
            out.append(c)
    return out


def merge_taxonomy_codes(*values) -> str:
    """Merge multiple code strings/lists into a deduplicated comma-separated string."""
    merged = []
    seen = set()
    for val in values:
        for code in parse_taxonomy_codes(val):
            if code not in seen:
                seen.add(code)
                merged.append(code)
    return ', '.join(merged)


def dedupe_colleges(rows: List[dict]) -> List[dict]:
    """Deduplicate colleges by normalized name and aggregate multiple codes/abbreviations."""
    by_name = {}
    for row in (rows or []):
        if not isinstance(row, dict):
            continue
        name = (row.get('name') or '').strip()
        key = norm_taxonomy_name(name)
        if not key:
            continue
        codes = parse_taxonomy_codes(row.get('college_codes') or row.get('abbreviation') or row.get('short_name'))
        if key not in by_name:
            entry = dict(row)
            entry['name'] = name
            entry['college_codes'] = codes
            joined = ', '.join(codes)
            entry['abbreviation'] = joined or None
            entry['short_name'] = joined or None
            by_name[key] = entry
        else:
            existing = by_name[key]
            existing['college_codes'] = parse_taxonomy_codes(existing.get('college_codes', []) + codes)
            joined = ', '.join(existing['college_codes'])
            existing['abbreviation'] = joined or existing.get('abbreviation')
            existing['short_name'] = joined or existing.get('short_name')
            for cnt_k in ('doc_count', 'document_count', 'waitlist_count'):
                if cnt_k in row or cnt_k in existing:
                    existing[cnt_k] = int(existing.get(cnt_k) or 0) + int(row.get(cnt_k) or 0)
    return list(by_name.values())


def dedupe_departments(rows: List[dict]) -> List[dict]:
    """Filter out degree-only entries and deduplicate departments by normalized name."""
    by_name = {}
    for row in (rows or []):
        if not isinstance(row, dict):
            continue
        name = (row.get('name') or row.get('branch_name') or '').strip()
        if not name or is_degree_only_name(name):
            continue
        key = norm_taxonomy_name(name)
        if key not in by_name:
            entry = dict(row)
            entry['name'] = name
            entry['branch_name'] = name
            if entry.get('id') and not entry.get('branch_id'):
                entry['branch_id'] = entry['id']
            if entry.get('abbreviation') and not entry.get('short_name'):
                entry['short_name'] = entry['abbreviation']
            by_name[key] = entry
    return list(by_name.values())


def clean_subject_title_artifacts(text: str) -> str:
    """Strip accidental TomSelect badge suffixes (e.g. PracticalGHRCE, TheoryGHRCE) from text."""
    if not text:
        return ''
    cleaned = re.sub(r'\)\s*(Practical|Theory)[A-Z0-9_-]*', ')', str(text))
    cleaned = re.sub(r'\s*(Practical|Theory)[A-Z]{2,}\b', '', cleaned)
    return re.sub(r'\s{2,}', ' ', cleaned).strip()


def format_document_title_and_filename(
    subject_name: str = '',
    subject_code: str = '',
    col_abbr: str = '',
    dept_abbr: str = '',
    category: str = 'notes',
    detail: str = '',
    semester: str = '',
    year: str = '',
    custom_title: str = '',
    orig_ext: str = '.pdf',
) -> tuple:
    """Build a clean, non-redundant document title and standardized filename using only the primary code."""
    clean_subj = clean_subject_title_artifacts(subject_name)
    # Strip trailing parenthetical code list if already embedded in subject_name
    clean_subj_base = re.sub(r'\s*\([^)]*\)\s*$', '', clean_subj).strip() or clean_subj
    codes = parse_taxonomy_codes(subject_code)
    primary_code = codes[0] if codes else ''

    cat_map = {
        'notes': 'Notes',
        'papers': 'PYQ',
        'pyq': 'PYQ',
        'paper': 'PYQ',
        'practical': 'Lab Manual',
        'syllabus': 'Syllabus',
        'assisment': 'Assignment',
        'assignment': 'Assignment',
        'question_bank': 'Question Bank',
    }
    cat_label = cat_map.get(str(category or 'notes').lower(), str(category or 'Notes').replace('_', ' ').title())

    clean_custom = clean_subject_title_artifacts(custom_title)
    if clean_custom and clean_custom.lower() != clean_subj_base.lower():
        final_title = clean_custom
    else:
        subj_part = f"{clean_subj_base} ({primary_code})" if (clean_subj_base and primary_code) else (clean_subj_base or primary_code or 'Study Material')
        mid_part = f"{cat_label} ({detail})" if detail else cat_label
        tail_parts = []
        if semester:
            tail_parts.append(f"Sem {semester}")
        if year:
            tail_parts.append(f"({year})")
        tail_part = " ".join(tail_parts)
        final_title = " - ".join([p for p in (subj_part, mid_part, tail_part) if p])

    final_title = final_title.replace('GHRCEG', 'GHRCE').replace('ABA', 'MBA')

    subj_abbr = make_acronym(clean_subj_base) if clean_subj_base else ''
    sem_tag = f"Sem{semester}" if semester else ''
    ext = orig_ext if str(orig_ext or '').startswith('.') else f".{orig_ext or 'pdf'}"
    fn_parts = [p for p in [col_abbr, dept_abbr, subj_abbr, primary_code, cat_label.replace(' ', ''), sem_tag, str(year or '')] if p]
    clean_fn_parts = [re.sub(r'[^a-zA-Z0-9]', '', str(p)) for p in fn_parts]
    clean_fn_parts = [p for p in clean_fn_parts if p]
    filename = ("_".join(clean_fn_parts) if clean_fn_parts else "study_material") + ext
    return final_title, filename


def dedupe_subjects(rows: List[dict]) -> List[dict]:
    """Filter out degree-only entries, deduplicate subjects by name, and merge subject codes."""
    by_name = {}
    for row in (rows or []):
        if not isinstance(row, dict):
            continue
        name = clean_subject_name(row.get('name') or '')
        if not name or is_degree_only_name(name):
            continue
        key = canon_subject_key(name) or norm_taxonomy_name(name)
        codes = parse_taxonomy_codes(row.get('subject_codes') or row.get('subject_code'))
        dept_id = str(row.get('department_id') or '').strip()
        sem_val = row.get('semester')
        sem_items = sem_val if isinstance(sem_val, list) else ([sem_val] if sem_val not in (None, '', 0, '0') else [])
        if key not in by_name:
            entry = dict(row)
            entry['name'] = name
            entry['subject_codes'] = codes
            entry['subject_code'] = ', '.join(codes) if codes else ''
            entry['department_ids'] = [dept_id] if dept_id else []
            entry['semesters'] = list(dict.fromkeys(sem_items))
            by_name[key] = entry
        else:
            existing = by_name[key]
            existing['subject_codes'] = parse_taxonomy_codes(existing.get('subject_codes', []) + codes)
            existing['subject_code'] = ', '.join(existing['subject_codes']) if existing['subject_codes'] else ''
            if dept_id and dept_id not in existing['department_ids']:
                existing['department_ids'].append(dept_id)
            for sv in sem_items:
                if sv not in existing['semesters']:
                    existing['semesters'].append(sv)
    return list(by_name.values())


def get_all_colleges() -> Dict:
    cached = _cache_get('all_colleges')
    if cached is not None and cached:
        return {"success": True, "data": cached}
    client = init_supabase_admin() or init_supabase()
    if not client: return {"success": False, "data": []}
    try:
        response = client.table("colleges").select("*").order("name").execute()
        data = dedupe_colleges(response.data or [])
        if data:
            _cache_set('all_colleges', data)
        return {"success": True, "data": data}
    except Exception as e:
        log.error(f"[Supabase] get_all_colleges error: {e}")
        admin = init_supabase_admin()
        if admin:
            try:
                res2 = admin.table("colleges").select("*").order("name").execute()
                data2 = dedupe_colleges(res2.data or [])
                if data2:
                    _cache_set('all_colleges', data2)
                return {"success": True, "data": data2}
            except Exception as e2:
                log.error(f"[Supabase] admin get_all_colleges error: {e2}")
        return {"success": False, "data": []}

_COLLEGES_COUNTS_CACHE = {}
_COLLEGES_COUNTS_TTL = 300

def get_colleges_with_document_counts() -> Dict:
    """Return colleges with counts for publicly published documents."""
    now_ts = _time.time()
    cached = _COLLEGES_COUNTS_CACHE.get('summary')
    if cached and (now_ts - cached['ts'] < _COLLEGES_COUNTS_TTL):
        return {"success": True, "data": cached['data']}

    colleges_result = get_all_colleges()
    colleges = colleges_result.get('data', []) if colleges_result.get('success') else []
    if not colleges:
        return {"success": colleges_result.get('success', False), "data": []}

    client = init_supabase_admin() or init_supabase()
    if not client:
        return {"success": False, "data": []}

    try:
        counts = {}
        offset = 0
        chunk = 1000
        while True:
            response = client.table('documents') \
                .select('college_id') \
                .eq('status', 'approved') \
                .range(offset, offset + chunk - 1) \
                .execute()
            rows = response.data or []
            for document in rows:
                college_id = document.get('college_id')
                if college_id:
                    counts[college_id] = counts.get(college_id, 0) + 1
            if len(rows) < chunk:
                break
            offset += chunk

        waitlist_counts = {}
        wl_offset = 0
        while True:
            wl_resp = client.table('college_waitlist') \
                .select('college_id') \
                .range(wl_offset, wl_offset + chunk - 1) \
                .execute()
            wl_rows = wl_resp.data or []
            for item in wl_rows:
                cid = item.get('college_id')
                if cid:
                    waitlist_counts[cid] = waitlist_counts.get(cid, 0) + 1
            if len(wl_rows) < chunk:
                break
            wl_offset += chunk

        for college in colleges:
            count = counts.get(college.get('id'), 0)
            college['document_count'] = count
            college['doc_count'] = count
            college['waitlist_count'] = waitlist_counts.get(college.get('id'), 0)
        colleges.sort(key=lambda x: (x.get('doc_count', 0), x.get('waitlist_count', 0)), reverse=True)
        _COLLEGES_COUNTS_CACHE['summary'] = {'data': colleges, 'ts': now_ts}
        return {"success": True, "data": colleges}
    except Exception as e:
        log.error("[Supabase] get_colleges_with_document_counts failed: %s", e)
        return {"success": False, "data": []}

def get_college_by_slug(slug: str) -> Dict:
    client = init_supabase_admin() or init_supabase()
    if not client: return {"success": False}
    try:
        response = client.table("colleges").select("*").execute()
        import re
        def _slug(text):
            return re.sub(r'[^a-z0-9]+', '-', str(text).lower()).strip('-')
        
        target = _slug(slug)
        raw_slug = str(slug).lower().strip()
        
        # Resolve canonical identifiers before aliases. Legacy aliases are not
        # guaranteed to be unique and must never shadow a real abbreviation.
        for c in response.data:
            abbr = (c.get('abbreviation') or '').lower()
            if abbr and (abbr == raw_slug or abbr == target):
                return {"success": True, "data": c}

        for c in response.data:
            # Match full name slug
            name_slug = _slug(c.get('name') or '')
            if name_slug and (name_slug == target or name_slug == raw_slug):
                return {"success": True, "data": c}

        for c in response.data:
            # Match popular_name (e.g. "raisoni" for GHRCE)
            popular = (c.get('popular_name') or '')
            if popular and (_slug(popular) == target or _slug(popular) == raw_slug):
                return {"success": True, "data": c}
            # Match aliases array (e.g. ["raisoni", "gh raisoni"])
            for alias in (c.get('aliases') or []):
                if alias and (_slug(alias) == target or _slug(alias) == raw_slug):
                    return {"success": True, "data": c}
        return {"success": False, "message": "College not found"}
    except Exception as e:
        return {"success": False, "message": str(e)}

def get_college_by_id(college_id: str) -> Dict:
    client = init_supabase()
    if not client: return {"success": False, "data": None}
    try:
        res = client.table("colleges").select("*").eq("id", college_id).execute()
        if res.data:
            c = res.data[0]
            c['short_name'] = c.get('abbreviation')
            return {"success": True, "data": c}
        return {"success": False, "data": None}
    except Exception as e:
        log.error(f"[Supabase] get_college_by_id error: {e}")
        return {"success": False, "data": None, "error": str(e)}

def get_department_by_id(department_id: str) -> Dict:
    client = init_supabase()
    if not client: return {"success": False, "data": None}
    try:
        res = client.table("departments").select("*").eq("id", department_id).execute()
        if res.data:
            return {"success": True, "data": res.data[0]}
        return {"success": False, "data": None}
    except Exception as e:
        log.error(f"[Supabase] get_department_by_id error: {e}")
        return {"success": False, "data": None, "error": str(e)}

def get_colleges_by_brand(brand_slug: str) -> Dict:
    """Return all colleges that share the same popular_name (brand group).
    E.g. brand_slug='raisoni' → [GHRCEN, GHRCEM, GHRCEMNG, ...]
    """
    client = init_supabase()
    if not client: return {"success": False, "data": []}
    try:
        import re
        def _slug(text):
            return re.sub(r'[^a-z0-9]+', '-', str(text).lower()).strip('-')
        
        response = client.table("colleges").select("*").execute()
        normalized_brand_slug = _slug(brand_slug)

        # A canonical abbreviation must win over stale/overlapping aliases.
        # For example, some legacy rows list "ghrce" as an alias even though
        # GHRCE is the canonical abbreviation of another college.
        for college in response.data:
            if _slug(college.get('abbreviation') or '') == normalized_brand_slug:
                return {"success": False, "data": []}

        matches = []
        brand_display = None
        for c in response.data:
            popular = (c.get('popular_name') or '')
            if popular and _slug(popular) == normalized_brand_slug:
                matches.append(c)
                if not brand_display:
                    brand_display = popular
            else:
                # Also check aliases
                for alias in (c.get('aliases') or []):
                    if alias and _slug(alias) == normalized_brand_slug:
                        matches.append(c)
                        break
        
        if not matches:
            return {"success": False, "message": "Brand not found"}
        return {"success": True, "data": matches, "brand_name": brand_display or brand_slug.capitalize()}
    except Exception as e:
        return {"success": False, "data": [], "message": str(e)}

def get_waitlist_count(college_id: str) -> int:
    """Return how many students have joined the waitlist for a college."""
    client = init_supabase()
    if not client: return 0
    try:
        res = client.table('college_waitlist').select('id', count='exact').eq('college_id', college_id).execute()
        return res.count or 0
    except Exception as e:
        log.warning(f"get_waitlist_count failed for college_id={college_id!r}: {e}")
        return 0

def join_college_waitlist(college_id: str, email: str, name: str = '') -> Dict:
    """Add a student to the college waitlist. Returns count after insert."""
    client = init_supabase()
    if not client: return {'success': False, 'message': 'Service unavailable'}
    try:
        client.table('college_waitlist').insert({
            'college_id': college_id,
            'email': email.lower().strip(),
            'name': name.strip() or None
        }).execute()
        count = get_waitlist_count(college_id)
        return {'success': True, 'count': count}
    except Exception as e:
        if 'unique' in str(e).lower() or '23505' in str(e):
            count = get_waitlist_count(college_id)
            return {'success': True, 'already_joined': True, 'count': count}
        return {'success': False, 'message': str(e)}

def get_college_stats(college_id: str) -> Dict:
    cache = None
    c_key = f"college:stats:{college_id}" if college_id else None
    try:
        from cache_manager import get_cache
        cache = get_cache()
        if c_key:
            cached, _ = cache.l1.get(c_key)
            if cached is not None:
                return cached
    except Exception:
        cache = None

    client = init_supabase_admin() or init_supabase()
    if not client: return {"success": False}
    try:
        doc_resp = client.table('documents').select('id', count='exact').eq('college_id', college_id).eq('status', 'approved').execute()
        total_docs = doc_resp.count or 0
        
        total_subs = 0
        try:
            # Subjects are linked to departments, not colleges directly.
            # To get an exact count we'd need to join or fetch departments first.
            # For now, we fetch departments and then sum their subjects.
            depts_resp = client.table('college_departments').select('department_id').eq('college_id', college_id).execute()
            dept_ids = [d['department_id'] for d in (depts_resp.data or [])]
            if dept_ids:
                sub_resp = client.table('subjects').select('id', count='exact').in_('department_id', dept_ids).execute()
                total_subs = sub_resp.count or 0
        except Exception as e:
            log.debug(f"join_college_waitlist: failed to count subjects for dept_ids={dept_ids!r}: {e}")
            pass

        out = {
            "success": True, 
            "data": {
                "total_documents": total_docs,
                "total_subjects": total_subs
            }
        }
        if cache and c_key:
            cache.l1.set(c_key, out, ttl=300)
        return out
    except Exception as e:
        return {"success": False, "message": str(e)}

def get_recent_college_files(college_id: str, limit: int = 5) -> Dict:
    cache = None
    c_key = f"college:recent:{college_id}:{limit}" if college_id else None
    try:
        from cache_manager import get_cache
        cache = get_cache()
        if c_key:
            cached, _ = cache.l1.get(c_key)
            if cached is not None:
                return cached
    except Exception:
        cache = None

    client = init_supabase_admin() or init_supabase()
    if not client: return {"success": False}
    try:
        response = client.table('documents')\
            .select('*, subject:subjects(name, subject_code), uploader:profiles!documents_uploader_id_fkey(full_name, subscription_tier, subscription_expires_at)')\
            .eq('college_id', college_id)\
            .eq('status', 'approved')\
            .order('created_at', desc=True)\
            .limit(limit)\
            .execute()
        items = response.data or []
        attach_ocr_flags(items, client=client)
        out = {"success": True, "data": items}
        if cache and c_key:
            cache.l1.set(c_key, out, ttl=180)
        return out
    except Exception as e:
        return {"success": False, "message": str(e)}

def get_department_by_slug(slug: str, college_id: str = None) -> Dict:
    client = init_supabase_admin() or init_supabase()
    if not client: return {"success": False}
    try:
        if college_id:
            mapping = client.table("college_departments") \
                .select("department_id") \
                .eq("college_id", college_id) \
                .execute()
            department_ids = [row.get("department_id") for row in (mapping.data or []) if row.get("department_id")]
            if not department_ids:
                return {"success": False, "message": "Department not mapped to college"}
            response = client.table("departments").select("*").in_("id", department_ids).execute()
        else:
            response = client.table("departments").select("*").execute()
        import re
        normalized_slug = re.sub(r'[^a-z0-9]+', '-', str(slug).lower()).strip('-')
        collapsed_slug = re.sub(r'[^a-z0-9]+', '', str(slug).lower())
        for c in response.data:
            abbr = (c.get('abbreviation') or '').lower()
            if abbr and (abbr == slug or abbr == normalized_slug or abbr == collapsed_slug):
                return {"success": True, "data": c}
            name_slug = re.sub(r'[^a-z0-9]+', '-', (c.get('name') or '').lower()).strip('-')
            name_collapsed = re.sub(r'[^a-z0-9]+', '', (c.get('name') or '').lower())
            if name_slug == normalized_slug or name_collapsed == collapsed_slug:
                return {"success": True, "data": c}
        return {"success": False, "message": "Department not found"}
    except Exception as e:
        return {"success": False, "message": str(e)}

def get_department_stats(college_id: str, dept_id: str) -> Dict:
    client = init_supabase_admin() or init_supabase()
    if not client: return {"success": False}
    try:
        doc_resp = client.table('documents').select('id', count='exact').eq('college_id', college_id).eq('department_id', dept_id).eq('status', 'approved').execute()
        sub_resp = client.table('subjects').select('id', count='exact').eq('department_id', dept_id).execute()
        total_docs = doc_resp.count or 0
        total_subs = sub_resp.count or 0
        target = total_subs * 5
        completion = 0
        if target > 0:
            completion = min(100, int((total_docs / target) * 100))
            
        return {
            "success": True, 
            "data": {
                "total_documents": total_docs,
                "total_subjects": total_subs,
                "archive_completion": completion
            }
        }
    except Exception as e:
        return {"success": False, "message": str(e)}

def get_recent_department_files(college_id: str, dept_id: str, limit: int = 6) -> Dict:
    client = init_supabase_admin() or init_supabase()
    if not client: return {"success": False}
    try:
        response = client.table('documents')\
            .select('*, subject:subjects(name, subject_code), uploader:profiles!documents_uploader_id_fkey(full_name, subscription_tier, subscription_expires_at)')\
            .eq('college_id', college_id)\
            .eq('department_id', dept_id)\
            .eq('status', 'approved')\
            .order('created_at', desc=True)\
            .limit(limit)\
            .execute()
        return {"success": True, "data": response.data}
    except Exception as e:
        return {"success": False, "message": str(e)}

def get_subjects_by_slug(slug: str) -> Dict:
    cache = None
    c_key = f"subject:slug:{slug}" if slug else None
    try:
        from cache_manager import get_cache
        cache = get_cache()
        if c_key:
            cached, _ = cache.l1.get(c_key)
            if cached is not None:
                return cached
    except Exception:
        cache = None

    client = init_supabase()
    if not client: return {"success": False}
    try:
        response = client.table("subjects").select("*").execute()
        import re
        matching_ids = []
        canonical_name = None
        for s in response.data:
            name_slug = re.sub(r'[^a-z0-9]+', '-', (s.get('name') or '').lower()).strip('-')
            if name_slug == slug:
                matching_ids.append(s.get('id'))
                if not canonical_name:
                    canonical_name = s.get('name')
        if not matching_ids:
            return {"success": False, "message": "Subject not found"}
        out = {"success": True, "data": {"ids": matching_ids, "name": canonical_name}}
        if cache and c_key:
            cache.l1.set(c_key, out, ttl=1800)
        return out
    except Exception as e:
        return {"success": False, "message": str(e)}

def get_subject_stats(subject_ids: list) -> Dict:
    cache = None
    c_key = f"subject:stats:{','.join(sorted(map(str, subject_ids or [])))}" if subject_ids else None
    try:
        from cache_manager import get_cache
        cache = get_cache()
        if c_key:
            cached, _ = cache.l1.get(c_key)
            if cached is not None:
                return cached
    except Exception:
        cache = None

    client = init_supabase()
    if not client: return {"success": False}
    try:
        # Aggregating across multiple IDs using 'in'
        doc_resp = client.table('documents').select('id', count='exact').in_('subject_id', subject_ids).execute()
        out = {
            "success": True, 
            "data": {
                "total_documents": doc_resp.count or 0
            }
        }
        if cache and c_key:
            cache.l1.set(c_key, out, ttl=300)
        return out
    except Exception as e:
        return {"success": False, "message": str(e)}

def get_recent_subject_files(subject_ids: list, limit: int = 10) -> Dict:
    cache = None
    c_key = f"subject:recent:{','.join(sorted(map(str, subject_ids or [])))}:{limit}" if subject_ids else None
    try:
        from cache_manager import get_cache
        cache = get_cache()
        if c_key:
            cached, _ = cache.l1.get(c_key)
            if cached is not None:
                return cached
    except Exception:
        cache = None

    client = init_supabase()
    if not client: return {"success": False}
    try:
        response = client.table('documents')\
            .select('*, college:colleges(name, abbreviation), subject:subjects(name, subject_code, semester), uploader:profiles!documents_uploader_id_fkey(full_name, subscription_tier, subscription_expires_at)')\
            .in_('subject_id', subject_ids)\
            .order('created_at', desc=True)\
            .limit(limit)\
            .execute()
        items = response.data or []
        attach_ocr_flags(items, client=client)
        out = {"success": True, "data": items}
        if cache and c_key:
            cache.l1.set(c_key, out, ttl=180)
        return out
    except Exception as e:
        return {"success": False, "message": str(e)}

def get_document_by_id_rich(doc_id: str) -> Dict:
    client = init_supabase()
    if not client: return {"success": False}

    def _attach_uploader_premium(doc):
        uploader_id = doc.get('uploader_id')
        doc['uploader_is_premium'] = False
        if not uploader_id:
            return doc
        try:
            profile_res = client.table('profiles') \
                .select('subscription_tier, subscription_expires_at') \
                .eq('id', uploader_id).limit(1).execute()
            if profile_res.data:
                from methods.payment_plans import is_user_premium
                doc['uploader_is_premium'] = is_user_premium(profile_res.data[0])[0]
        except Exception as e:
            log.warning("[Supabase] Premium status lookup failed for resource uploader: %s", type(e).__name__)
        return doc

    def _attach_premium_file_access(doc):
        if not doc.get('semester'):
            sems = doc.get('subject_semesters') or (doc.get('subject') or {}).get('semester')
            if isinstance(sems, list) and sems:
                doc['semester'] = sems[0]
            elif sems:
                doc['semester'] = sems
            elif doc.get('ocr_semester'):
                os_val = doc.get('ocr_semester')
                doc['semester'] = os_val[0] if isinstance(os_val, list) and os_val else os_val
        raw_d = doc.get('description')
        if (not doc.get('semester') or not doc.get('unit')) and isinstance(raw_d, str) and raw_d.strip().startswith('{'):
            try:
                d_json = json.loads(raw_d)
                if not doc.get('semester') and d_json.get('semester'):
                    doc['semester'] = d_json['semester']
                if not doc.get('unit') and d_json.get('unit'):
                    doc['unit'] = d_json['unit']
            except Exception:
                pass
        if doc.get('premium_free_access') is None:
            try:
                flag_res = client.table('documents').select(
                    'premium_free_access'
                ).eq('id', doc_id).limit(1).execute()
                doc['premium_free_access'] = bool(
                    flag_res.data and flag_res.data[0].get('premium_free_access')
                )
            except Exception as e:
                doc['premium_free_access'] = False
                log.warning(
                    "[Supabase] Premium file access lookup failed for %s: %s",
                    doc_id,
                    type(e).__name__,
                )
        return _attach_uploader_premium(doc)

    try:
        # Use unified file view (v_files_unified) for complete document + OCR + slot metadata
        response = client.table('v_files_unified')\
            .select('*')\
            .eq('id', doc_id)\
            .single()\
            .execute()
        if response.data:
            doc = response.data
            if 'subject' not in doc:
                doc['subject'] = {'name': doc.get('subject_name'), 'subject_code': doc.get('subject_code'), 'abbreviation': doc.get('subject_abbr')} if doc.get('subject_name') else None
            if 'college' not in doc:
                doc['college'] = {'name': doc.get('college_name'), 'abbreviation': doc.get('college_abbr')} if doc.get('college_name') else None
            if 'department' not in doc:
                doc['department'] = {'name': doc.get('department_name'), 'abbreviation': doc.get('department_abbr')} if doc.get('department_name') else None
            if 'uploader' not in doc:
                doc['uploader'] = {'full_name': doc.get('uploader_name'), 'role': doc.get('uploader_role'), 'rank_title': doc.get('uploader_rank')} if doc.get('uploader_name') else None
            return {"success": True, "data": _attach_premium_file_access(doc)}
    except Exception:
        pass

    try:
        # Fallback to v_documents_catalog
        response = client.table('v_documents_catalog')\
            .select('*')\
            .eq('id', doc_id)\
            .single()\
            .execute()
        if response.data:
            doc = response.data
            if 'subject' not in doc:
                doc['subject'] = {'name': doc.get('subject_name'), 'subject_code': doc.get('subject_code')} if doc.get('subject_name') else None
            if 'college' not in doc:
                doc['college'] = {'name': doc.get('college_name'), 'abbreviation': doc.get('college_abbr')} if doc.get('college_name') else None
            if 'department' not in doc:
                doc['department'] = {'name': doc.get('department_name'), 'abbreviation': doc.get('department_abbr')} if doc.get('department_name') else None
            if 'uploader' not in doc:
                doc['uploader'] = {'full_name': doc.get('uploader_name'), 'role': doc.get('uploader_role'), 'reputation_score': doc.get('uploader_reputation')} if doc.get('uploader_name') else None
            return {"success": True, "data": _attach_premium_file_access(doc)}
    except Exception:
        pass

    try:
        # Fallback to direct table query
        response = client.table('documents')\
            .select('*, college:colleges(name, abbreviation), department:departments(name, abbreviation), subject:subjects(name)')\
            .eq('id', doc_id)\
            .limit(1)\
            .execute()
        if response.data:
            return {"success": True, "data": _attach_premium_file_access(response.data[0])}
    except Exception as e:
        log.warning("[Supabase] Rich document lookup failed for %s: %s", doc_id, e)

    # Unverified/legacy rows may not have all relationship metadata available
    # in PostgREST. The document row itself is sufficient to stream its file.
    try:
        response = client.table('documents')\
            .select('*')\
            .eq('id', doc_id)\
            .limit(1)\
            .execute()
        if response.data:
            return {"success": True, "data": _attach_premium_file_access(response.data[0])}
        return {"success": False, "message": "Document not found"}
    except Exception as e:
        return {"success": False, "message": str(e)}

def get_sitemap_urls() -> Dict:
    """Fetches lightweight data across the entire database to generate SEO slugs for the XML sitemap."""
    client = init_supabase()
    if not client: return {"success": False}
    try:
        # 1. Colleges
        colleges = client.table('colleges').select('id, name, abbreviation, popular_name, created_at').execute().data
        
        # 2. Departments
        depts = client.table('departments').select('id, name, abbreviation, created_at').execute().data or []

        # 3. Subjects
        subjects = client.table('subjects').select('id, name, created_at').execute().data or []

        # 4. Resources
        # We need the relations and fields to evaluate indexability and generate canonical slugs
        docs = client.table('documents')\
            .select('id, college_id, department_id, subject_id, title, description, file_url, status, updated_at, created_at, college:colleges(id, name, abbreviation, popular_name), department:departments(id, name, abbreviation), subject:subjects(id, name)')\
            .eq('status', 'approved')\
            .execute().data or []
            
        return {
            "success": True, 
            "data": {
                "colleges": colleges,
                "departments": depts,
                "subjects": subjects,
                "documents": docs
            }
        }
    except Exception as e:
        return {"success": False, "message": str(e)}

def get_all_branches() -> Dict:
    cached = _cache_get('all_branches')
    if cached is not None and cached:
        return {"success": True, "data": cached}
    client = init_supabase_admin() or init_supabase()
    if not client: return {"success": False, "data": []}
    try:
        response = client.table("departments").select("*").order("name").execute()
        data = dedupe_departments(response.data or [])
        if data:
            _cache_set('all_branches', data)
        return {"success": True, "data": data}
    except Exception as e:
        log.error(f"[Supabase] get_all_branches error: {e}")
        admin = init_supabase_admin()
        if admin:
            try:
                res2 = admin.table("departments").select("*").order("name").execute()
                data2 = dedupe_departments(res2.data or [])
                if data2:
                    _cache_set('all_branches', data2)
                return {"success": True, "data": data2}
            except Exception as e2:
                log.error(f"[Supabase] admin get_all_branches error: {e2}")
        return {"success": False, "data": []}


# ── T8: In-memory cache (colleges / departments / subjects) ──────────────────
import time as _time
_cache: Dict[str, Any] = {}
_CACHE_TTL = 300  # 5 minutes

def _cache_get(key: str):
    entry = _cache.get(key)
    if entry and (_time.time() - entry['ts']) < _CACHE_TTL:
        return entry['val']
    return None

def _cache_set(key: str, val):
    _cache[key] = {'val': val, 'ts': _time.time()}


def get_departments_by_college(college_id: str) -> Dict:
    """Return only departments explicitly mapped to a college."""
    cache_key = f"depts:{college_id}"
    cached = _cache_get(cache_key)
    if cached is not None and cached:
        return {"success": True, "data": cached}

    client = init_supabase_admin() or init_supabase()
    if not client:
        return {"success": False, "data": []}
    try:
        res = client.table("college_departments") \
            .select("department_id, departments(id, name, abbreviation)") \
            .eq("college_id", college_id) \
            .execute()
        data = []
        for row in (res.data or []):
            dept = row.get("departments") or {}
            if dept:
                data.append({
                    "id": dept.get("id"),
                    "name": dept.get("name"),
                    "abbreviation": dept.get("abbreviation"),
                    "slug": re.sub(
                        r'[^a-z0-9]+', '-',
                        str(dept.get("abbreviation") or dept.get("name") or '').lower()
                    ).strip('-'),
                })
        if data:
            _cache_set(cache_key, data)
        return {"success": True, "data": data}
    except Exception as e:
        log.error(f"[Supabase] get_departments_by_college error: {e}")
        return {"success": False, "data": []}


def get_subjects_by_department(department_id: str, semester: int = None) -> Dict:
    """Return subjects for a department. Optionally filter by semester."""
    cache_key = f"subjs:{department_id}:{semester}"
    cached = _cache_get(cache_key)
    if cached is not None:
        return {"success": True, "data": cached}

    client = init_supabase()
    if not client: return {"success": False, "data": []}
    try:
        q = client.table("subjects") \
            .select("id, name, subject_code, semester") \
            .eq("department_id", department_id)
        if semester:
            # Include exact semester match AND subjects with NULL semester (spans all semesters)
            res = q.or_(f"semester.eq.{semester},semester.is.null").order("name").execute()
        else:
            res = q.order("name").execute()
        data = res.data or []
        _cache_set(cache_key, data)
        return {"success": True, "data": data}
    except Exception as e:
        return {"success": False, "data": [], "message": str(e)}


def create_subject_request(user_id: str, college_id: str, department_id: str,
                           subject_name: str, subject_code: str = '',
                           semester: int = None) -> Dict:
    """Insert a pending_subject_requests row. Duplicate protection via DB index."""
    client = init_supabase()
    if not client: return {"success": False, "message": "No client"}
    try:
        res = client.table("pending_subject_requests").insert({
            "user_id": user_id,
            "college_id": college_id or None,
            "department_id": department_id or None,
            "subject_name": subject_name,
            "subject_code": subject_code or None,
            "semester": semester or None,
            "status": "pending"
        }).execute()
        if res.data:
            return {"success": True, "data": res.data[0]}
        return {"success": False, "message": "Insert returned no data"}
    except Exception as e:
        # Unique constraint violation = duplicate pending request
        if 'unique' in str(e).lower() or '23505' in str(e):
            return {"success": False, "message": "A pending request for this subject already exists", "duplicate": True}
        return {"success": False, "message": str(e)}


def get_onboarding_status(user_id: str) -> Dict:
    """Read welcome_seen from profiles table (lightweight, no extra table)."""
    client = init_supabase()
    if not client: return {"success": False, "data": None}
    try:
        res = client.table("profiles").select("welcome_seen, last_donation_popup_at").eq("id", user_id).execute()
        if res.data:
            return {"success": True, "data": res.data[0]}
        return {"success": True, "data": {"welcome_seen": False}}
    except Exception as e:
        return {"success": False, "data": None, "message": str(e)}


def mark_welcome_seen(user_id: str) -> Dict:
    client = init_supabase()
    if not client: return {"success": False}
    try:
        client.table("profiles").update({"welcome_seen": True}).eq("id", user_id).execute()
        return {"success": True}
    except Exception as e:
        return {"success": False, "message": str(e)}


def track_user_event(user_id: str, event_type: str, metadata: dict = None) -> None:
    """Fire-and-forget. Only tracks UPLOAD, DOWNLOAD, SUBJECT_REQUEST."""
    _ALLOWED = {'UPLOAD', 'DOWNLOAD', 'SUBJECT_REQUEST'}
    if event_type not in _ALLOWED:
        return  # silently ignore non-tracked types
    try:
        client = init_supabase()
        if not client: return
        client.table("user_events").insert({
            "user_id": user_id or None,
            "event_type": event_type,
            "metadata": metadata or {}
        }).execute()
    except Exception as e:
        log.debug(f"track_user_event: non-blocking insert failed: {e}")
        pass  # Non-blocking; never raise

def make_acronym(text: str) -> str:
    """Generates an uppercase abbreviation/acronym from an entity name."""
    if not text:
        return ''
    m = re.search(r'\(([^)]+)\)', str(text))
    if m:
        inside = m.group(1).strip()
        if re.match(r'^[a-zA-Z0-9&.\-_]{2,8}$', inside):
            return re.sub(r'[^a-zA-Z0-9]', '', inside).upper()
    clean_text = re.sub(r'\([^)]*\)', '', str(text)).strip()
    stop_words = {'and', 'of', 'the', 'in', 'for', 'to', 'with', 'on', 'at', '&'}
    words = [w for w in re.split(r'[\s_\-]+', clean_text) if w and w.lower() not in stop_words]
    if len(words) == 1:
        clean = re.sub(r'[^a-zA-Z0-9]', '', words[0])
        return clean.upper() if len(clean) <= 6 else clean[:6].upper()
    acr = "".join([re.sub(r'[^a-zA-Z0-9]', '', w)[:1] for w in words])
    return acr.upper() if len(acr) >= 2 else re.sub(r'[^a-zA-Z0-9]', '', clean_text)[:6].upper()

def save_file_record(
    user_id: str, user_email: str, file_name: str, file_url: str,
    file_type: str, file_size: int, cloudinary_public_id: str,
    subject_name: str, document_type: str, year: str = '',
    college_id=None, branch_id=None, subject_code: str = '',
    semesters: list = None, title: str = '', description: str = '',
    subject_id: str = None, semester: int = None, exam_type: str = '', file_hash: str = None, program: str = 'b.tech',
    session: str = '', material_date: str = '', units: list = None,
    author: str = '', practical_kind: str = '', experiments: str = ''
) -> Dict:
    client = init_supabase()
    if not client: return {'success': False, 'message': 'No client'}
    try:
        c_id = college_id if validate_uuid(college_id) else None
        d_id = branch_id if validate_uuid(branch_id) else None
        u_id = user_id if validate_uuid(user_id) else None

        # If u_id is not a valid UUID, try to look it up using user_email
        if not u_id and user_email:
            p_res = client.table('profiles').select('id').eq('email', user_email).execute()
            if p_res.data:
                u_id = p_res.data[0]['id']
                logging.info(f"[Supabase] Resolved uploader_id from email: {u_id}")
        
        # Ensure that if we have a u_id, the profile exists safely
        if u_id:
            p_check = client.table('profiles').select('id').eq('id', u_id).execute()
            if not p_check.data:
                logging.info(f"[Supabase] Profile for {u_id} not found, creating base profile.")
                try:
                    # Provide default full_name if user_email is available, else generic name
                    name_part = user_email.split('@')[0] if user_email else 'Unknown User'
                    email_part = user_email if user_email else 'unknown@example.com'
                    client.table('profiles').insert({
                        'id': u_id,
                        'email': email_part,
                        'full_name': name_part,
                        'role': 'student'
                    }).execute()
                    logging.info(f"[Supabase] Base profile created successfully.")
                except Exception as p_err:
                    logging.error(f"[Supabase] Failed to create base profile: {p_err}")

        # Resolve subject_id — prefer direct UUID from cascade dropdown
        sub_id = subject_id if validate_uuid(subject_id) else None

        # Fallback: lookup by code (case-insensitive), subject_aliases, or name
        if not sub_id and subject_code:
            clean_code = subject_code.strip()
            sub_res = client.table("subjects").select("id").ilike("subject_code", clean_code).limit(1).execute()
            if sub_res.data:
                sub_id = sub_res.data[0]['id']
            else:
                alias_res = client.table("subject_aliases").select("subject_id").ilike("alias", clean_code).limit(1).execute()
                if alias_res.data:
                    sub_id = alias_res.data[0]['subject_id']

        if not sub_id and subject_name:
            sub_res = client.table("subjects").select("id").ilike("name", f"%{subject_name.strip()}%").limit(1).execute()
            if sub_res.data:
                sub_id = sub_res.data[0]['id']

        # Abbreviation standardization for College, Department, Subject, and Subject Code
        col_abbr = ''
        dept_abbr = ''
        subj_abbr = ''
        resolved_code = (subject_code or '').strip().upper()

        # Only resolve acronyms from database if title is not already pre-formatted
        needs_acronym_lookup = not title or title.strip().lower() == (subject_name or '').strip().lower()
        if needs_acronym_lookup:
            if c_id:
                try:
                    c_data = client.table('colleges').select('name, abbreviation').eq('id', c_id).limit(1).execute()
                    if c_data.data:
                        col_abbr = (c_data.data[0].get('abbreviation') or make_acronym(c_data.data[0].get('name') or '')).strip().upper()
                except Exception:
                    pass

            if d_id:
                try:
                    d_data = client.table('departments').select('name, abbreviation').eq('id', d_id).limit(1).execute()
                    if d_data.data:
                        dept_abbr = (d_data.data[0].get('abbreviation') or make_acronym(d_data.data[0].get('name') or '')).strip().upper()
                except Exception:
                    pass

            if sub_id:
                try:
                    s_data = client.table('subjects').select('name, subject_code').eq('id', sub_id).limit(1).execute()
                    if s_data.data:
                        if not resolved_code:
                            resolved_code = (s_data.data[0].get('subject_code') or '').strip().upper()
                        if not subj_abbr:
                            subj_abbr = make_acronym(s_data.data[0].get('name') or subject_name or '')
                except Exception:
                    pass

            if not subj_abbr and subject_name:
                subj_abbr = make_acronym(subject_name)

        if c_id and (not col_abbr or col_abbr == 'GHRCEG'):
            try:
                c_data = client.table('colleges').select('name, abbreviation').eq('id', c_id).limit(1).execute()
                if c_data.data:
                    col_abbr = (c_data.data[0].get('abbreviation') or make_acronym(c_data.data[0].get('name') or '')).strip().upper()
            except Exception:
                pass

        if program and str(program).lower() != 'b.tech':
            prog_clean = re.sub(r'[^a-zA-Z0-9]', '', str(program)).upper()
            if not dept_abbr or dept_abbr in ('ALL', 'ABA', 'ALLBRANCHES'):
                dept_abbr = prog_clean

        # Fix known corrupted acronym artifacts
        if col_abbr == 'GHRCEG':
            col_abbr = 'GHRCE'
        if dept_abbr == 'ABA' and program and str(program).lower() == 'mba':
            dept_abbr = 'MBA'

        # Standardize Title: CollegeAbbr - DeptAbbr - SubjAbbr (SubjectCode) - Details
        prefix_tags = [p for p in [col_abbr, dept_abbr, subj_abbr] if p]
        header = " - ".join(prefix_tags)
        if resolved_code and resolved_code not in header:
            header = f"{header} ({resolved_code})" if header else resolved_code

        final_title = (title or file_name or '').strip()
        if header:
            if not final_title or final_title.lower() == (subject_name or '').lower():
                details = [p for p in [(document_type or 'notes').replace('_', ' ').title(), str(year) if year else ''] if p]
                final_title = f"{header} - {' · '.join(details)}" if details else header
            elif not final_title.startswith(col_abbr) and not final_title.startswith(header) and header not in final_title:
                final_title = f"{header} - {final_title}"

        if final_title:
            final_title = re.sub(r'\bGHRCEG\b', 'GHRCE', final_title)
            if program and str(program).lower() == 'mba':
                final_title = re.sub(r'\bABA\b', 'MBA', final_title)

        # Standardize File Name: CollegeAbbr_DeptAbbr_SubjAbbr_SubjCode_Exam_Category_Year.ext
        file_ext = file_name.rsplit('.', 1)[-1].lower() if '.' in file_name else (file_type or 'pdf')
        fn_components = [p for p in [col_abbr, dept_abbr, subj_abbr, resolved_code, exam_type.upper() if exam_type else '', (document_type or 'notes').capitalize(), str(year) if year else ''] if p]
        if fn_components and not any(file_name.upper().startswith(p) for p in [col_abbr, dept_abbr, subj_abbr] if p):
            final_file_name = "_".join(re.sub(r'[^a-zA-Z0-9]', '', c) for c in fn_components) + f".{file_ext}"
        else:
            final_file_name = file_name

        if final_file_name:
            final_file_name = re.sub(r'\bGHRCEG\b', 'GHRCE', final_file_name)
            if program and str(program).lower() == 'mba':
                final_file_name = re.sub(r'\bABA\b', 'MBA', final_file_name)

        units_clean = sorted({int(u) for u in (units or []) if str(u).isdigit() and 1 <= int(u) <= 5})

        # Construct / enrich description JSON (same storage pattern as semester/year)
        desc_obj = {}
        if description and description.strip().startswith('{'):
            try:
                parsed = json.loads(description.strip())
                if isinstance(parsed, dict):
                    desc_obj = parsed
            except Exception:
                pass
        elif description:
            desc_obj = {"text_description": description}

        desc_obj.setdefault("subject", subject_name)
        desc_obj.setdefault("year", year)
        desc_obj.setdefault("subject_code", resolved_code or subject_code)
        desc_obj.setdefault("semesters", semesters or [])
        desc_obj.setdefault("semester", semester)
        desc_obj.setdefault("original_filename", final_file_name)
        desc_obj.setdefault("abbreviations", {
            "college": col_abbr,
            "department": dept_abbr,
            "subject": subj_abbr,
            "subject_code": resolved_code
        })

        if semester is not None:
            desc_obj["semester"] = semester
        if session:
            desc_obj["session"] = str(session).strip()
        if material_date:
            desc_obj["material_date"] = str(material_date).strip()
        if units_clean:
            desc_obj["units"] = units_clean
        if author:
            desc_obj["author"] = str(author).strip()
        if practical_kind:
            desc_obj["practical_kind"] = str(practical_kind).strip()
        if experiments:
            desc_obj["experiments"] = str(experiments).strip()
        description = json.dumps(desc_obj)

        # Keep the search index useful even when a database trigger is delayed
        # or unavailable. This includes the same academic fields used in the
        # standardized filename and title.
        search_text = ' '.join(str(value) for value in (
            final_title, final_file_name, subject_name, resolved_code,
            exam_type, session, author, practical_kind, experiments,
            ' '.join(f'U{u}' for u in units_clean),
            document_type, year, description
        ) if value).strip()
        
        # Extract structured pricing for Phase 2 columns
        is_paid = False
        price = 0.0
        seller_id = u_id
        coupon_code = None
        coupon_discount = 0

        if description and description.strip().startswith('{'):
            try:
                _parsed = json.loads(description.strip())
                _p = _parsed.get('pricing', {})
                if _p and _p.get('is_paid'):
                    is_paid = True
                    price = float(_p.get('price', 0))
                    coupon_code = _p.get('coupon_code')
                    coupon_discount = int(_p.get('coupon_discount', 0))
            except Exception:
                pass

        storage_provider = 'cloudinary' if cloudinary_public_id else 'firebase'

        _cat_raw = (document_type or 'notes').strip().lower()
        if _cat_raw in ('pyq', 'paper', 'papers'):
            _cat_norm = 'papers'
        elif _cat_raw.startswith('syllabus'):
            _cat_norm = 'syllabus'
        elif _cat_raw in ('assisment', 'assessment'):
            _cat_norm = 'assessment'
        else:
            _cat_norm = _cat_raw or 'notes'

        _et_up = (exam_type or '').strip().upper()
        if _et_up in ('CAE1', 'CAE-1', 'UNIT TEST', 'MID SEM', 'MSE1', 'MSE-1'):
            _exam_slot = 'MSE1'
        elif _et_up in ('CAE2', 'CAE-2', 'MSE2', 'MSE-2'):
            _exam_slot = 'MSE2'
        elif _et_up in ('ESE', 'END-SEM (ESE)', 'END SEMESTER', 'END', 'END-SEM'):
            _exam_slot = 'ESE'
        elif _et_up in ('VACATION EXAMINATION', 'VACATION / SUMMER TERM EXAMINATION', 'REEXAM', 'RE-EXAM'):
            _exam_slot = 'REEXAM'
        else:
            _exam_slot = None

        data = {
            'uploader_id': u_id,
            'college_id': c_id,
            'department_id': d_id,
            'subject_id': sub_id,
            'title': final_title or title or file_name,
            'document_category': _cat_norm,
            'description': description,
            'file_url': file_url,
            'storage_provider': storage_provider,
            'provider_public_id': cloudinary_public_id,
            'file_type': 'image' if (
                any((final_file_name or file_name or '').lower().endswith(ext) for ext in ('.png', '.jpg', '.jpeg', '.webp', '.gif', '.svg', '.bmp'))
                or file_type == 'image'
                or '/image/upload/' in str(file_url or '').lower()
            ) else ('pdf' if (
                (final_file_name or file_name or '').lower().endswith('.pdf')
                or str(cloudinary_public_id or '').lower().endswith('.txt')
                or file_type == 'pdf'
                or '/raw/upload/' in str(file_url or '').lower()
            ) else (file_type or 'pdf')),
            'file_size_bytes': file_size,
            'search_text': search_text,
            'status': 'pending',  # All new uploads start as pending
            'exam_type': _exam_slot or (exam_type or None),
            'academic_year': str(year).strip() if year else None,
            'search_year': int(year) if (year and str(year).strip().isdigit()) else None,
            'file_hash': file_hash,
            'program': program,
            'is_paid': is_paid,
            'price': price,
            'seller_id': seller_id if is_paid else None,
            'coupon_code': coupon_code,
            'coupon_discount': coupon_discount
        }

        # A legacy/bulk upload can already have a document row for this URL
        # without the academic metadata.  Complete that row instead of trying
        # to insert a duplicate URL.  A complete row is already in the
        # verification/published workflow and must not be relabeled.
        existing_by_url = client.table('documents') \
            .select('id, college_id, department_id, subject_id, title, document_category') \
            .eq('file_url', file_url) \
            .limit(1) \
            .execute()
        if existing_by_url.data:
            existing = existing_by_url.data[0]
            is_labeled = all(existing.get(field) for field in (
                'college_id', 'department_id', 'subject_id', 'title', 'document_category'
            ))
            if is_labeled:
                logging.info("[Supabase] Duplicate document registration prevented")
                return {
                    'success': False,
                    'message': 'File is already labeled and registered in the system.',
                    'conflict': True,
                    'data': existing
                }

            update_res = client.table('documents').update(data).eq('id', existing['id']).execute()
            if update_res.data:
                invalidate_files_cache()
                try:
                    from methods.search_api import invalidate_search_cache
                    invalidate_search_cache()
                except Exception as search_cache_err:
                    logging.debug(f"[Supabase] Search cache invalidation skipped: {search_cache_err}")
                try:
                    from methods.event_queue import emit_event
                    emit_event('document.updated', {
                        'file_id': existing['id'],
                        'title': data.get('title', ''),
                        'subject_id': sub_id,
                        'college_id': c_id,
                        'department_id': d_id,
                        'semester': semester,
                    }, idempotency_key=f"doc.updated:{existing['id']}:{data.get('updated_at', '')}", client=client)
                except Exception:
                    pass
                logging.info(f"[Supabase] Completed metadata for existing document: {existing['id']}")
                return {'success': True, 'message': 'Existing file metadata updated', 'data': update_res.data[0]}
            return {'success': False, 'message': 'Failed to update existing file record'}
        # Duplicate protection for the same physical provider asset, even if
        # its URL changed after a Cloudinary transformation or delivery update.
        if cloudinary_public_id:
            dup_check = client.table('documents').select('id').eq('storage_provider', storage_provider).eq('provider_public_id', cloudinary_public_id).execute()
            if dup_check.data:
                logging.info(f"[Supabase] Duplicate registration prevented for {storage_provider} ID: {cloudinary_public_id}")
                return {'success': False, 'message': 'File is already labeled and registered in the system.', 'conflict': True, 'data': dup_check.data[0]}
        
        logging.info(f"[Supabase] Inserting document: {data.get('title')}")
        try:
            res = client.table('documents').insert(data).execute()
        except Exception as ins_err:
            if 'academic_year' in str(ins_err):
                fallback_data = {k: v for k, v in data.items() if k != 'academic_year'}
                res = client.table('documents').insert(fallback_data).execute()
            else:
                raise
        
        if res.data:
            doc_id = res.data[0].get('id')
            logging.info("[Supabase] Document record saved")
            
            # --- Event-Driven Search Indexing & Upload Notification ---
            try:
                from methods.event_queue import emit_event
                emit_event('document.created', {
                    'file_id': doc_id,
                    'source': 'uploads',
                    'subject_id': sub_id,
                    'college_id': c_id,
                    'department_id': d_id,
                    'semester': semester,
                    'normalized_title': _normalize(search_text) if '_normalize' in globals() else search_text.lower(),
                }, idempotency_key=f"doc.created:{doc_id}", client=client)
                if u_id:
                    emit_event('upload.completed', {
                        'file_id': doc_id,
                        'user_id': u_id,
                        'user_email': user_email,
                        'file_name': data.get('title', ''),
                        'doc_type': data.get('document_category', 'File'),
                    }, idempotency_key=f"upload.completed:{doc_id}", client=client)
            except Exception as search_q_err:
                logging.error(
                    "[Supabase] Could not emit document events (error_type=%s)",
                    type(search_q_err).__name__,
                )
            try:
                from methods.search_api import invalidate_search_cache
                invalidate_search_cache()
            except Exception as search_cache_err:
                logging.debug(f"[Supabase] Search cache invalidation skipped: {search_cache_err}")
            # -------------------------------------------------------------
            
            # Phase 15: Gamification / Dopamine Loop
            xp_data = {}
            if u_id:
                # Anti-abuse: duplicate uploads (same file_hash already published
                # by anyone) earn no publish points.
                is_duplicate = False
                if file_hash:
                    try:
                        dup_res = client.table('documents').select('id').eq('file_hash', file_hash).limit(2).execute()
                        # More than one row means: this new doc + an earlier identical one
                        is_duplicate = len(dup_res.data or []) > 1
                        if is_duplicate:
                            logging.info(f"[SCORING] duplicate upload detected (hash={file_hash[:12]}…), publish XP withheld for {u_id}")
                    except Exception as dup_err:
                        logging.warning(f"[SCORING] duplicate check failed (awarding XP): {dup_err}")

                desc = f"Uploaded {document_type} for {subject_name or 'subject'}"
                if is_duplicate:
                    xp_result = {'success': True, 'scored': False, 'reason': 'duplicate upload'}
                else:
                    xp_result = award_contribution_xp(u_id, 'upload_document', doc_id, 'document', desc, base_xp=25)
                if xp_result.get('success') and xp_result.get('xp_gained') is not None:
                    xp_data = {
                        'xp_gained': xp_result['xp_gained'],
                        'new_score': xp_result['new_score'],
                        'new_rank': xp_result['new_rank']
                    }
            
            res_data = res.data[0]
            res_data.update(xp_data)
            invalidate_files_cache()
            return {'success': True, 'message': 'Saved successfully', 'data': res_data}
        
        logging.error(f"[Supabase] Failed to save document record. Response empty.")
        return {'success': False, 'message': 'Failed to save record to database'}
        
    except Exception as e:
        traceback.print_exc()
        logging.error(f"[Supabase] Error saving file record: {e}")
        return {'success': False, 'message': str(e)}

def verify_hierarchy(college_id: str, branch_id: str, subject_id: str) -> bool:
    """Allow any college, branch, and unique subject combination without cross-branch/college restrictions."""
    client = init_supabase() or init_supabase_admin()
    if not client:
        return False
    return True

def _extract_location_keys(val) -> set:
    if not val:
        return set()
    s = str(val).strip()
    keys = {s, s.lower()}
    s_clean = re.sub(r'^https?://[^/]+/', '', s)
    keys.add(s_clean)
    keys.add(s_clean.lower())
    s_clean2 = re.sub(r'^(?:raw/|image/)?upload/(?:v\d+/)?', '', s_clean)
    keys.add(s_clean2)
    keys.add(s_clean2.lower())
    s_noext = re.sub(r'\.[a-zA-Z0-9]+$', '', s_clean2)
    keys.add(s_noext)
    keys.add(s_noext.lower())
    return {k for k in keys if k}

def get_pending_storage_assets() -> list:
    """Fetch files present in cloud storage that have no entry connected to their location in documents."""
    client = init_supabase()
    if not client: return []
    try:
        # 1. Fetch all registered document locations across all pages
        doc_location_keys = set()
        page = 0
        batch_limit = 1000
        while True:
            docs_res = client.table('documents').select('provider_public_id, file_url').range(page * batch_limit, (page + 1) * batch_limit - 1).execute()
            rows = docs_res.data or []
            for doc in rows:
                doc_location_keys.update(_extract_location_keys(doc.get('file_url')))
                doc_location_keys.update(_extract_location_keys(doc.get('provider_public_id')))
            if len(rows) < batch_limit:
                break
            page += 1

        # 2. Fetch storage assets marked PENDING across all pages
        pending = []
        page = 0
        while True:
            res = client.table('storage_assets').select('*').eq('status', 'PENDING').range(page * batch_limit, (page + 1) * batch_limit - 1).execute()
            rows = res.data or []
            pending.extend(rows)
            if len(rows) < batch_limit:
                break
            page += 1

        # 2b. Auto-seed fallback: if storage_assets table has 0 assets, sync once from Cloudinary
        if not pending:
            cnt_check = client.table('storage_assets').select('id', count='exact').limit(1).execute()
            if (cnt_check.count or 0) == 0:
                try:
                    from methods.storage_providers import CloudinaryProvider
                    CloudinaryProvider().sync()
                    res = client.table('storage_assets').select('*').eq('status', 'PENDING').range(0, batch_limit - 1).execute()
                    pending = res.data or []
                except Exception as sync_e:
                    logging.warning(f"[get_pending_storage_assets] Auto seed error: {sync_e}")

        truly_pending = []
        already_labeled_ids = []

        for asset in pending:
            asset_keys = set()
            asset_keys.update(_extract_location_keys(asset.get('public_url')))
            asset_keys.update(_extract_location_keys(asset.get('provider_public_id')))
            asset_keys.update(_extract_location_keys(asset.get('filename')))

            if asset_keys.intersection(doc_location_keys):
                already_labeled_ids.append(asset.get('id'))
            else:
                truly_pending.append(asset)

        # 3. Auto-reconcile in background: update already registered storage assets to LABELED
        if already_labeled_ids:
            try:
                for i in range(0, len(already_labeled_ids), 100):
                    batch_ids = already_labeled_ids[i:i + 100]
                    client.table('storage_assets').update({'status': 'LABELED'}).in_('id', batch_ids).execute()
            except Exception as up_err:
                logging.warning(f"[get_pending_storage_assets] Auto-reconcile error: {up_err}")

        return truly_pending
    except Exception as e:
        logging.error(f"[Supabase] Error fetching pending assets: {e}")
        return []

def mark_storage_asset_labeled(provider: str, provider_public_id: str, filename: str = None, url: str = None) -> bool:
    """Mark an asset as LABELED in the storage_assets table."""
    client = init_supabase()
    if not client: return False
    try:
        updated = False
        if provider and provider_public_id:
            res = client.table('storage_assets').update({'status': 'LABELED'}).eq('provider', provider).eq('provider_public_id', provider_public_id).execute()
            if res.data and len(res.data) > 0:
                updated = True
            if not updated and '.' in provider_public_id:
                no_ext = provider_public_id.rsplit('.', 1)[0]
                res = client.table('storage_assets').update({'status': 'LABELED'}).eq('provider', provider).eq('provider_public_id', no_ext).execute()
                if res.data and len(res.data) > 0:
                    updated = True
        if not updated and filename:
            res = client.table('storage_assets').update({'status': 'LABELED'}).eq('filename', filename).execute()
            if res.data and len(res.data) > 0:
                updated = True
        if not updated and url:
            res = client.table('storage_assets').update({'status': 'LABELED'}).eq('public_url', url).execute()
            if res.data and len(res.data) > 0:
                updated = True
            if not updated:
                clean_name = url.split('/')[-1].split('?')[0]
                if clean_name:
                    client.table('storage_assets').update({'status': 'LABELED'}).eq('filename', clean_name).execute()
        return True
    except Exception as e:
        logging.error(f"[Supabase] Error updating asset status: {e}")
        return False

def log_label_audit(user_id: str, document_id: str, action: str, details: dict) -> bool:
    """Log an audit entry for labeling actions with validated UUID."""
    client = init_supabase()
    if not client: return False
    try:
        resolved_uid = user_id if validate_uuid(user_id) else None
        if not resolved_uid and user_id:
            try:
                p_res = client.table('profiles').select('id').eq('email', user_id).limit(1).execute()
                if p_res.data and validate_uuid(p_res.data[0].get('id')):
                    resolved_uid = p_res.data[0]['id']
            except Exception:
                pass
        if not resolved_uid:
            logging.warning("[Supabase] Label audit skipped because user identity was invalid")
            return False

        client.table('label_audit_logs').insert({
            'user_id': resolved_uid,
            'document_id': document_id,
            'action': action,
            'details': json.dumps(details)
        }).execute()
        return True
    except Exception as e:
        logging.error(f"[Supabase] Error logging audit: {e}")
        return False

def _doc_to_json(doc: dict, current_user_id: str = None) -> dict:
    title = doc.get('title', 'Untitled')
    url = doc.get('file_url', '')
    raw_cat = str(doc.get('document_category') or '').strip().lower()
    title_lower = (title or '').lower()
    search_text = f"{raw_cat} {title_lower}"

    if any(k in search_text for k in ['pyq', 'paper', 'papers', 'exam', 'ese', 'mse', 'endsem', 'midsem', 'sessional', 'prelim', 'unit test']):
        doc_type = 'PYQ'
    elif any(k in search_text for k in ['question', 'qb', 'qbank', 'imp questions', 'imp_questions']):
        doc_type = 'Question Bank'
    elif any(k in search_text for k in ['practical', 'practicals', 'lab', 'experiment', 'manual', 'viva']):
        doc_type = 'Practical'
    elif any(k in search_text for k in ['syllab', 'curriculum']):
        doc_type = 'Syllabus'
    elif any(k in search_text for k in ['assignment', 'assisment', 'submission']):
        doc_type = 'Assignment'
    elif raw_cat in ['notes', 'note'] or 'note' in title_lower:
        doc_type = 'Notes'
    elif raw_cat and raw_cat not in ('other', 'none', 'null'):
        doc_type = raw_cat.capitalize()
    else:
        doc_type = 'Notes'
    
    prof = doc.get('profiles') or doc.get('profiles!documents_uploader_id_fkey') or {}
    author = prof.get('full_name') or (prof.get('email') and prof.get('email').split('@')[0]) or ''
    if not author or author.lower() in ('unknown', 'none', 'null'):
        author = 'Student Contributor'
    author_email = prof.get('email') or ''
    
    subj_data = doc.get('subjects') or doc.get('subjects!documents_subject_id_fkey') or {}
    subject = subj_data.get('name') or 'General'
    subject_code = subj_data.get('subject_code') or ''
    if doc_type != 'Practical' and subject.lower().endswith(' lab') and 'lab' not in title_lower:
        subject = subject[:-4].strip()
    # Prefer clean Subject name over raw upload filename
    display_title = subject if (subject and subject not in ('General', 'Other', 'General Engineering', 'Uncategorized')) else title
    
    coll_data = doc.get('colleges') or doc.get('colleges!documents_college_id_fkey') or {}
    college_name = coll_data.get('name') or coll_data.get('abbreviation') or ''
    
    year = ''
    
    desc_str = doc.get('description') or '{}'
    pricing = {}
    try:
        if desc_str.startswith('{'):
            desc = json.loads(desc_str)
            if not subj_data: subject = desc.get('subject', subject)
            year = desc.get('year', '')
            if isinstance(desc.get('pricing'), dict):
                pricing = desc['pricing']
        else:
            if 'Year:' in desc_str:
                year = desc_str.split('Year:')[1].split('|')[0].strip()
    except Exception as e:
        log.debug(f'_doc_to_json: failed to parse description: {e}')

    from data.pricing import extract_document_pricing
    pricing = extract_document_pricing(doc)
    is_paid = bool(pricing.get('is_paid')) and float(pricing.get('price', 0) or 0) > 0
    price_val = float(pricing.get('price', 0) or 0) if is_paid else 0.0

    file_path = f"Documents/{author}/{doc_type}/{year}/{subject}/{title}"
    
    # Check interaction status if current_user_id is provided
    is_liked = False
    is_bookmarked = False
    if current_user_id:
        if isinstance(doc.get('document_votes'), list):
            is_liked = any(str(v.get('user_id')) == str(current_user_id) for v in doc['document_votes'])
        if isinstance(doc.get('bookmarks'), list):
            is_bookmarked = any(str(b.get('user_id')) == str(current_user_id) for b in doc['bookmarks'])
    
    return {
        'id': doc.get('id', ''),
        'record_id': doc.get('id', ''),
        'document_id': doc.get('id', ''),
        'title': display_title,
        'file-name': display_title,
        'file_name': display_title,
        'raw_title': title,
        'file-type': doc.get('file_type', 'pdf'),
        'file_type': doc.get('file_type', 'pdf'),
        'file-path': file_path,
        'type': doc_type,
        'category': doc_type.lower(),
        'document_category': doc.get('document_category') or doc_type.lower(),
        'subject': subject,
        'subject_name': subject,
        'subject_code': subject_code,
        'year': str(year),
        'author': author,
        'uploader_name': author,
        'author_email': author_email,
        'profiles': prof,
        'uploader': prof,
        'date': doc.get('created_at', '')[:10] if doc.get('created_at') else '',
        'created_at': doc.get('created_at', ''),
        'size': format_file_size(doc.get('file_size_bytes') or 0),
        'cloudinary_id': doc.get('provider_public_id', ''),
        'source': doc.get('storage_provider', 'unknown'),
        'verified': doc.get('status') == 'approved',
        'view_count': doc.get('view_count', 0),
        'like_count': doc.get('like_count', 0),
        'comment_count': len(doc.get('document_comments') or []) if 'document_comments' in doc else doc.get('comment_count', 0),
        'bookmark_count': doc.get('bookmark_count', 0),
        'is_liked': is_liked,
        'is_bookmarked': is_bookmarked,
        'college': college_name or 'Other',
        'college_name': college_name or 'Other',
        'is_paid': is_paid,
        'price': price_val,
        'price_inr': price_val,
        'has_solution': bool(extract_solution_markdown(doc)),
        'uploader_id': str(doc.get('uploader_id') or '')
    }

_catalog_lock = threading.Lock()


def get_all_files_merged(include_file_records=True, current_user_id=None) -> Dict:
    """Cached catalogue. When the cache expires only one request rebuilds it; the rest wait."""
    cached = _cache_get('all_files:shared')
    if cached is not None:
        return {'success': True, 'data': cached, 'count': len(cached)}
    with _catalog_lock:
        return _load_all_files_merged(include_file_records, current_user_id)


def _load_all_files_merged(include_file_records=True, current_user_id=None) -> Dict:
    # Use shared cache for document records across users (180s TTL)
    _FILES_CACHE_TTL = 180  # 3 minutes
    cache_key = 'all_files:shared'
    cached = _cache_get(cache_key)
    if cached is not None:
        return {'success': True, 'data': cached, 'count': len(cached)}
    client = init_supabase()
    if not client: return {'success': False, 'data': [], 'count': 0}
    try:
        # Relationship embeds are useful for display, but a missing/stale
        # foreign-key relationship in PostgREST must not take down the entire
        # catalogue. Retry with progressively simpler projections.
        projections = (
            'id, title, document_category, file_type, storage_provider, file_url, view_count, status, '
            'college_id, subject_id, department_id, exam_type, created_at, updated_at, bookmark_count, uploader_id, is_paid, price, solution_markdown, '
            'subjects(name, subject_code), colleges(name, abbreviation)',
            'id, title, document_category, file_type, storage_provider, file_url, view_count, status, '
            'college_id, subject_id, department_id, exam_type, created_at, updated_at, bookmark_count, uploader_id, is_paid, price, '
            'subjects(name, subject_code), colleges(name, abbreviation)',
            'id, title, document_category, file_type, storage_provider, file_url, view_count, status, '
            'college_id, subject_id, department_id, exam_type, created_at, updated_at, bookmark_count, uploader_id, is_paid, price',
        )
        res = None
        last_error = None
        for projection in projections:
            try:
                res = client.table('documents') \
                    .select(projection) \
                    .order('created_at', desc=True) \
                    .limit(1000) \
                    .execute()
                break
            except Exception as query_error:
                last_error = query_error
                logging.warning(
                    "[Supabase] Catalogue projection failed; retrying simpler query: %s",
                    query_error,
                )
        if res is None:
            raise last_error or RuntimeError('Unable to load documents catalogue')
        documents = [
            d for d in (res.data or [])
            if str(d.get('status') or '').lower() != 'rejected'
        ]
        # Batch-resolve uploader profiles in a single indexed query without nested join timeouts
        uploader_ids = list({d.get('uploader_id') for d in documents if d.get('uploader_id')})
        if uploader_ids:
            try:
                p_res = client.table('profiles').select('id, full_name, email').in_('id', uploader_ids).execute()
                profile_map = {p['id']: p for p in (p_res.data or []) if p.get('id')}
                for d in documents:
                    if not d.get('profiles') and d.get('uploader_id') in profile_map:
                        d['profiles'] = profile_map[d['uploader_id']]
            except Exception as pe:
                logging.warning(f"[Supabase] Batch profile fetch failed: {pe}")

        files = [_doc_to_json(d, None) for d in documents]
        attach_ocr_flags(files, client=client)
        _cache[cache_key] = {'val': files, 'ts': _time.time() - (_CACHE_TTL - _FILES_CACHE_TTL)}
        return {'success': True, 'data': files, 'count': len(files)}
    except Exception as e:
        return {'success': False, 'data': [], 'count': 0, 'message': str(e)}

_DASHBOARD_SUMMARY_CACHE = {}

def get_dashboard_summary_data(college_name: str = None) -> Dict:
    """Pre-computed, memory-cached dashboard summary data (counts, trending, recent)."""
    cache_key = f"dash_summary:{college_name or 'all'}"
    now_ts = _time.time()
    cached = _DASHBOARD_SUMMARY_CACHE.get(cache_key)
    if cached and (now_ts - cached['ts'] < 180):
        return cached['data']

    from collections import Counter
    files = get_all_file_records_formatted()
    
    all_subjects = list(set([f.get('subject', '') for f in files if f.get('subject', '').strip()]))
    top_subjects = sorted(all_subjects)[:8]
    paper_count = len([f for f in files if f.get('type', '').lower() in ('papers', 'paper', 'pyq')])
    notes_count = len([f for f in files if f.get('type', '').lower() in ('notes', 'note', 'imp questions', 'imp_questions')])

    all_papers = [f for f in files if f.get('type', '').lower() in ('papers', 'paper', 'pyq')]
    all_papers_by_views = sorted(all_papers, key=lambda f: f.get('view_count', 0), reverse=True)

    if college_name:
        college_papers = [f for f in all_papers_by_views if f.get('college', '').lower() == college_name.lower()]
        relevant_papers = college_papers[:8]
    else:
        relevant_papers = all_papers_by_views[:8]

    trending_papers = all_papers_by_views[:8]
    recent_papers = sorted(all_papers, key=lambda f: f.get('date', ''), reverse=True)[:8]

    notes_type_values = ('notes', 'note', 'imp questions', 'imp_questions')
    all_notes = [f for f in files if f.get('type', '').lower() in notes_type_values]
    all_notes_by_views = sorted(all_notes, key=lambda f: f.get('view_count', 0), reverse=True)

    if college_name:
        college_notes = [f for f in all_notes_by_views if f.get('college', '').lower() == college_name.lower()]
        relevant_notes = college_notes[:8]
    else:
        relevant_notes = all_notes_by_views[:8]

    trending_notes = all_notes_by_views[:8]
    recent_notes = sorted(all_notes, key=lambda f: f.get('date', ''), reverse=True)[:8]

    pool_for_recent = [f for f in files if f.get('college', '').lower() == college_name.lower()] if college_name else files
    recently_added_files = sorted(pool_for_recent, key=lambda f: f.get('date') or '', reverse=True)[:10]

    def _is_lab_or_qb(f):
        t = (f.get('type') or f.get('document_category') or '').lower()
        title = (f.get('title') or '').lower()
        return any(k in t for k in ('practical', 'lab', 'manual', 'question', 'qb', 'qbank', 'syllab', 'assignment')) or any(
            k in title for k in ('practical', 'lab manual', 'question bank', 'qbank', 'syllabus')
        )

    all_labs = sorted([f for f in files if _is_lab_or_qb(f)], key=lambda f: f.get('view_count', 0), reverse=True)
    if college_name:
        college_labs = [f for f in all_labs if f.get('college', '').lower() == college_name.lower()]
        relevant_labs = (college_labs or all_labs)[:8]
    else:
        relevant_labs = all_labs[:8]

    all_paid = sorted(
        [f for f in files if f.get('is_paid') or (f.get('price') and float(f.get('price', 0)) > 0)],
        key=lambda f: f.get('view_count', 0),
        reverse=True,
    )
    if college_name:
        college_paid = [f for f in all_paid if f.get('college', '').lower() == college_name.lower()]
        paid_files = (college_paid + [f for f in all_paid if f not in college_paid])[:8]
    else:
        paid_files = all_paid[:8]

    premium_files = list(all_paid)
    if len(premium_files) < 8:
        curated_extra = [f for f in sorted(files, key=lambda x: x.get('view_count', 0), reverse=True)
                         if f.get('verified') and f.get('record_id') not in {p.get('record_id') for p in premium_files}]
        premium_files.extend(curated_extra[:8 - len(premium_files)])

    author_counts = Counter()
    for f in files:
        auth = (f.get('author') or '').strip()
        if auth and auth.lower() not in ('unknown', 'contributor', 'none', ''):
            author_counts[auth] += 1
    top_authors = [{'name': name, 'count': count} for name, count in author_counts.most_common(20)]

    result = {
        'counts': {'papers': paper_count, 'notes': notes_count, 'total': len(files)},
        'top_subjects': top_subjects,
        'relevant_papers': relevant_papers,
        'trending_papers': trending_papers,
        'recent_papers': recent_papers,
        'relevant_notes': relevant_notes,
        'trending_notes': trending_notes,
        'recent_notes': recent_notes,
        'relevant_labs': relevant_labs,
        'paid_files': paid_files,
        'recently_added_files': recently_added_files,
        'premium_files': premium_files,
        'top_authors': top_authors,
        'preview_pool': files[:30]
    }
    _DASHBOARD_SUMMARY_CACHE[cache_key] = {'data': result, 'ts': now_ts}
    return result

def get_all_file_records_formatted(current_user_id=None) -> List[Dict]:
    return get_all_files_merged(current_user_id=current_user_id).get('data', [])

def invalidate_files_cache():
    """Call after any document insert/update to clear the files cache."""
    keys_to_del = [k for k in _cache if k.startswith('all_files:')]
    for k in keys_to_del:
        del _cache[k]
    _DASHBOARD_SUMMARY_CACHE.clear()
    _COLLEGES_COUNTS_CACHE.clear()
    try:
        from cache_manager import get_cache
        get_cache().invalidate_pattern("college:*", level="all")
        get_cache().invalidate_pattern("subject:*", level="all")
    except Exception:
        pass
    try:
        from methods.search_api import invalidate_search_cache
        invalidate_search_cache()
    except Exception:
        pass
    log.debug(f'Invalidated {len(keys_to_del)} file cache entries')

def get_related_documents(college_id: str = None, subject_id: str = None,
                           exclude_id: str = None, limit: int = 6) -> List[Dict]:
    """Fetch only related documents — avoids loading all 1000+ docs for sidebar."""
    client = init_supabase()
    if not client: return []
    try:
        q = client.table('documents') \
            .select('id, title, document_category, file_type, college_id, subject_id, created_at, view_count, provider_public_id, file_url, storage_provider') \
            .eq('status', 'approved') \
            .order('view_count', desc=True) \
            .limit(limit + 1)  # fetch one extra to exclude current doc
        if college_id and validate_uuid(college_id):
            q = q.eq('college_id', college_id)
        elif subject_id and validate_uuid(subject_id):
            q = q.eq('subject_id', subject_id)
        res = q.execute()
        docs = res.data or []
        # Exclude the current document
        if exclude_id:
            docs = [d for d in docs if d.get('id') != exclude_id]
        return docs[:limit]
    except Exception as e:
        log.error(f'get_related_documents error: {e}')
        return []

def search_documents_rpc(
    query: str,
    limit: int = 20,
    offset: int = 0,
    college_id: str = None,
    department_id: str = None,
    subject_id: str = None,
    program: str = None,
    category: str = None,
    exam_type: str = None,
    year: int = None,
    status: List[str] = None
) -> List[Dict]:
    """Execute tiered SQL document search via abhihub.search_documents RPC."""
    client = init_supabase()
    if not client or not query or len(query.strip()) < 2:
        return []
    try:
        payload = {
            'p_query': query.strip(),
            'p_limit': limit,
            'p_offset': offset,
            'p_college': college_id if validate_uuid(college_id) else None,
            'p_department': department_id if validate_uuid(department_id) else None,
            'p_subject': subject_id if validate_uuid(subject_id) else None,
            'p_program': program,
            'p_category': category,
            'p_exam_type': exam_type,
            'p_year': int(year) if year and str(year).isdigit() else None,
            'p_status': status or ['approved', 'verified']
        }
        res = client.rpc('search_documents', payload).execute()
        return res.data if res.data else []
    except Exception as e:
        log.error(f'search_documents_rpc error: {e}')
        return []

def suggest_documents_rpc(query: str, limit: int = 8, status: List[str] = None) -> List[Dict]:
    """Get fast prefix autocomplete suggestions via abhihub.suggest_documents RPC."""
    if 'example.supabase.co' in str(SUPABASE_URL or '') or os.getenv('TESTING') == 'true':
        return []
    clean_q = query.strip().lower() if query else ''
    if not clean_q or len(clean_q) < 2:
        return []
    cache_key = f"suggest_doc:{clean_q}:{limit}"
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    client = init_supabase()
    if not client:
        return []
    try:
        payload = {
            'p_query': clean_q,
            'p_limit': limit,
            'p_status': status or ['approved', 'verified']
        }
        res = client.rpc('suggest_documents', payload).execute()
        result = res.data if res.data else []
        _cache_set(cache_key, result)
        return result
    except Exception as e:
        log.error(f'suggest_documents_rpc error: {e}')
        return []

def search_file_records(search_query='', document_type=None, college_id=None, branch_id=None, year=None, program=None, limit=50) -> List[Dict]:
    client = init_supabase()
    if not client: return []
    try:
        q = client.table('documents').select('*, profiles!documents_uploader_id_fkey(full_name, email), subjects(name)')
        if document_type: q = q.eq('document_category', document_type)
        if college_id and validate_uuid(college_id): q = q.eq('college_id', college_id)
        if branch_id and validate_uuid(branch_id): q = q.eq('department_id', branch_id)
        if program: q = q.eq('program', program)
        if search_query:
            q = q.or_(f"title.ilike.%{search_query}%,description.ilike.%{search_query}%")
        res = q.order('created_at', desc=True).limit(limit).execute()
        return res.data if res.data else []
    except Exception as e:
        log.error(f'search_file_records error: {e}')
        return []

def get_user_uploaded_files(user_email: str, limit: int = 20) -> Dict:
    client = init_supabase()
    if not client: return {'success': False, 'data': []}
    try:
        p_res = client.table('profiles').select('id').eq('email', user_email).execute()
        if not p_res.data: return {'success': True, 'data': []}
        u_id = p_res.data[0]['id']
        
        res = client.table('documents') \
            .select('*, profiles!documents_uploader_id_fkey(full_name, email), subjects(name)') \
            .eq('uploader_id', u_id) \
            .order('created_at', desc=True) \
            .limit(limit).execute()
        
        return {'success': True, 'data': res.data, 'count': len(res.data) if res.data else 0}
    except Exception as e:
        return {'success': False, 'data': [], 'message': str(e)}

def delete_file_record(record_id: str, user_email: str) -> Dict:
    client = init_supabase()
    if not client: return {'success': False}
    try:
        p_res = client.table('profiles').select('id').eq('email', user_email).execute()
        if not p_res.data: return {'success': False, 'message': 'User not found'}
        u_id = p_res.data[0]['id']
        
        res = client.table('documents').delete().eq('id', record_id).eq('uploader_id', u_id).execute()
        if res.data:
            try:
                from methods.event_queue import emit_event
                emit_event('document.deleted', {'file_id': record_id}, idempotency_key=f"doc.deleted:{record_id}", client=client)
            except Exception:
                pass
            return {'success': True}
        return {'success': False}
    except Exception as e:
        log.error(f'delete_file_record error: {e}')
        return {'success': False}

def _get_document_uploader(document_id: str):
    """Uploader's profile id for a document, or None on failure."""
    try:
        res = init_supabase().table('documents').select('uploader_id').eq('id', document_id).limit(1).execute()
        return res.data[0].get('uploader_id') if res.data else None
    except Exception:
        return None


def toggle_like(user_email: str, document_id: str) -> Dict:
    client = init_supabase_admin() or init_supabase()
    if not client: return {'success': False, 'message': 'No client'}
    try:
        p_res = client.table('profiles').select('id').eq('email', user_email).execute()
        if not p_res.data: return {'success': False, 'message': 'User not found'}
        u_id = p_res.data[0]['id']
        
        # Check if already voted
        vote_res = client.table('document_votes').select('document_id').eq('document_id', document_id).eq('user_id', u_id).execute()
        if vote_res.data:
            # Unlike: DB trigger trg_doc_vote_sync automatically decrements like_count
            client.table('document_votes').delete().eq('document_id', document_id).eq('user_id', u_id).execute()
            doc_res = client.table('documents').select('like_count').eq('id', document_id).execute()
            count = max(0, doc_res.data[0].get('like_count') or 0) if doc_res.data else 0
            return {'success': True, 'is_liked': False, 'like_count': count}
        else:
            # Like: DB trigger trg_doc_vote_sync automatically increments like_count
            try:
                client.table('document_votes').insert({'document_id': document_id, 'user_id': u_id, 'vote': 'like'}).execute()
                is_liked = True
            except Exception as ins_err:
                err_s = str(ins_err).lower()
                if '23505' in err_s or 'duplicate key' in err_s or 'already exists' in err_s:
                    client.table('document_votes').delete().eq('document_id', document_id).eq('user_id', u_id).execute()
                    is_liked = False
                else:
                    raise ins_err

            doc_res = client.table('documents').select('like_count').eq('id', document_id).execute()
            count = max(0, doc_res.data[0].get('like_count') or 0) if doc_res.data else (1 if is_liked else 0)
            if is_liked:
                # Scoring: reward receiving a like (skip self-likes)
                try:
                    from methods.scoring_engine import process_event
                    uploader = _get_document_uploader(document_id)
                    process_event(user_id=uploader, event_type='resource_liked', entity_id=document_id,
                                  entity_type='document', actor_is_owner=(uploader == u_id),
                                  description='Received a like')
                except Exception as e:
                    logging.warning(f"[SCORING] like scoring skipped: {e}")
            return {'success': True, 'is_liked': is_liked, 'like_count': count}
    except Exception as e:
        return {'success': False, 'message': 'Unable to update like. Please try again.'}

def toggle_bookmark(user_email: str, document_id: str) -> Dict:
    client = init_supabase_admin() or init_supabase()
    if not client: return {'success': False, 'message': 'No client'}
    try:
        p_res = client.table('profiles').select('id').eq('email', user_email).execute()
        if not p_res.data: return {'success': False, 'message': 'User not found'}
        u_id = p_res.data[0]['id']
        
        check_res = client.table('bookmarks').select('document_id').eq('document_id', document_id).eq('user_id', u_id).execute()
        if check_res.data:
            # Remove bookmark: DB trigger trg_doc_bookmark_sync automatically decrements bookmark_count
            client.table('bookmarks').delete().eq('document_id', document_id).eq('user_id', u_id).execute()
            doc_res = client.table('documents').select('bookmark_count').eq('id', document_id).execute()
            count = max(0, doc_res.data[0].get('bookmark_count') or 0) if doc_res.data else 0
            return {'success': True, 'is_bookmarked': False, 'bookmark_count': count}
        else:
            # Add bookmark: DB trigger trg_doc_bookmark_sync automatically increments bookmark_count
            try:
                client.table('bookmarks').insert({'document_id': document_id, 'user_id': u_id}).execute()
                is_bm = True
            except Exception as ins_err:
                err_s = str(ins_err).lower()
                if '23505' in err_s or 'duplicate key' in err_s or 'already exists' in err_s:
                    client.table('bookmarks').delete().eq('document_id', document_id).eq('user_id', u_id).execute()
                    is_bm = False
                else:
                    raise ins_err

            doc_res = client.table('documents').select('bookmark_count').eq('id', document_id).execute()
            count = max(0, doc_res.data[0].get('bookmark_count') or 0) if doc_res.data else (1 if is_bm else 0)
            if is_bm:
                # Scoring: reward receiving a bookmark (skip self-bookmarks)
                try:
                    from methods.scoring_engine import process_event
                    uploader = _get_document_uploader(document_id)
                    process_event(user_id=uploader, event_type='resource_bookmarked', entity_id=document_id,
                                  entity_type='document', actor_is_owner=(uploader == u_id),
                                  description='Received a bookmark')
                except Exception as e:
                    logging.warning(f"[SCORING] bookmark scoring skipped: {e}")
            return {'success': True, 'is_bookmarked': is_bm, 'bookmark_count': count}
    except Exception as e:
        return {'success': False, 'message': 'Unable to update bookmark. Please try again.'}

def add_comment(user_email: str, document_id: str, content: str) -> Dict:
    client = init_supabase()
    if not client: return {'success': False, 'message': 'No client'}
    try:
        p_res = client.table('profiles').select('id, full_name, role').eq('email', user_email).execute()
        if not p_res.data: return {'success': False, 'message': 'User not found'}
        u_id = p_res.data[0]['id']
        
        res = client.table('document_comments').insert({
            'document_id': document_id,
            'user_id': u_id,
            'content': content
        }).execute()

        if res.data:
            # Scoring: reward the uploader receiving a comment (skip self-comments)
            try:
                from methods.scoring_engine import process_event
                uploader = _get_document_uploader(document_id)
                if uploader:
                    process_event(user_id=uploader, event_type='comment_created', entity_id=document_id,
                                  entity_type='document', actor_is_owner=(uploader == u_id),
                                  description='Received a comment')
            except Exception as e:
                logging.warning(f"[SCORING] comment scoring skipped: {e}")
            return {
                'success': True, 
                'comment': {
                    'id': res.data[0]['id'],
                    'content': res.data[0]['content'],
                    'created_at': res.data[0]['created_at'],
                    'user_id': u_id,
                    'profiles': {
                        'full_name': p_res.data[0]['full_name'],
                        'role': p_res.data[0]['role']
                    }
                }
            }
        return {'success': False, 'message': 'Failed'}
    except Exception as e:
        return {'success': False, 'message': str(e)}

def get_comments(document_id: str) -> Dict:
    client = init_supabase()
    if not client: return {'success': False, 'data': []}
    try:
        from methods.payment_plans import is_user_premium
        res = client.table('document_comments') \
            .select('id, content, created_at, user_id, profiles(full_name, role, subscription_tier, subscription_expires_at)') \
            .eq('document_id', document_id) \
            .eq('is_deleted', False) \
            .order('created_at', desc=False) \
            .execute()
        comments = res.data or []
        for comment in comments:
            profile = comment.get('profiles') or {}
            comment['profiles'] = {
                'full_name': profile.get('full_name'),
                'role': profile.get('role'),
                'is_premium': is_user_premium(profile)[0],
            }
        return {'success': True, 'data': comments}
    except Exception as e:
        return {'success': False, 'data': [], 'message': str(e)}

def get_student_profile(user_id: str) -> Dict:
    if not user_id:
        return {'success': False, 'data': None}
    try:
        from flask import g, has_request_context
        if has_request_context():
            cached = getattr(g, f"_req_cache_student_profile_{user_id}", None)
            if cached is not None:
                return cached
    except Exception:
        pass

    def _set_req_cache(res):
        try:
            from flask import g, has_request_context
            if has_request_context():
                setattr(g, f"_req_cache_student_profile_{user_id}", res)
        except Exception:
            pass
        return res

    client = init_supabase()
    if not client: return {'success': False, 'data': None}
    try:
        # colleges and departments are FKs on profiles, NOT students
        # must be nested: profiles(*, colleges(*), departments(*))
        res = client.table('students') \
            .select('*, profiles(*, colleges(*), departments(*))') \
            .eq('profile_id', user_id) \
            .execute()

        if res.data:
            row     = res.data[0]
            prof    = row.get('profiles') or {}
            college = prof.get('colleges') or {}
            dept    = prof.get('departments') or {}
            flat = {
                'student_id':            row.get('profile_id'),
                'registration_number':   row.get('registration_number'),
                'pursuing_year':         row.get('pursuing_year'),
                'year_of_joining':       row.get('year_of_joining'),
                'degree':                row.get('degree') or prof.get('degree', ''),
                'profile_completed':     row.get('profile_completed', False),
                'student_name':          prof.get('full_name', ''),
                'student_email':         prof.get('email', ''),
                'student_moblie_number': prof.get('phone_number', ''),
                'mobile':                prof.get('phone_number', ''),
                'user_role':             prof.get('role', 'student'),
                'role':                  prof.get('role', 'student'),
                'reputation_score':      prof.get('reputation_score', 0),
                'rank_title':            prof.get('rank_title') or 'Rising Scholar',
                'subscription_tier':     prof.get('subscription_tier') or 'free',
                'subscription_expires_at': prof.get('subscription_expires_at'),
                'show_identity':         prof.get('show_identity', True),
                'show_badges':           prof.get('show_badges', True),
                'is_private':            bool(prof.get('is_private', False)),
                'college_id':            prof.get('college_id'),
                'branch_id':             prof.get('department_id'),
                'college_name':          college.get('name', ''),
                'college_abbreviation':  college.get('abbreviation', ''),
                'college_slug':          (college.get('abbreviation') or '').lower() or re.sub(r'[^a-z0-9]+', '-', (college.get('name') or '').lower()).strip('-'),
                'branch_name':           dept.get('name', ''),
                'semester':              prof.get('semester') or row.get('semester', ''),
                'section':               prof.get('section') or row.get('section', ''),
                'is_profile_locked':     bool(prof.get('is_profile_locked')),
                'profile_update_count':  prof.get('profile_update_count', 0),
            }
            logging.info("[Profile] student profile loaded")
            return _set_req_cache({'success': True, 'data': flat})

        # Fallback: teacher role or no students row yet — read from profiles directly
        prof_res = client.table('profiles') \
            .select('*, colleges(*), departments(*)') \
            .eq('id', user_id) \
            .execute()

        if prof_res.data:
            prof    = prof_res.data[0]
            college = prof.get('colleges') or {}
            dept    = prof.get('departments') or {}
            flat = {
                'student_id':            user_id,
                'registration_number':   None,
                'pursuing_year':         None,
                'year_of_joining':       None,
                'degree':                prof.get('degree', ''),
                'profile_completed':     False,
                'student_name':          prof.get('full_name', ''),
                'student_email':         prof.get('email', ''),
                'student_moblie_number': prof.get('phone_number', ''),
                'mobile':                prof.get('phone_number', ''),
                'user_role':             prof.get('role', 'student'),
                'role':                  prof.get('role', 'student'),
                'reputation_score':      prof.get('reputation_score', 0),
                'rank_title':            prof.get('rank_title') or 'Rising Scholar',
                'subscription_tier':     prof.get('subscription_tier') or 'free',
                'subscription_expires_at': prof.get('subscription_expires_at'),
                'show_identity':         prof.get('show_identity', True),
                'show_badges':           prof.get('show_badges', True),
                'is_private':            bool(prof.get('is_private', False)),
                'college_id':            prof.get('college_id'),
                'branch_id':             prof.get('department_id'),
                'college_name':          college.get('name', ''),
                'college_abbreviation':  college.get('abbreviation', ''),
                'college_slug':          (college.get('abbreviation') or '').lower() or re.sub(r'[^a-z0-9]+', '-', (college.get('name') or '').lower()).strip('-'),
                'branch_name':           dept.get('name', ''),
                'semester':              prof.get('semester') or '',
                'section':               prof.get('section') or '',
                'is_profile_locked':     bool(prof.get('is_profile_locked')),
                'profile_update_count':  prof.get('profile_update_count', 0),
            }
            logging.info("[Profile] profile fallback loaded")
            return _set_req_cache({'success': True, 'data': flat})

        return _set_req_cache({'success': True, 'data': None, 'message': 'Not found'})
    except Exception as e:
        logging.error(f"[supabase_helper] operation failed: {e}", exc_info=True)
        return {'success': False, 'data': None, 'message': str(e)}

def get_user_profile(user_id: str) -> Dict:
    """Fetch base profile data from the profiles table."""
    client = init_supabase()
    if not client: return {'success': False, 'data': None}
    try:
        res = client.table('profiles').select('*').eq('id', user_id).execute()
        if res.data: return {'success': True, 'data': res.data[0]}
        return {'success': False, 'data': None, 'message': 'Not found'}
    except Exception as e:
        return {'success': False, 'data': None, 'message': str(e)}

def create_or_update_student_profile(user_id: str, profile_data: dict) -> Dict:
    client = init_supabase()
    if not client:
        return {'success': False, 'message': 'Supabase client unavailable'}
    try:
        b_id   = profile_data.get('branch_id')
        c_id   = profile_data.get('college_id')
        role   = profile_data.get('user_role', 'student')
        degree = profile_data.get('degree')

        # Validate UUIDs – both college and branch are UUID FKs in abhihub schema
        valid_college_id    = c_id if validate_uuid(c_id) else None
        valid_department_id = b_id if validate_uuid(b_id) else None

        # Fetch existing profile so omitted fields are preserved (no edit lock)
        existing_prof = None
        try:
            ex_res = client.table('profiles').select(
                'full_name, email, role, phone_number, college_id, department_id, semester, section, degree, show_identity, is_private'
            ).eq('id', user_id).limit(1).execute()
            if ex_res.data:
                existing_prof = ex_res.data[0]
        except Exception:
            try:
                ex_res = client.table('profiles').select(
                    'full_name, email, role, phone_number, college_id, department_id, semester, section'
                ).eq('id', user_id).limit(1).execute()
                if ex_res.data:
                    existing_prof = ex_res.data[0]
            except Exception:
                pass

        # Safely cast numeric fields
        def _int(val):
            try:
                if val in (None, ''):
                    return None
                m = re.search(r'\d+', str(val))
                return int(m.group()) if m else None
            except (ValueError, TypeError):
                return None

        role = profile_data.get('user_role') or (existing_prof.get('role') if existing_prof else None) or 'student'

        logging.info("[Profile] Upserting profile")

        full_name = (profile_data.get('student_name') or '').strip()
        if not full_name and existing_prof and existing_prof.get('full_name'):
            full_name = existing_prof['full_name']
        if not full_name:
            email_val = profile_data.get('student_email') or (existing_prof.get('email') if existing_prof else '') or ''
            full_name = email_val.split('@')[0] if email_val else 'Student'

        prof_payload = {
            'id':        user_id,
            'role':      role,
            'full_name': full_name,
        }
        email_to_save = profile_data.get('student_email') or (existing_prof.get('email') if existing_prof else None)
        if email_to_save:
            prof_payload['email'] = email_to_save
        if valid_college_id:
            prof_payload['college_id'] = valid_college_id
        if valid_department_id:
            prof_payload['department_id'] = valid_department_id
        if 'student_moblie_number' in profile_data and profile_data.get('student_moblie_number') is not None:
            prof_payload['phone_number'] = str(profile_data.get('student_moblie_number') or '')
        elif 'mobile' in profile_data and profile_data.get('mobile') is not None:
            prof_payload['phone_number'] = str(profile_data.get('mobile') or '')
        # Public-profile visibility switches live on profiles.
        for flag in ('show_identity', 'is_private'):
            if flag in profile_data and profile_data.get(flag) is not None:
                prof_payload[flag] = bool(profile_data.get(flag))
        if profile_data.get('semester'):
            sem_num = _int(profile_data.get('semester'))
            prof_payload['semester'] = sem_num if sem_num is not None else str(profile_data.get('semester')).strip()
        if profile_data.get('section'):
            prof_payload['section'] = str(profile_data.get('section')).strip()
        if degree:
            prof_payload['degree'] = degree

        # Upsert profile without locking edits
        try:
            profile_res = client.table('profiles').upsert(prof_payload).execute()
        except Exception:
            if 'degree' in prof_payload:
                prof_payload.pop('degree')
                profile_res = client.table('profiles').upsert(prof_payload).execute()
            else:
                raise

        if role == 'student':
            stud_payload = {
                'profile_id':        user_id,
                'profile_completed': True
            }
            if profile_data.get('registration_number') is not None:
                stud_payload['registration_number'] = str(profile_data.get('registration_number')).strip() or None
            py = _int(profile_data.get('pursuing_year'))
            if py is not None:
                stud_payload['pursuing_year'] = py
            yj = _int(profile_data.get('year_of_joining'))
            if yj is not None:
                stud_payload['year_of_joining'] = yj
            if degree:
                stud_payload['degree'] = degree
            try:
                student_res = client.table('students').upsert(stud_payload).execute()
            except Exception:
                if 'degree' in stud_payload:
                    stud_payload.pop('degree')
                    student_res = client.table('students').upsert(stud_payload).execute()
            logging.info(f"[Profile] students upsert result: {student_res.data}")
        elif role == 'teacher':
            teacher_res = client.table('teachers').upsert({
                'profile_id':        user_id,
                'profile_completed': True
            }).execute()
            logging.info(f"[Profile] teachers upsert result: {teacher_res.data}")

        award_qualified_referral_reward(user_id)
        return {'success': True, 'message': 'Profile updated successfully'}

    except Exception as e:
        logging.error(f"[Profile ERROR] create_or_update_student_profile failed: {e}", exc_info=True)
        return {'success': False, 'message': str(e)}

def check_profile_completed(user_id: str) -> bool:
    client = init_supabase()
    if not client: return False
    try:
        res = client.table('students').select('profile_completed').eq('profile_id', user_id).execute()
        if res.data: return res.data[0].get('profile_completed', False)
        return False
    except Exception as e:
        log.error(f'check_profile_completed error: {e}')
        return False
        
# --- Analytics & Security Helpers ---

def log_security_audit_event(user_email: str, event_type: str, ip_address: str, user_agent: str, metadata: dict = None) -> Dict:
    client = init_supabase()
    if not client: return {'success': False, 'message': 'No client'}
    try:
        user_id = None
        if user_email and user_email != 'unknown':
            p_res = client.table('profiles').select('id').eq('email', user_email).execute()
            if p_res.data:
                user_id = p_res.data[0]['id']
        
        client.table('security_audit_logs').insert({
            'user_id': user_id,
            'event': event_type,
            'ip_address': ip_address,
            'user_agent': user_agent,
            'metadata': metadata or {}
        }).execute()
        return {'success': True}
    except Exception as e:
        return {'success': False, 'message': str(e)}

def save_push_subscription(
    user_email_or_id: str,
    endpoint: str,
    p256dh: str,
    auth: str,
    device_type: str = None,
    platform: str = None,
    browser: str = None,
    permission_state: str = "granted"
) -> Dict:
    client = init_supabase()
    if not client: return {'success': False, 'message': 'No client'}
    try:
        user_id = None
        # Check if user_email_or_id is a UUID or email
        if validate_uuid(user_email_or_id):
            user_id = user_email_or_id
        else:
            p_res = client.table('profiles').select('id').eq('email', user_email_or_id).execute()
            if p_res.data:
                user_id = p_res.data[0]['id']
        
        if not user_id:
            return {'success': False, 'message': 'User not found'}
        
        data = {
            'user_id': user_id,
            'endpoint': endpoint,
            'p256dh': p256dh,
            'auth': auth,
            'enabled': True,
            'permission_state': permission_state or 'granted'
        }
        if device_type:
            data['device_type'] = device_type
        if platform:
            data['platform'] = platform
        if browser:
            data['browser'] = browser
            
        client.table('push_subscriptions').upsert(data, on_conflict='endpoint').execute()
        return {'success': True}
    except Exception as e:
        return {'success': False, 'message': str(e)}

def get_user_push_subscriptions(user_email_or_id: str) -> List[Dict]:
    """Fetch all active push subscriptions for a specific user (supports UUID or email)."""
    client = init_supabase()
    if not client or not user_email_or_id:
        return []
    try:
        user_id = None
        if validate_uuid(user_email_or_id):
            user_id = user_email_or_id
        else:
            p_res = client.table('profiles').select('id, email').eq('email', user_email_or_id).limit(1).execute()
            if p_res.data:
                user_id = p_res.data[0]['id']

        if not user_id:
            return []

        res = client.table('push_subscriptions') \
            .select('endpoint, p256dh, auth, device_type, platform, browser, created_at, enabled') \
            .eq('user_id', user_id) \
            .eq('enabled', True) \
            .execute()

        subs = []
        for row in (res.data or []):
            subs.append({
                'subscription': {
                    'endpoint': row['endpoint'],
                    'keys': {
                        'p256dh': row.get('p256dh', ''),
                        'auth': row.get('auth', '')
                    }
                },
                'user_id': user_id,
                'device_type': row.get('device_type') or 'web',
                'platform': row.get('platform') or 'unknown',
                'browser': row.get('browser') or 'unknown',
                'created_at': row.get('created_at')
            })
        return subs
    except Exception as e:
        logging.error(f"[get_user_push_subscriptions] Error: {e}")
        return []

def get_all_push_subscriptions() -> Dict:
    client = init_supabase()
    if not client: return {}
    try:
        res = client.table('push_subscriptions').select('*, profiles(email)').execute()
        subs = {}
        for row in res.data:
            user_id = row['user_id']
            if user_id not in subs:
                subs[user_id] = []
            prof = row.get('profiles') or {}
            email = prof.get('email', '') if isinstance(prof, dict) else ''
            subs[user_id].append({
                'subscription': {
                    'endpoint': row['endpoint'],
                    'keys': {
                        'p256dh': row['p256dh'],
                        'auth': row['auth']
                    }
                },
                'email': email,
                'created_at': row.get('created_at'),
                'device_type': row.get('device_type') or 'web'
            })
        return subs
    except Exception as e:
        logging.error(f"Error fetching subscriptions: {e}")
        return {}

def remove_push_subscription_by_endpoint(endpoint: str) -> bool:
    client = init_supabase()
    if not client: return False
    try:
        client.table('push_subscriptions').delete().eq('endpoint', endpoint).execute()
        return True
    except Exception as e:
        logging.error(f"Error removing subscription: {e}")
        return False

def log_notification(user_email: str, notification_type: str, title: str, message: str, url: str = None) -> Dict:
    client = init_supabase()
    if not client: return {'success': False, 'message': 'No client'}
    try:
        if user_email == 'all':
            return {'success': True, 'message': 'Broadcast not logged per-user'}
            
        user_id = None
        if validate_uuid(user_email):
            user_id = user_email
        else:
            p_res = client.table('profiles').select('id').eq('email', user_email).execute()
            if p_res.data:
                user_id = p_res.data[0]['id']
            else:
                p_res_id = client.table('profiles').select('id').eq('id', user_email).execute()
                if p_res_id.data:
                    user_id = p_res_id.data[0]['id']
                    
        if not user_id:
            return {'success': False, 'message': 'User not found'}
        
        insert_data = {
            'user_id': user_id,
            'type': notification_type,
            'title': title,
            'message': message,
        }
        if url:
            insert_data['action_url'] = url

        client.table('notifications').insert(insert_data).execute()

        # Attempt web push delivery if configured
        try:
            from push_notifications import NotificationService
            ns = NotificationService()
            ns.send_notification(
                user_id=user_id,
                title=title,
                body=message,
                url=url,
                category=notification_type
            )
        except Exception:
            pass

        return {'success': True}
    except Exception as e:
        return {'success': False, 'message': str(e)}

def get_notification_history(limit: int = 10) -> List[Dict]:
    client = init_supabase()
    if not client: return []
    try:
        res = client.table('notifications').select('*').order('created_at', desc=True).limit(limit).execute()
        return res.data if res.data else []
    except Exception as e:
        logging.error(f"Error fetching notifications: {e}")
        return []

def get_admin_broadcast_delivery_stats(limit: int = 50) -> Dict:
    """Get delivery stats for admin-broadcasted notifications (type=system or marketing)."""
    client = init_supabase()
    if not client:
        return {'history': [], 'total_sent': 0, 'total_read': 0}
    try:
        # Get admin broadcast notifications
        res = (client.table('notifications')
               .select('*, profiles(full_name, email)')
               .or_('type.eq.system, type.eq.marketing')
               .order('created_at', desc=True)
               .limit(limit)
               .execute())
        history = []
        total_sent = 0
        total_read = 0
        for n in (res.data or []):
            is_read = n.get('is_read', False)
            profile = n.get('profiles') or {}
            history.append({
                'id': n.get('id'),
                'type': n.get('type'),
                'title': n.get('title'),
                'message': n.get('message'),
                'action_url': n.get('action_url'),
                'is_read': is_read,
                'created_at': n.get('created_at'),
                'recipient_name': profile.get('full_name', 'All Users') if n.get('user_id') != 'all' else 'All Users',
                'recipient_email': profile.get('email', ''),
            })
            if n.get('user_id') == 'all':
                total_sent += 1  # broadcast = sent to everyone
            else:
                total_sent += 1
            if is_read:
                total_read += 1
        return {'history': history, 'total_sent': total_sent, 'total_read': total_read}
    except Exception as e:
        logging.error(f"Error fetching broadcast delivery stats: {e}")
        return {'history': [], 'total_sent': 0, 'total_read': 0}

# ── Points awarded per document category ───────────────────────────────────
POINTS_MAP = {
    'notes':          3,
    'imp questions':  3,
    'imp_questions':  3,
    'papers':         1,
    'paper':          1,
    'pyq':            1,
    'practical':      0.5,
    'syllabus':       0.5,
    'assisment':      0.5,
    'timetable':      0.5,
}
DEFAULT_POINTS = 0.5
# ────────────────────────────────────────────────────────────────────────────

def _doc_points(doc_category: str) -> float:
    """Return points for a given document_category string."""
    return POINTS_MAP.get((doc_category or '').lower(), DEFAULT_POINTS)


_RANKS_CACHE = {'timestamp': 0, 'data': []}
_RANKS_CACHE_TTL = 600  # 10 minutes cache

def calculate_user_ranks(force_refresh: bool = False) -> List[Dict]:
    """
    Calculate the leaderboard by summing points per uploader across ALL
    their documents (both 'approved' and 'pending'), so new uploaders
    appear in the list immediately after their first upload. Cached for 10m.
    """
    global _RANKS_CACHE
    now = time.time()
    if not force_refresh and _RANKS_CACHE['data'] and (now - _RANKS_CACHE['timestamp'] < _RANKS_CACHE_TTL):
        return _RANKS_CACHE['data']

    client = init_supabase()
    if not client:
        return _RANKS_CACHE['data'] or []
    try:
        # Include BOTH approved and pending so new uploaders are visible
        res = (
            client.table('documents')
            .select(
                'uploader_id, document_category, status, view_count, '
                'profiles!documents_uploader_id_fkey(full_name)'
            )
            .eq('status', 'approved')
            .limit(10000)
            .execute()
        )

        # Key by uploader_id (UUID) — avoids name-collision bugs
        data_map: Dict[str, Dict] = {}  # uploader_id -> {author, points, upload_count, students_helped}

        for doc in (res.data or []):
            uid = doc.get('uploader_id')
            if not uid:
                continue

            prof = doc.get('profiles')
            author_name = (
                prof.get('full_name', 'Unknown')
                if isinstance(prof, dict)
                else 'Unknown'
            )

            if uid not in data_map:
                data_map[uid] = {
                    'uploader_id':     uid,
                    'author':          author_name,
                    'points':          0.0,
                    'upload_count':    0,
                    'students_helped': 0,
                }

            # Always prefer a real name over 'Unknown'
            if author_name != 'Unknown':
                data_map[uid]['author'] = author_name

            cat = (doc.get('document_category') or '').lower()
            pts = _doc_points(cat)

            # Pending documents award half points until approved
            if doc.get('status') == 'pending':
                pts *= 0.5

            data_map[uid]['points']          += pts
            data_map[uid]['upload_count']    += 1
            data_map[uid]['students_helped'] += int(doc.get('view_count') or 0)

        rank_list = list(data_map.values())
        rank_list.sort(key=lambda x: x['points'], reverse=True)
        _RANKS_CACHE = {'timestamp': time.time(), 'data': rank_list}
        return rank_list

    except Exception as e:
        logging.error(f"[Ranking] Error calculating ranks: {e}")
        return _RANKS_CACHE.get('data') or []


def recalculate_and_persist_user_rank(user_id: str) -> Dict:
    """
    Recalculate the reputation score for a single user and write it
    back to abhihub.profiles.reputation_score.

    Call this after every successful upload so the DB stays in sync.
    """
    global _RANKS_CACHE
    client = init_supabase_admin() or init_supabase()
    if not client:
        return {'success': False, 'message': 'No client'}
    try:
        res = (
            client.table('documents')
            .select('document_category, status')
            .eq('uploader_id', user_id)
            .eq('status', 'approved')
            .execute()
        )

        total_points = 0.0
        for doc in (res.data or []):
            cat = (doc.get('document_category') or '').lower()
            pts = _doc_points(cat)
            if doc.get('status') == 'pending':
                pts *= 0.5
            total_points += pts

        from decimal import Decimal, ROUND_HALF_UP
        precise = Decimal(str(total_points)).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
        score_int = int(precise.to_integral_value(rounding=ROUND_HALF_UP))
        score = float(precise)  # returned in API response for XP display

        client.table('profiles').update(
            {'reputation_score': score_int}
        ).eq('id', user_id).execute()

        # Invalidate in-memory ranks cache so leaderboard updates immediately
        _RANKS_CACHE['timestamp'] = 0

        logging.info("[Ranking] Persisted reputation score")
        return {'success': True, 'score': score}

    except Exception as e:
        logging.error(
            "[Ranking] Error persisting rank (error_type=%s)",
            type(e).__name__,
        )
        return {'success': False, 'message': str(e)}

def get_reputation_stats(user_id: str) -> Dict:
    """
    Dynamically calculate the 'students helped' metric and badges based on the user's approved documents.
    """
    client = init_supabase()
    if not client:
        return {'success': False, 'message': 'No client'}
    try:
        res = (
            client.table('documents')
            .select('status, view_count')
            .eq('uploader_id', user_id)
            .eq('status', 'approved')
            .execute()
        )
        
        approved_count = 0
        total_views = 0
        
        for doc in (res.data or []):
            if doc.get('status') == 'approved':
                approved_count += 1
            total_views += doc.get('view_count') or 0
            
        badges = []
        if approved_count >= 1:
            badges.append("Junior Helper")
        if approved_count >= 5:
            badges.append("Community Contributor")
        if total_views >= 500:
            badges.append("Senior Lifesaver")
            
        return {
            'success': True,
            'approved_uploads': approved_count,
            'students_helped': total_views,
            'badges': badges
        }
    except Exception as e:
        logging.error(
            "[Ranking] Error calculating reputation stats (error_type=%s)",
            type(e).__name__,
        )
        return {'success': False, 'message': str(e)}

def get_contribution_timeline(user_id: str) -> Dict:
    """Fetch user's contribution logs ordered by latest first."""
    client = init_supabase()
    if not client or not user_id: return {'success': False, 'timeline': []}
    try:
        res = client.table('contribution_logs').select('*').eq('user_id', user_id).order('created_at', desc=True).limit(20).execute()
        return {'success': True, 'timeline': res.data or []}
    except Exception as e:
        logging.error(f"Error fetching timeline: {e}")
        return {'success': False, 'timeline': []}

_LEADERBOARD_CACHE = {}
_LEADERBOARD_TTL = 180

def get_leaderboard_data(college_id: str = None, limit: int = 50) -> Dict:
    """Fetch leaderboard data. Tries leaderboard_view first, falls back to calculate_user_ranks()."""
    cache_key = f"{college_id or 'all'}:{limit}"
    now_ts = _time.time()
    cached = _LEADERBOARD_CACHE.get(cache_key)
    if cached and (now_ts - cached['ts'] < _LEADERBOARD_TTL):
        return {'success': True, 'data': cached['data']}

    client = init_supabase()
    if not client: return {'success': False, 'data': []}

    def _premium_statuses(user_ids):
        user_ids = list(dict.fromkeys(user_id for user_id in user_ids if user_id))
        if not user_ids:
            return {}
        try:
            from methods.payment_plans import is_user_premium
            profiles = client.table('profiles') \
                .select('id, subscription_tier, subscription_expires_at') \
                .in_('id', user_ids).execute()
            return {
                profile.get('id'): is_user_premium(profile)[0]
                for profile in (profiles.data or [])
            }
        except Exception as e:
            logging.warning("[Leaderboard] Premium status lookup failed: %s", type(e).__name__)
            return {}

    def _build_from_view():
        query = client.table('leaderboard_view').select('*').gt('total_xp', 0)
        if college_id and str(college_id).strip().lower() != 'all':
            query = query.eq('college_id', college_id)
        res = query.order('total_xp', desc=True).limit(limit).execute()
        rows = res.data or []
        premium_statuses = _premium_statuses([row.get('user_id') for row in rows])
        leaderboard = []

        # Colleges lookup
        colleges_dict = {}
        try:
            c_res = client.table('colleges').select('id, name, abbreviation').execute()
            for c in (c_res.data or []):
                colleges_dict[c['id']] = c.get('abbreviation') or c.get('name') or ''
        except Exception:
            pass

        # Upload counts & views lookup
        upload_counts = {}
        views_counts = {}
        try:
            cached_ranks = _RANKS_CACHE.get('data') or calculate_user_ranks()
            for r in cached_ranks:
                u_id = r.get('uploader_id')
                upload_counts[u_id] = r.get('upload_count', 0)
                views_counts[u_id] = r.get('students_helped', 0)
        except Exception:
            pass

        for i, row in enumerate(rows):
            xp = float(row.get('total_xp') or 0)
            badges = []
            if xp >= 1000: badges.append('Legend')
            elif xp >= 500: badges.append('Hero')
            elif xp >= 250: badges.append('Scholar')
            elif xp >= 50: badges.append('Contributor')
            else: badges.append('Pioneer')

            uid = row.get('user_id')
            cid = row.get('college_id')
            helped = int(row.get('students_helped') or 0) or views_counts.get(uid, 0)
            leaderboard.append({
                'rank': i + 1,
                'user_id': uid,
                'name': row.get('full_name') or 'Anonymous Student',
                'email': row.get('email', ''),
                'total_xp': int(xp) if xp.is_integer() else xp,
                'college_id': cid,
                'college_name': colleges_dict.get(cid, ''),
                'upload_count': upload_counts.get(uid, 0),
                'students_helped': helped,
                'badges': badges,
                'is_premium': premium_statuses.get(uid, False),
            })
        return leaderboard

    def _build_from_ranks():
        """Fallback: build leaderboard from calculate_user_ranks() + reputation stats."""
        ranks = calculate_user_ranks()
        premium_statuses = _premium_statuses([r.get('uploader_id') for r in ranks[:limit]])
        leaderboard = []
        for i, r in enumerate(ranks[:limit]):
            uid = r.get('uploader_id')
            pts = r.get('points', 0)
            xp = int(pts * 10)
            badges = []
            if xp >= 1000: badges.append('Legend')
            elif xp >= 500: badges.append('Hero')
            elif xp >= 250: badges.append('Scholar')
            elif xp >= 50: badges.append('Contributor')
            elif xp >= 10: badges.append('Pioneer')
            leaderboard.append({
                'rank': i + 1,
                'user_id': uid,
                'name': r.get('author') or 'Anonymous Student',
                'email': '',
                'total_xp': xp,
                'college_id': '',
                'college_name': '',
                'upload_count': r.get('upload_count', 0),
                'students_helped': r.get('upload_count', 0),
                'badges': badges,
                'is_premium': premium_statuses.get(uid, False),
            })
        return leaderboard

    # Try the view first; fall back to direct calculation on any error
    try:
        result = _build_from_view()
        if result:
            _LEADERBOARD_CACHE[cache_key] = {'data': result, 'ts': now_ts}
            return {'success': True, 'data': result}
    except Exception as e:
        logging.info(f"[Leaderboard] View query unavailable ({e}), using calculate_user_ranks fallback")

    try:
        result = _build_from_ranks()
        if result:
            _LEADERBOARD_CACHE[cache_key] = {'data': result, 'ts': now_ts}
        return {'success': True, 'data': result}
    except Exception as e2:
        logging.error(f"[Leaderboard] Fallback also failed: {e2}")
        return {'success': False, 'data': []}

def update_document_metadata(file_path: str, update_data: dict) -> Dict:
    client = init_supabase()
    if not client: return {'success': False, 'message': 'No client'}
    try:
        # Match using file_url ilike mapping
        res = client.table('documents').select('id, description').ilike('file_url', f'%{file_path}%').limit(1).execute()
        if not res.data:
            return {'success': False, 'message': 'File not found'}
            
        doc_id = res.data[0]['id']
        current_desc_str = res.data[0].get('description') or '{}'
        try:
            desc = json.loads(current_desc_str)
        except Exception as e:
            log.debug(f'update_file_record: invalid JSON in description: {e}')
            desc = {}
            
        updates = {}
        if 'file-name' in update_data: updates['title'] = update_data['file-name']
        if 'file-type' in update_data: updates['file_type'] = update_data['file-type']
        if 'type' in update_data: updates['document_category'] = update_data['type']
        
        # update description JSON payload for subject and year
        if 'subject' in update_data: desc['subject'] = update_data['subject']
        if 'year' in update_data: desc['year'] = update_data['year']
        if 'exam' in update_data: desc['exam'] = update_data['exam']
        
        updates['description'] = json.dumps(desc)
        
        client.table('documents').update(updates).eq('id', doc_id).execute()
        return {'success': True}
    except Exception as e:
        return {'success': False, 'message': str(e)}


def attach_ocr_flags(docs: list, client=None) -> list:
    """Batch-populate `has_ocr` on a list of document dicts from `document_ocr`."""
    if not docs:
        return docs
    ids = []
    for d in docs:
        if isinstance(d, dict):
            did = d.get('id') or d.get('document_id') or d.get('record_id')
            if did:
                ids.append(str(did))
    if not ids:
        return docs
    c = client or init_supabase()
    if not c:
        return docs
    ocr_ids = set()
    try:
        unique_ids = list(dict.fromkeys(ids))
        for i in range(0, len(unique_ids), 200):
            batch = unique_ids[i:i + 200]
            res = (
                c.table('document_ocr')
                .select('file_id')
                .in_('file_id', batch)
                .eq('status', 'done')
                .neq('extracted_text', '')
                .not_.is_('extracted_text', 'null')
                .execute()
            )
            for row in (res.data or []):
                if row.get('file_id'):
                    ocr_ids.add(str(row['file_id']))
    except Exception:
        return docs
    for d in docs:
        if isinstance(d, dict):
            did = d.get('id') or d.get('document_id') or d.get('record_id')
            if did and str(did) in ocr_ids:
                d['has_ocr'] = True
    return docs


def extract_solution_markdown(document: dict) -> str:
    """Extract solution_markdown from a document row (column first, legacy JSON fallback)."""
    if not isinstance(document, dict):
        return ''
    col_val = document.get('solution_markdown')
    if isinstance(col_val, str) and col_val.strip():
        return col_val.strip()
    desc_raw = document.get('description') or ''
    if isinstance(desc_raw, dict):
        return (desc_raw.get('solution_markdown') or '').strip()
    if isinstance(desc_raw, str) and desc_raw.strip().startswith('{'):
        try:
            parsed = json.loads(desc_raw.strip())
            if isinstance(parsed, dict):
                return (parsed.get('solution_markdown') or '').strip()
        except Exception:
            pass
    return ''


def get_document_solution(doc_id: str, client=None) -> str:
    """Fetch solution_markdown directly from Supabase documents table."""
    c = client or init_supabase_admin() or init_supabase()
    if not c or not doc_id:
        return ''
    try:
        res = c.table('documents').select('solution_markdown').eq('id', str(doc_id)).limit(1).execute()
        if res.data:
            return (res.data[0].get('solution_markdown') or '').strip()
    except Exception:
        pass
    return ''


def save_document_solution(doc_id: str, solution_markdown: str) -> Dict:
    """Save or update solution_markdown directly on Supabase documents table."""
    client = init_supabase_admin() or init_supabase()
    if not client:
        return {'success': False, 'message': 'Database client unavailable'}
    try:
        cleaned = (solution_markdown or '').strip()
        client.table('documents').update({
            'solution_markdown': cleaned if cleaned else None
        }).eq('id', str(doc_id)).execute()
        try:
            from cache_manager import get_cache
            get_cache().l1.delete(f"doc_detail:{doc_id}")
        except Exception:
            pass
        return {'success': True, 'solution_markdown': cleaned}
    except Exception as e:
        return {'success': False, 'message': str(e)}

def _notify_uploader_of_view(doc_id: str, viewer_id: str, viewer_email: str):
    """
    Notify the uploader when someone views their file.
    Throttled: skips if a 'file_view' notification was already sent for
    this uploader within the last 10 minutes (prevents spam).
    Runs in a daemon thread — non-blocking.
    """
    try:
        client = init_supabase()
        if not client:
            return

        # Fetch uploader_id, doc title, uploader profile name
        doc_res = client.table('documents') \
            .select('uploader_id, title, profiles!documents_uploader_id_fkey(full_name)') \
            .eq('id', doc_id).limit(1).execute()
        if not doc_res.data:
            return

        row = doc_res.data[0]
        uploader_id = row.get('uploader_id')
        doc_title = (row.get('title') or 'your file')[:50]

        # Skip self-view
        if not uploader_id or uploader_id == viewer_id:
            return

        # Throttle: if uploader already got a file_view notification in last 10 min, skip
        from datetime import datetime, timedelta, timezone
        cutoff = (datetime.now(timezone.utc) - timedelta(minutes=10)).isoformat()
        recent = client.table('notifications') \
            .select('id') \
            .eq('user_id', uploader_id) \
            .eq('type', 'file_view') \
            .gte('created_at', cutoff) \
            .limit(1).execute()
        if recent.data:
            return  # Throttled

        # Resolve viewer display name from profile
        viewer_name = 'Someone'
        try:
            vr = client.table('profiles').select('full_name').eq('id', viewer_id).limit(1).execute()
            if vr.data:
                viewer_name = vr.data[0].get('full_name') or viewer_email.split('@')[0]
        except Exception as e:
            log.debug(f"save_file_record: profile lookup failed for viewer_id={viewer_id!r}: {e}")
            viewer_name = viewer_email.split('@')[0] if viewer_email else 'Someone'

        client.table('notifications').insert({
            'user_id': uploader_id,
            'type': 'file_view',
            'title': 'Someone is learning from your notes!',
            'message': f'{viewer_name} just checked out \u201c{doc_title}\u201d \u2014 your upload is helping classmates!',
            'action_url': None,
            'is_read': False
        }).execute()
        logging.info('[NOTIFY] Sent file-view notification')

    except Exception as e:
        logging.error(
            '[NOTIFY] Non-critical notification error (error_type=%s)',
            type(e).__name__,
        )


def get_user_notifications(user_id: str, limit: int = 20, offset: int = 0) -> List[Dict]:
    """Fetch paginated notifications for a user, newest first."""
    cache = None
    c_key = f"notifications:{user_id}:{limit}:{offset}" if user_id else None
    try:
        from cache_manager import get_cache
        cache = get_cache()
        if c_key:
            cached, _ = cache.l1.get(c_key)
            if cached is not None:
                return cached
    except Exception:
        cache = None

    client = init_supabase()
    if not client:
        return []
    try:
        res = client.table('notifications') \
            .select('id, type, title, message, action_url, is_read, created_at') \
            .eq('user_id', user_id) \
            .order('created_at', desc=True) \
            .range(offset, offset + limit - 1) \
            .execute()
        data = res.data if res.data else []
        if cache and c_key:
            cache.l1.set(c_key, data, ttl=60)
        return data
    except Exception as e:
        logging.error(f'[NOTIFY] get_user_notifications error: {e}')
        return []


def mark_notifications_read(user_id: str) -> Dict:
    """Mark all unread notifications as read for a user."""
    client = init_supabase()
    if not client:
        return {'success': False}
    try:
        client.table('notifications') \
            .update({'is_read': True}) \
            .eq('user_id', user_id) \
            .eq('is_read', False) \
            .execute()
        try:
            from cache_manager import get_cache
            get_cache().invalidate_pattern(f"notifications:{user_id}:*", level="all")
        except Exception:
            pass
        return {'success': True}
    except Exception as e:
        logging.error(f'[NOTIFY] mark_notifications_read error: {e}')
        return {'success': False, 'message': str(e)}


def notify_all_new_upload(doc_id: str, title: str, uploader_id: str = None, subject: str = None):
    """
    Broadcasts in-app notification and web push notification to all users when a new file is uploaded.
    Includes direct link /resource/<doc_id>.
    """
    client = init_supabase()
    if not client or not doc_id:
        return
    
    clean_title = clean_subject_title_artifacts(title or "New Study Material").strip()
    if len(clean_title) > 60:
        clean_title = clean_title[:57] + "..."

    action_url = f"/resource/{doc_id}"
    notif_title = f"Fresh {subject} notes just landed!" if subject else "Fresh study material just landed!"
    notif_message = f'"{clean_title}" is ready to explore \u2014 take a quick look before class!'

    # 1. In-App Notifications: Insert for all registered profiles in batches
    try:
        p_res = client.table('profiles').select('id').execute()
        users = p_res.data or []
        records = []
        for u in users:
            uid = u.get('id')
            if not uid or uid == uploader_id:
                continue
            records.append({
                'user_id': uid,
                'type': 'new_upload',
                'title': notif_title,
                'message': notif_message,
                'action_url': action_url,
                'is_read': False
            })
        
        # Batch insert in chunks of 100
        for i in range(0, len(records), 100):
            chunk = records[i:i + 100]
            try:
                client.table('notifications').insert(chunk).execute()
            except Exception as e:
                # Fallback to supported 'system' type if 'new_upload' enum value is not yet in Postgres enum
                if 'notification_type' in str(e) or '22P02' in str(e):
                    try:
                        fallback_chunk = [{**item, 'type': 'system'} for item in chunk]
                        client.table('notifications').insert(fallback_chunk).execute()
                        continue
                    except Exception as fe:
                        e = fe
                logging.warning(
                    "[NOTIFY_UPLOAD] In-app batch insert failed (chunk=%s error_type=%s)",
                    i,
                    type(e).__name__,
                )
        logging.info(
            "[NOTIFY_UPLOAD] Created in-app notifications for %s recipients",
            len(records),
        )
    except Exception as e:
        logging.error(
            "[NOTIFY_UPLOAD] Failed to broadcast in-app notifications (error_type=%s)",
            type(e).__name__,
        )

    # 2. Web Push Notification: Avoid platform-wide broadcast flooding for single uploads.
    # Targeted in-app notifications are retained for enrolled students above.


def save_file_access(user_email: str, file_name: str, file_type: str = 'pdf', file_path: str = '', file_url: str = '', record_id: str = None) -> Dict:
    """
    Log a file access event and increment the view count for the document.
    Uses document_views table for tracking.
    """
    client = init_supabase()
    if not client: 
        return {'success': False, 'message': 'No Supabase client'}
    
    try:
        # 1. Resolve document_id from record_id or file metadata
        doc_id = record_id if record_id and validate_uuid(record_id) else None
        
        if not doc_id and file_url:
            res = client.table('documents').select('id').ilike('file_url', f'%{file_url}%').limit(1).execute()
            if res.data: 
                doc_id = res.data[0]['id']
        
        if not doc_id and file_path:
            res = client.table('documents').select('id').ilike('file_url', f'%{file_path}%').limit(1).execute()
            if res.data: 
                doc_id = res.data[0]['id']

        if not doc_id and file_name:
            res = client.table('documents').select('id').ilike('title', f'%{file_name}%').limit(1).execute()
            if res.data: 
                doc_id = res.data[0]['id']

        # 2. Get user_id from email
        user_id = None
        if user_email and user_email != 'unknown':
            profile_res = client.table('profiles').select('id').eq('email', user_email).limit(1).execute()
            if profile_res.data:
                user_id = profile_res.data[0]['id']

            # Fire-and-forget: notify uploader (non-blocking)
            import threading
            threading.Thread(
                target=_notify_uploader_of_view,
                args=(doc_id, user_id, user_email),
                daemon=True
            ).start()

        # 4. Log in document_views table
        if doc_id and user_id:
            try:
                from data.interactions import DocumentView
                result = DocumentView.log_view(
                    user_id=user_id,
                    document_id=doc_id,
                    ip_address='',
                    device_type=''
                )
                if result.get('success'):
                    logging.info("[FILE_ACCESS] Document view recorded")
                else:
                    logging.warning("[FILE_ACCESS] Failed to record document view")
            except Exception as dv_err:
                logging.warning(
                    "[FILE_ACCESS] Could not record document view (error_type=%s)",
                    type(dv_err).__name__,
                )
        else:
            logging.debug("[FILE_ACCESS] Skipped document view recording")

        return {'success': True}
        
    except Exception as e:
        logging.error(f"Error in save_file_access: {e}", exc_info=True)
        return {'success': False, 'message': str(e)}

def get_user_file_history(user_email: str = '', user_id: str = None, limit: int = 10) -> Dict:
    """
    Get file access history for a user using document_views table with L1 caching.
    """
    cache = None
    c_key = None
    try:
        from cache_manager import get_cache
        cache = get_cache()
        if user_id:
            c_key = f"user_file_history:{user_id}:{limit}"
            cached_data, _ = cache.l1.get(c_key)
            if cached_data is not None:
                return {'success': True, 'data': cached_data, 'count': len(cached_data)}
    except Exception:
        cache = None

    client = init_supabase()
    if not client: 
        return {'success': False, 'data': []}
    
    try:
        # Resolve user_id if not directly passed
        if not user_id and user_email:
            profile_res = client.table('profiles').select('id').eq('email', user_email).limit(1).execute()
            if profile_res.data:
                user_id = profile_res.data[0]['id']
        
        if not user_id:
            return {'success': False, 'data': [], 'message': 'User not found'}
        
        if not c_key and cache:
            c_key = f"user_file_history:{user_id}:{limit}"
            cached_data, _ = cache.l1.get(c_key)
            if cached_data is not None:
                return {'success': True, 'data': cached_data, 'count': len(cached_data)}

        # Query document_views with document details (project specific columns)
        res = client.table('document_views') \
            .select('id, document_id, accessed_at, documents(id, title, file_url, file_type, document_category)') \
            .eq('user_id', user_id) \
            .order('accessed_at', desc=True) \
            .limit(limit) \
            .execute()
        
        if res.data:
            # Transform to expected format, dedup by document_id
            history = []
            seen = set()
            for view in res.data:
                doc = view.get('documents')
                if doc and doc['id'] not in seen:
                    seen.add(doc['id'])
                    history.append({
                        'id': doc['id'],
                        'file_name': doc.get('title', 'Unknown'),
                        'file_type': doc.get('file_type', 'pdf'),
                        'file_url': doc.get('file_url', ''),
                        'accessed_at': view.get('accessed_at', ''),
                        'document_id': doc['id'],
                        'document_category': doc.get('document_category', ''),
                    })
            if cache and c_key:
                cache.l1.set(c_key, history, ttl=120)
            return {'success': True, 'data': history}
        
        if cache and c_key:
            cache.l1.set(c_key, [], ttl=120)
        return {'success': True, 'data': []}
            
    except Exception as e:
        logging.error(f"Error in get_user_file_history: {e}", exc_info=True)
        return {'success': False, 'data': [], 'message': str(e)}

def get_peer_recommended_files(user_id: str = None, college_id: str = None, department_id: str = None, limit: int = 8) -> List[str]:
    """
    Get document IDs recommended based on what other students from the same college or department viewed.
    """
    cache = None
    c_key = f"peer_recs:{college_id or '*'}:{department_id or '*'}:{limit}"
    try:
        from cache_manager import get_cache
        cache = get_cache()
        cached, _ = cache.l1.get(c_key)
        if cached is not None:
            return cached
    except Exception:
        pass

    client = init_supabase()
    if not client:
        return []
    try:
        peer_ids = []
        if college_id and validate_uuid(str(college_id)):
            q = client.table('profiles').select('id').eq('college_id', college_id)
            if department_id and validate_uuid(str(department_id)):
                q = q.eq('department_id', department_id)
            if user_id and validate_uuid(str(user_id)):
                q = q.neq('id', user_id)
            res = q.limit(50).execute()
            peer_ids = [r['id'] for r in (res.data or []) if r.get('id')]

            if not peer_ids and department_id:
                # Fallback to entire college if specific department has few/no peers
                q2 = client.table('profiles').select('id').eq('college_id', college_id)
                if user_id and validate_uuid(str(user_id)):
                    q2 = q2.neq('id', user_id)
                res2 = q2.limit(50).execute()
                peer_ids = [r['id'] for r in (res2.data or []) if r.get('id')]

        if not peer_ids:
            return []

        views_res = client.table('document_views') \
            .select('document_id') \
            .in_('user_id', peer_ids) \
            .order('accessed_at', desc=True) \
            .limit(100) \
            .execute()

        if not views_res.data:
            return []

        from collections import Counter
        counts = Counter(v['document_id'] for v in views_res.data if v.get('document_id'))
        res_list = [doc_id for doc_id, _ in counts.most_common(limit)]
        if cache:
            cache.l1.set(c_key, res_list, ttl=600)
        return res_list
    except Exception as e:
        logging.warning(f"[Recommendations] Error in get_peer_recommended_files: {e}")
        return []

def get_papo_meter_data(user_id: str) -> Dict:
    """
    Get Papo Meter data for a user.
    - pap_count: unique documents the user has accessed/viewed
    - punya_count: total views on all documents uploaded by the user
    """
    client = init_supabase()
    if not client:
        return {'pap_count': 0, 'punya_count': 0}
    
    pap_count = 0
    punya_count = 0
    
    try:
        # Pap: count distinct documents accessed by user
        views_res = client.table('document_views') \
            .select('document_id') \
            .eq('user_id', user_id) \
            .execute()
        if views_res.data:
            unique_docs = set(v['document_id'] for v in views_res.data)
            pap_count = len(unique_docs)
    except Exception as e:
        logging.error(f"[PapoMeter] Error getting pap count: {e}")
    
    try:
        # Punya: sum view_count of all documents uploaded by user
        docs_res = client.table('documents') \
            .select('view_count') \
            .eq('uploader_id', user_id) \
            .execute()
        if docs_res.data:
            punya_count = sum((d.get('view_count') or 0) for d in docs_res.data)
    except Exception as e:
        logging.error(f"[PapoMeter] Error getting punya count: {e}")
    
    return {'pap_count': pap_count, 'punya_count': punya_count}

def award_contribution_xp(user_id: str, action_type: str, entity_id: str = None, entity_type: str = 'document', description: str = '', base_xp=None) -> Dict:
    client = init_supabase()
    if not client or not user_id: return {'success': False}
    try:
        # Resolve points from scoring_config (admin-editable) unless caller pinned one
        if base_xp is None:
            try:
                from methods.scoring_engine import get_points
                pts = get_points()
                base_xp = float(pts.get(action_type, 0) or 0)
            except Exception:
                base_xp = 0.0
        int_xp = int(round(base_xp))
        if int_xp <= 0:
            return {'success': True, 'scored': False, 'reason': 'zero/unknown point value'}
        # 1. Log the contribution
        client.table('contribution_logs').insert({
            'user_id': user_id, 'action_type': action_type, 'entity_id': entity_id,
            'entity_type': entity_type, 'xp_awarded': int_xp, 'description': description
        }).execute()
        
        # 2. Update the profile XP
        p_res = client.table('profiles').select('reputation_score').eq('id', user_id).execute()
        if p_res.data:
            current_xp = int(p_res.data[0].get('reputation_score') or 0)
            new_xp = current_xp + int_xp
            
            # Simple rank calculation based on new_xp
            rank = "Beginner"
            if new_xp >= 50: rank = "First Contribution"
            if new_xp >= 200: rank = "Contributor"
            if new_xp >= 500: rank = "Scholar"
            if new_xp >= 1000: rank = "Note Master"
            if new_xp >= 2500: rank = "Campus Legend"
            
            client.table('profiles').update({
                'reputation_score': new_xp,
                'rank_title': rank
            }).eq('id', user_id).execute()
            
            # 3. Badge Logic (Phase 15/17)
            if rank != "Beginner":
                try:
                    client.table('user_achievements').insert({
                        'user_id': user_id, 'badge_name': rank, 'badge_icon': '🏆'
                    }).execute()
                except Exception as e:
                    log.debug(f"add_xp_and_rank: badge insert failed (unique constraint?): {e}")
                    pass  # unique constraint handles duplicates
                    
            return {'success': True, 'xp_gained': int_xp, 'new_score': new_xp, 'new_rank': rank}
    except Exception as e:
        logging.error(f"Error awarding XP: {e}")
    return {'success': False}

def check_if_labeled(filename: str) -> bool:
    client = init_supabase()
    if not client: return False
    try:
        res = client.table('documents').select('id').eq('title', filename).limit(1).execute()
        return len(res.data) > 0
    except Exception as e:
        log.error(f'check_if_labeled error: {e}')
        return False
def add_paper_verification(*a): return {'success': True}
def get_pending_verification_papers(*a): return {'success': True, 'data': []}

def add_new_entity(entity_type: str, name: str, short_name: str = '', code: str = '', semester: int = None, parent_id: str = None) -> Dict:
    client = init_supabase()
    if not client: return {"success": False, "message": "Database not initialized"}
    
    if parent_id == '0':
        parent_id = None
        
    try:
        if entity_type == 'college':
            res = client.table('colleges').insert({
                'name': name,
                'abbreviation': short_name,
                'popular_name': name
            }).execute()
            # Clear any specific caches if you have them, else just return
            return {"success": True, "id": res.data[0]['id'], "name": name}
            
        elif entity_type == 'department' or entity_type == 'branch':
            existing = client.table('departments').select('id, name').ilike('name', name).execute()
            if existing.data:
                dept_id = existing.data[0]['id']
            else:
                res = client.table('departments').insert({
                    'name': name,
                    'abbreviation': short_name
                }).execute()
                dept_id = res.data[0]['id']
                
            if parent_id:
                try:
                    client.table('college_departments').insert({
                        'college_id': parent_id,
                        'department_id': dept_id
                    }).execute()
                except Exception:
                    pass
            
            _cache_set(f"depts:{parent_id}", None)
            return {"success": True, "id": dept_id, "name": name}
            
        elif entity_type == 'subject':
            if not parent_id:
                return {"success": False, "message": "Department ID is required to add a subject"}
            clean_code = (code or '').strip().upper()
            if clean_code:
                dup = client.table('subjects').select('id, name').ilike('subject_code', clean_code).limit(1).execute().data
                if dup:
                    return {"success": False, "message": f"Subject code '{clean_code}' already exists ({dup[0].get('name')})"}
            res = client.table('subjects').insert({
                'name': clean_subject_name(name),
                'subject_code': clean_code or code,
                'semester': semester if semester else None,
                'department_id': parent_id
            }).execute()
            
            _cache_set(f"subjs:{parent_id}:{semester}", None)
            _cache_set(f"subjs:{parent_id}:None", None)
            return {"success": True, "id": res.data[0]['id'], "name": name}
            
        else:
            return {"success": False, "message": "Unknown entity type"}
    except Exception as e:
        logging.error(f"[supabase_helper] operation failed: {e}", exc_info=True)
        return {"success": False, "message": str(e)}

def search_users_db(query_str: str, limit: int = 20) -> list:
    """Search student profiles by full_name, email, or document author names."""
    client = init_supabase()
    if not client: return []
    try:
        q = query_str.strip().lower()
        if not q: return []
        
        users_map = {}
        from methods.payment_plans import is_user_premium

        # 1. Search profiles table
        try:
            res = client.table('profiles').select('id, full_name, email, reputation_score, rank_title, is_verified, subscription_tier, subscription_expires_at, college_id, colleges(name)').or_(f"full_name.ilike.%{q}%,email.ilike.%{q}%").limit(limit).execute()
            for u in (res.data or []):
                uid = u.get('id')
                col = u.get('colleges') or {}
                name_str = u.get('full_name') or 'Student'
                users_map[uid] = {
                    'id': uid,
                    'name': name_str,
                    'email': u.get('email', ''),
                    'reputation_score': u.get('reputation_score', 0),
                    'rank_title': u.get('rank_title', 'Student'),
                    'is_verified': u.get('is_verified', False),
                    'is_premium': is_user_premium(u)[0],
                    'college_name': col.get('name') or '',
                    'uploads_count': 0
                }
        except Exception as e1:
            logging.warning(f"[SearchUsersDB] Profiles query warning: {e1}")

        # 2. Search calculate_user_ranks() for document contributors
        try:
            ranks = calculate_user_ranks()
            for r in ranks:
                author_name = r.get('author') or ''
                uid = r.get('uploader_id')
                if q in author_name.lower() or (uid and uid in users_map):
                    if uid and uid in users_map:
                        users_map[uid]['uploads_count'] = r.get('upload_count', users_map[uid]['uploads_count'])
                        if r.get('points', 0) > 0:
                            users_map[uid]['reputation_score'] = int(r.get('points', 0) * 10)
                    elif uid:
                        users_map[uid] = {
                            'id': uid,
                            'name': author_name or 'Student',
                            'email': '',
                            'reputation_score': int(r.get('points', 0) * 10),
                            'rank_title': 'Contributor',
                            'is_verified': False,
                            'college_name': '',
                            'uploads_count': r.get('upload_count', 0)
                        }
        except Exception as e2:
            logging.warning(f"[SearchUsersDB] Ranks fallback warning: {e2}")

        result = list(users_map.values())[:limit]
        return result
    except Exception as e:
        logging.error(f"[SearchUsersDB] Error: {e}")
        return []

def get_user_peer_materials_db(target_user_id: str) -> dict:
    """Fetch user's uploaded materials and referred materials."""
    client = init_supabase()
    if not client: return {'success': False, 'uploads': [], 'referred': []}
    try:
        # 1. Fetch user's profile info
        prof_res = client.table('profiles').select('id, full_name, email, reputation_score, rank_title, referral_code, subscription_tier, subscription_expires_at, colleges(name)').eq('id', target_user_id).limit(1).execute()
        prof = (prof_res.data or [{}])[0]
        col = prof.get('colleges') or {}
        from methods.payment_plans import is_user_premium

        # 2. Fetch user's uploaded documents
        docs_res = client.table('documents').select('id, title, file_url, document_category, file_type, view_count, created_at, subjects(name)').eq('uploader_id', target_user_id).order('created_at', desc=True).limit(20).execute()
        uploads = []
        for d in (docs_res.data or []):
            subj = d.get('subjects') or {}
            uploads.append({
                'record_id': d.get('id'),
                'file-name': d.get('title'),
                'file-path': d.get('file_url'),
                'type': d.get('document_category') or 'Papers',
                'subject': subj.get('name', 'General'),
                'views': d.get('view_count', 0),
                'date': str(d.get('created_at', ''))[:10]
            })

        # 3. Fetch user's referred materials (recently accessed file history)
        referred = []
        try:
            history_res = client.table('user_file_views')\
                .select('file_id, created_at, documents(id, title, file_url, document_category, subjects(name))')\
                .eq('user_id', target_user_id).order('created_at', desc=True).limit(15).execute()
            seen_ids = set()
            for h in (history_res.data or []):
                doc = h.get('documents') or {}
                doc_id = doc.get('id')
                if not doc_id or doc_id in seen_ids: continue
                seen_ids.add(doc_id)
                subj = doc.get('subjects') or {}
                referred.append({
                    'record_id': doc_id,
                    'file-name': doc.get('title'),
                    'file-path': doc.get('file_url'),
                    'type': doc.get('document_category') or 'Notes',
                    'subject': subj.get('name', 'General')
                })
        except Exception as e:
            # Table may not exist in some deployments; log and continue with empty referred list
            logging.warning(f"[PeerMaterialsDB] History query skipped: {e}")

        return {
            'success': True,
            'user': {
                'id': prof.get('id'),
                'name': prof.get('full_name') or 'Student',
                'college_name': col.get('name') or '',
                'reputation_score': prof.get('reputation_score', 0),
                'rank_title': prof.get('rank_title', 'Student'),
                'is_premium': is_user_premium(prof)[0],
                'referral_code': prof.get('referral_code') or ''
            },
            'uploads': uploads,
            'referred': referred
        }
    except Exception as e:
        logging.error(f"[PeerMaterialsDB] Error: {e}")
        return {'success': False, 'uploads': [], 'referred': []}


# ────────────────────────────────────────────────────────────────────────────
# Referral / Invite system (growth loop)
# ────────────────────────────────────────────────────────────────────────────

def generate_referral_code(user_id: str) -> str:
    """Deterministic, brandable referral code from the user's uuid.

    Format: ABHI-XXXXXX (first 6 hex chars of the uuid, uppercased).
    Falls back to a random suffix if it collides (extremely unlikely).
    """
    import uuid as _uuid
    import random as _random
    base = ('ABHI-' + str(user_id).replace('-', '')[:6].upper())
    # Guarantee uniqueness against the table.
    client = init_supabase()
    if not client:
        return base
    candidate = base
    for _ in range(5):
        res = client.table('profiles').select('id').eq('referral_code', candidate).execute()
        if not (res.data or []):
            return candidate
        candidate = base + _random.choice('ABCDEFGHJKLMNPQRSTUVWXYZ23456789')
    # Last resort: fully random
    return 'ABHI-' + _uuid.uuid4().hex[:6].upper()


def ensure_referral_code(user_id: str) -> str:
    """Return the user's existing referral code, creating one if missing."""
    client = init_supabase()
    if not client:
        return ''
    try:
        res = client.table('profiles').select('referral_code').eq('id', user_id).limit(1).execute()
        if res.data and res.data[0].get('referral_code'):
            return res.data[0]['referral_code']
        code = generate_referral_code(user_id)
        client.table('profiles').update({'referral_code': code}).eq('id', user_id).execute()
        return code
    except Exception as e:
        logging.error(f"[Referral] ensure_referral_code failed: {e}")
        return ''


def resolve_referrer_by_code(code: str) -> str | None:
    """Map a referral code to a referrer profile id, or None."""
    if not code:
        return None
    client = init_supabase()
    if not client:
        return None
    try:
        res = client.table('profiles').select('id').eq('referral_code', str(code).strip().upper()).limit(1).execute()
        if res.data:
            return res.data[0].get('id')
    except Exception as e:
        logging.error(f"[Referral] resolve_referrer_by_code failed: {e}")
    return None


def award_qualified_referral_reward(invitee_id: str, client=None) -> dict:
    """Grant the one-time 5-credit referral reward after email and profile verification."""
    database = init_supabase_admin() or client or init_supabase()
    if not database:
        return {'success': False, 'message': 'Supabase unavailable'}
    try:
        result = database.rpc(
            'award_qualified_referral_reward',
            {'p_invitee_id': invitee_id},
        ).execute()
        rows = result.data or []
        row = rows[0] if isinstance(rows, list) and rows else rows
        if not isinstance(row, dict) or not row.get('result_status'):
            raise RuntimeError('Referral reward returned an invalid response')
        return {
            'success': row['result_status'] in (
                'awarded',
                'already_rewarded',
                'not_referred',
                'email_unverified',
                'profile_incomplete',
            ),
            'status': row['result_status'],
            'referrer_id': row.get('referrer_id'),
        }
    except Exception as e:
        logging.error(
            "[Referral] Qualified reward failed (error_type=%s)",
            type(e).__name__,
        )
        return {'success': False, 'message': 'Qualified referral reward unavailable'}


def register_referral(new_user_id: str, code: str) -> dict:
    """Record a referral idempotently; issue 5 credits per side only when qualified."""
    client = init_supabase_admin() or init_supabase()
    if not client:
        return {'success': False, 'message': 'Supabase unavailable'}
    try:
        result = client.rpc(
            'register_referral_attribution',
            {'p_new_user_id': new_user_id, 'p_referrer_code': str(code).strip().upper()},
        ).execute()
        rows = result.data or []
        row = rows[0] if isinstance(rows, list) and rows else rows
        if not isinstance(row, dict) or not row.get('result_status'):
            raise RuntimeError('Referral attribution returned an invalid response')
        status = row['result_status']
        if status not in ('attributed', 'already_referred'):
            return {'success': False, 'message': status}

        reward = award_qualified_referral_reward(new_user_id, client=client)
        if not reward.get('success'):
            return {'success': False, 'message': reward.get('message')}
        awarded = reward.get('status') == 'awarded'
        return {
            'success': True,
            'referrer_id': row.get('referrer_id'),
            'credit_inviter': 5 if awarded else 0,
            'credit_invitee': 5 if awarded else 0,
            'reward_status': reward.get('status'),
        }
    except Exception as e:
        logging.error(
            "[Referral] Attribution failed (error_type=%s)",
            type(e).__name__,
        )
        return {
            'success': False,
            'message': 'Referral setup unavailable; apply migration 050 first',
        }



# ── AI Tutor: profile helpers (migration 028) ────────────────────────────────

def get_ai_profile(user_id: str) -> dict:
    """Return ai_plan, ai_key_enc, ai_provider for the given user.

    Returns {'ai_plan': 'free', 'ai_key_enc': None, 'ai_provider': 'openrouter'}
    on any error (fail-open: free tier with no key).
    """
    _default = {'ai_plan': 'free', 'ai_key_enc': None, 'ai_provider': 'openrouter'}
    client = init_supabase()
    if not client:
        return _default
    try:
        res = (client.table('profiles')
               .select('ai_plan, ai_key_enc, ai_provider')
               .eq('id', user_id)
               .single()
               .execute())
        return res.data or _default
    except Exception as exc:
        logging.warning(f'[supabase] get_ai_profile error: {exc}')
        return _default


def set_ai_key_enc(user_id: str, key_enc: str, provider: str = 'openrouter') -> bool:
    """Persist encrypted BYOK key; set plan to 'byok'. Returns True on success."""
    client = init_supabase()
    if not client:
        return False
    try:
        # If provider is webllm / client-side only, map to openrouter/free for backend DB compatibility
        db_provider = provider if provider in ('openrouter', 'anthropic', 'gemini', 'nvidia', 'openai', 'groq', 'ollama') else 'openrouter'
        client.table('profiles').update({
            'ai_key_enc': key_enc,
            'ai_plan': 'byok',
            'ai_provider': db_provider,
        }).eq('id', user_id).execute()
        return True
    except Exception as exc:
        logging.error(f'[supabase] set_ai_key_enc error: {exc}')
        try:
            client.table('profiles').update({
                'ai_key_enc': key_enc,
                'ai_plan': 'byok',
                'ai_provider': 'openrouter',
            }).eq('id', user_id).execute()
            return True
        except Exception:
            return False


def clear_ai_key(user_id: str) -> bool:
    """Remove BYOK key; revert plan to 'free'. Returns True on success."""
    client = init_supabase()
    if not client:
        return False
    try:
        client.table('profiles').update({
            'ai_key_enc': None,
            'ai_plan': 'free',
            'ai_provider': 'openrouter',
        }).eq('id', user_id).execute()
        return True
    except Exception as exc:
        logging.error(f'[supabase] clear_ai_key error: {exc}')
        return False


def get_user_ai_key(user_id: str, provider: str) -> Optional[dict]:
    """Retrieve encrypted key for a specific provider belonging to user_id."""
    client = init_supabase()
    if not client or not user_id:
        return None
    try:
        res = (client.table('user_ai_keys')
               .select('id, provider, key_ciphertext, key_hint, is_active')
               .eq('user_id', str(user_id))
               .eq('provider', provider.lower().strip())
               .eq('is_active', True)
               .limit(1)
               .execute())
        return res.data[0] if res.data else None
    except Exception as exc:
        logging.warning(f'[supabase] get_user_ai_key error: {exc}')
        return None


def set_user_ai_key(user_id: str, provider: str, key_ciphertext: str, key_hint: str = "") -> bool:
    """Upsert encrypted BYOK key for user_id and provider."""
    client = init_supabase()
    if not client or not user_id or not key_ciphertext:
        return False
    try:
        clean_provider = provider.lower().strip()
        row = {
            'user_id': str(user_id),
            'provider': clean_provider,
            'key_ciphertext': key_ciphertext,
            'key_hint': key_hint or (f"{clean_provider}_key"),
            'is_active': True,
            'updated_at': datetime.now(timezone.utc).isoformat()
        }
        client.table('user_ai_keys').upsert(row, on_conflict='user_id,provider').execute()
        return True
    except Exception as exc:
        logging.error(f'[supabase] set_user_ai_key error: {exc}')
        return False


def delete_user_ai_key(user_id: str, provider: str) -> bool:
    """Delete a user's stored BYOK key for a given provider."""
    client = init_supabase()
    if not client or not user_id:
        return False
    try:
        client.table('user_ai_keys').delete().eq('user_id', str(user_id)).eq('provider', provider.lower().strip()).execute()
        return True
    except Exception as exc:
        logging.error(f'[supabase] delete_user_ai_key error: {exc}')
        return False


def list_user_ai_keys(user_id: str) -> list[dict]:
    """List configured keys for user_id without exposing ciphertext."""
    client = init_supabase()
    if not client or not user_id:
        return []
    try:
        res = (client.table('user_ai_keys')
               .select('provider, key_hint, is_active, created_at, updated_at')
               .eq('user_id', str(user_id))
               .order('created_at', desc=True)
               .execute())
        return res.data or []
    except Exception as exc:
        logging.warning(f'[supabase] list_user_ai_keys error: {exc}')
        return []



# ── Tarika Persistent Chat History Helpers ────────────────────────────────────

# In-memory backup store for seamless fallback
_AI_LOCAL_CONVOS = {}
_AI_LOCAL_MSGS = {}


def list_ai_conversations(user_id: str, limit: int = 20, offset: int = 0) -> List[Dict[str, Any]]:
    """List conversations for an authenticated user, newest first."""
    if not user_id:
        return []
    client = init_supabase_admin() or init_supabase()
    if client:
        try:
            res = client.table('ai_conversations')\
                .select('*')\
                .eq('user_id', user_id)\
                .eq('status', 'active')\
                .order('last_message_at', desc=True)\
                .range(offset, offset + limit - 1)\
                .execute()
            if res.data:
                return res.data
        except Exception as exc:
            log.debug(f"ai_conversations query fallback: {exc}")

    # Fallback to local memory
    user_convos = [c for c in _AI_LOCAL_CONVOS.values() if c.get('user_id') == user_id and c.get('status') != 'deleted']
    user_convos.sort(key=lambda x: x.get('last_message_at') or x.get('created_at') or '', reverse=True)
    return user_convos[offset:offset + limit]


def get_or_create_ai_conversation(user_id: str, conversation_id: Optional[str] = None, title: Optional[str] = None, context_type: Optional[str] = None, context_id: Optional[str] = None) -> Dict[str, Any]:
    """Retrieve an existing conversation (with ownership check) or create a new one."""
    if not user_id:
        return {}
    client = init_supabase_admin() or init_supabase()
    now_iso = datetime.utcnow().isoformat()

    if conversation_id:
        if client:
            try:
                res = client.table('ai_conversations').select('*').eq('id', conversation_id).eq('user_id', user_id).single().execute()
                if res.data:
                    return res.data
            except Exception:
                pass
        if conversation_id in _AI_LOCAL_CONVOS and _AI_LOCAL_CONVOS[conversation_id].get('user_id') == user_id:
            return _AI_LOCAL_CONVOS[conversation_id]

    # Create new conversation
    import uuid
    new_id = str(uuid.uuid4())
    convo_title = (title or "New Conversation").strip()[:80]
    payload = {
        'id': new_id,
        'user_id': user_id,
        'title': convo_title,
        'created_at': now_iso,
        'updated_at': now_iso,
        'last_message_at': now_iso,
        'current_context_type': context_type or 'general',
        'current_context_id': context_id or None,
        'status': 'active'
    }

    if client:
        try:
            res = client.table('ai_conversations').insert(payload).execute()
            if res.data and len(res.data) > 0:
                _AI_LOCAL_CONVOS[new_id] = res.data[0]
                return res.data[0]
        except Exception as exc:
            log.debug(f"ai_conversations insert fallback: {exc}")

    _AI_LOCAL_CONVOS[new_id] = payload
    return payload


def get_ai_conversation_messages(user_id: str, conversation_id: str, limit: int = 50) -> List[Dict[str, Any]]:
    """Retrieve ordered messages for a conversation after verifying user ownership."""
    if not user_id or not conversation_id:
        return []
    client = init_supabase_admin() or init_supabase()
    if client:
        try:
            # Verify ownership
            convo = client.table('ai_conversations').select('id').eq('id', conversation_id).eq('user_id', user_id).execute()
            if convo.data:
                res = client.table('ai_messages')\
                    .select('*')\
                    .eq('conversation_id', conversation_id)\
                    .order('created_at', desc=False)\
                    .limit(limit)\
                    .execute()
                if res.data is not None:
                    return res.data
        except Exception as exc:
            log.debug(f"ai_messages query fallback: {exc}")

    if conversation_id in _AI_LOCAL_CONVOS and _AI_LOCAL_CONVOS[conversation_id].get('user_id') == user_id:
        return _AI_LOCAL_MSGS.get(conversation_id, [])
    return []


def save_ai_message(conversation_id: str, user_id: str, role: str, content: str, model: Optional[str] = None, tool_actions: Optional[List] = None, context_snapshot: Optional[Dict] = None) -> Dict[str, Any]:
    """Persist a message into the conversation."""
    import uuid
    msg_id = str(uuid.uuid4())
    now_iso = datetime.utcnow().isoformat()
    msg_payload = {
        'id': msg_id,
        'conversation_id': conversation_id,
        'role': role,
        'content': content,
        'created_at': now_iso,
        'message_status': 'sent',
        'model': model or 'default',
        'tool_calls': tool_actions or [],
        'context_snapshot': context_snapshot or {}
    }

    client = init_supabase_admin() or init_supabase()
    if client:
        try:
            client.table('ai_messages').insert(msg_payload).execute()
            client.table('ai_conversations').update({
                'last_message_at': now_iso,
                'updated_at': now_iso
            }).eq('id', conversation_id).eq('user_id', user_id).execute()
        except Exception as exc:
            log.debug(f"ai_messages insert fallback: {exc}")

    if conversation_id not in _AI_LOCAL_MSGS:
        _AI_LOCAL_MSGS[conversation_id] = []
    _AI_LOCAL_MSGS[conversation_id].append(msg_payload)

    if conversation_id in _AI_LOCAL_CONVOS:
        _AI_LOCAL_CONVOS[conversation_id]['last_message_at'] = now_iso
        _AI_LOCAL_CONVOS[conversation_id]['updated_at'] = now_iso

    return msg_payload


def update_ai_conversation_title(user_id: str, conversation_id: str, title: str) -> bool:
    """Rename a conversation."""
    new_title = (title or "").strip()[:80]
    if not new_title or not user_id:
        return False
    client = init_supabase_admin() or init_supabase()
    if client:
        try:
            client.table('ai_conversations').update({'title': new_title}).eq('id', conversation_id).eq('user_id', user_id).execute()
        except Exception:
            pass
    if conversation_id in _AI_LOCAL_CONVOS and _AI_LOCAL_CONVOS[conversation_id].get('user_id') == user_id:
        _AI_LOCAL_CONVOS[conversation_id]['title'] = new_title
        return True
    return True


def delete_ai_conversation(user_id: str, conversation_id: str) -> bool:
    """Soft/hard delete a conversation."""
    if not user_id or not conversation_id:
        return False
    client = init_supabase_admin() or init_supabase()
    if client:
        try:
            client.table('ai_conversations').update({'status': 'deleted'}).eq('id', conversation_id).eq('user_id', user_id).execute()
        except Exception:
            pass
    if conversation_id in _AI_LOCAL_CONVOS and _AI_LOCAL_CONVOS[conversation_id].get('user_id') == user_id:
        _AI_LOCAL_CONVOS[conversation_id]['status'] = 'deleted'
        _AI_LOCAL_MSGS.pop(conversation_id, None)
        return True
    return True
