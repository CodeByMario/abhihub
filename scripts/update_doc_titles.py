"""Generate and update clean titles for all rows in Supabase `documents`."""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from methods.supabase_helper import init_supabase

CAT_MAP = {
    'papers': 'PYQ', 'paper': 'PYQ', 'pyq': 'PYQ',
    'notes': 'Notes', 'note': 'Notes',
    'practical': 'Practical', 'practicals': 'Practical',
    'syllabus': 'Syllabus', 'question_bank': 'Question Bank',
}


def _parse_desc(raw):
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str) and raw.strip().startswith('{'):
        try:
            return json.loads(raw)
        except Exception:
            pass
    return {}


def build_title(doc):
    desc = _parse_desc(doc.get('description'))
    subj_obj = doc.get('subjects') or {}
    col_obj = doc.get('colleges') or {}

    raw_subj = (subj_obj.get('name') or desc.get('subject') or doc.get('title') or 'Academic Resource').strip()
    subj = re.sub(r'\s*\([A-Z0-9-]{3,15}\)\s*$', '', raw_subj).strip()
    code = (desc.get('subject_code') or subj_obj.get('subject_code') or '').strip()
    head = f"{subj} ({code})" if code and code.lower() not in subj.lower() else subj

    cat_raw = (doc.get('document_category') or doc.get('file_type') or '').lower().strip()
    cat = CAT_MAP.get(cat_raw, cat_raw.title() if cat_raw else '')
    exam = (doc.get('exam_type') or '').strip()
    year = str(desc.get('year') or '').strip()
    if not re.fullmatch(r'20\d{2}', year):
        m = re.search(r'\b(20\d{2})\b', f"{doc.get('title', '')} {desc.get('text_description', '')}")
        year = m.group(1) if m else ''

    # Avoid repeating exam/cat if already in subject heading
    parts = [head]
    detail = ' '.join(p for p in [exam or cat, year] if p and p.lower() not in head.lower())
    if detail:
        parts.append(detail)
    abbr = (col_obj.get('abbreviation') or '').strip()
    if abbr and abbr.lower() not in head.lower():
        parts.append(abbr)
    return ' - '.join(parts)[:180]


def main(apply=False):
    client = init_supabase()
    if not client:
        raise RuntimeError('Supabase client unavailable')

    offset, page_size, updated, scanned = 0, 500, 0, 0
    while True:
        res = client.table('documents').select(
            'id, title, document_category, file_type, exam_type, description, subjects(name, subject_code), colleges(abbreviation)'
        ).range(offset, offset + page_size - 1).execute()
        rows = res.data or []
        if not rows:
            break
        for doc in rows:
            scanned += 1
            new_title = build_title(doc)
            if new_title and new_title != (doc.get('title') or '').strip():
                updated += 1
                if apply:
                    client.table('documents').update({'title': new_title}).eq('id', doc['id']).execute()
                elif updated <= 10:
                    print(f"[DRY-RUN] {doc.get('title')!r} -> {new_title!r}")
        offset += page_size
    print(f"{'Updated' if apply else 'Would update'} {updated} / {scanned} documents.")


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--apply', action='store_true', help='Write updated titles to Supabase')
    args = parser.parse_args()
    main(apply=args.apply)
