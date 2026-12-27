#!/usr/bin/env python3
"""
Clean and standardize `abhihub.documents.title`:
1. Strip repeated `(CODE) - CODE` -> `- CODE`
2. Remove `Unknown` / `Unknown Subject` artifacts
3. Rebuild clean canonical titles using linked `subjects` (`name`, `subject_code`),
   `document_category`, `exam_type`, `search_year`, `departments.abbreviation`, and `colleges.abbreviation`
   for auto-generated titles.
"""
import os
import re
import sys
from typing import Any, Dict, List

from dotenv import load_dotenv

load_dotenv()
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from methods.supabase_helper import init_supabase, init_supabase_admin


def fetch_all(db, table: str, cols: str) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    off = 0
    while True:
        b = db.table(table).select(cols).order("id").range(off, off + 999).execute().data or []
        rows.extend(b)
        if len(b) < 1000:
            break
        off += 1000
    return rows


def clean_title_str(title: str) -> str:
    t = re.sub(r"\s+", " ", (title or "").strip())
    # Remove repeated (CODE) - CODE -> - CODE
    t = re.sub(r"\(([A-Za-z0-9/_-]+)\)\s*-\s*\1\b", r"- \1", t, flags=re.I)
    # Remove standalone 'Unknown' / 'Unknown Subject'
    t = re.sub(r"\bUnknown\s+Subject\b", "", t, flags=re.I)
    t = re.sub(r"\bUnknown\b", "", t, flags=re.I)
    # Collapse leftover empty dashes or spaces
    t = re.sub(r"\s*\(\s*\)\s*", " ", t)
    t = re.sub(r"(?:\s*-\s*){2,}", " - ", t)
    t = re.sub(r"^\s*-\s*|\s*-\s*$", "", t)
    return re.sub(r"\s+", " ", t).strip()


def main():
    db = init_supabase_admin() or init_supabase()
    if not db:
        raise RuntimeError("Supabase client initialization failed.")

    docs = fetch_all(
        db,
        "documents",
        "id, title, document_category, exam_type, search_year, subject_id, department_id, college_id",
    )
    subjects = {s["id"]: s for s in fetch_all(db, "subjects", "id, name, subject_code")}
    depts = {d["id"]: d for d in fetch_all(db, "departments", "id, abbreviation, name")}
    colleges = {c["id"]: c for c in fetch_all(db, "colleges", "id, abbreviation, name")}

    updated = 0
    for idx, d in enumerate(docs, 1):
        orig = d.get("title") or ""
        subj = subjects.get(d.get("subject_id"))
        dept = depts.get(d.get("department_id"))
        col = colleges.get(d.get("college_id"))

        # Check if title is auto-generated template or has noise
        is_template = bool(
            re.search(r"-\s*(Papers|Notes|Practical|Syllabus|Question Bank|Assessment)\b", orig, re.I)
            or re.match(r"^(Papers|Notes|Practical|Syllabus|Question Bank)\s*-", orig, re.I)
            or re.search(r"\bunknown\b", orig, re.I)
            or re.search(r"\(([A-Za-z0-9]+)\)\s*-\s*\1\b", orig, re.I)
        )

        if is_template and subj and subj.get("name"):
            cat_label = (d.get("document_category") or "notes").replace("_", " ").title()
            parts = [subj["name"].strip()]
            if (subj.get("subject_code") or "").strip():
                parts.append(subj["subject_code"].strip())
            parts.append(cat_label)
            if (d.get("exam_type") or "").strip():
                parts.append(d["exam_type"].strip())
            if d.get("search_year"):
                parts.append(str(d["search_year"]))
            if dept and (dept.get("abbreviation") or dept.get("name")):
                parts.append((dept.get("abbreviation") or dept.get("name")).strip())
            if col and (col.get("abbreviation") or col.get("name")):
                parts.append((col.get("abbreviation") or col.get("name")).strip())
            new_title = " - ".join(parts)
        else:
            new_title = clean_title_str(orig)

        if new_title and new_title != orig:
            try:
                db.table("documents").update({"title": new_title}).eq("id", d["id"]).execute()
                updated += 1
            except Exception:
                pass

        if idx % 500 == 0:
            print(f"Progress: {idx}/{len(docs)} (updated={updated})...")

    print(f"Title cleanup complete: {updated} titles updated.")


if __name__ == "__main__":
    main()
