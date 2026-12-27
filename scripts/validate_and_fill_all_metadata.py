#!/usr/bin/env python3
"""
Final validation & backfill across `abhihub.documents`, `abhihub.document_ocr`,
`abhihub.subjects`, and `abhihub.college_subjects`:
1. Fill remaining `documents.exam_type` (`MSE1`, `MSE2`, `ESE`, `REEXAM`) from
   `document_ocr.extracted_text`, `file_url`, `title`, and `description`.
2. Fill remaining `documents.search_year`, `search_code`, `search_title`.
3. Fill `subjects.semester` from `college_subjects.semester_no` and `documents.description`.
"""
import collections
import json
import os
import re
import sys
from typing import Any, Dict, List, Optional, Set

from dotenv import load_dotenv

load_dotenv()
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from methods.supabase_helper import init_supabase, init_supabase_admin

ROMAN_TO_INT = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6, "VII": 7, "VIII": 8}


def fetch_all(db, table: str, cols: str, order_col: str = "id") -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    off = 0
    while True:
        b = db.table(table).select(cols).order(order_col).range(off, off + 999).execute().data or []
        rows.extend(b)
        if len(b) < 1000:
            break
        off += 1000
    return rows


def infer_exam_type(blob: str) -> Optional[str]:
    clean = re.sub(r"[_\-/]+", " ", blob).lower()
    if re.search(r"\b(cae\s*1|cae\s*i\b|mse\s*1|ms\s*1\b|mt\s*1\b|mid\s*sem\s*1|first\s+sessional|test\s*1\b)\b", clean):
        return "MSE1"
    if re.search(r"\b(cae\s*2|cae\s*ii\b|mse\s*2|ms\s*2\b|mt\s*2\b|mid\s*sem\s*2|second\s+sessional|test\s*2\b)\b", clean):
        return "MSE2"
    if re.search(r"\b(vacation|summer\s+term|re\s*exam|supplementary|makeup)\b", clean):
        return "REEXAM"
    if re.search(r"\b(end\s+sem(?:ester)?|ese\d?|term\s+examination|regular\s+exam)\b", clean):
        return "ESE"
    if re.search(r"\b(mid\s+sem|unit\s+test|sessional|cae)\b", clean):
        return "MSE1"
    return None


def main():
    db = init_supabase_admin() or init_supabase()
    if not db:
        raise RuntimeError("Supabase client initialization failed.")

    docs = fetch_all(
        db,
        "documents",
        "id, title, file_url, document_category, exam_type, subject_id, search_year, search_code, search_title, description",
    )
    ocr_rows = fetch_all(db, "document_ocr", "file_id, url, extracted_text", order_col="file_id")
    subjs = fetch_all(db, "subjects", "id, name, subject_code, semester, is_active")
    cs_rows = fetch_all(db, "college_subjects", "id, subject_id, semester_no")

    ocr_by_id: Dict[str, str] = {}
    ocr_by_url: Dict[str, str] = {}
    for o in ocr_rows:
        t = (o.get("extracted_text") or "").strip()
        if t:
            if o.get("file_id"):
                ocr_by_id[o["file_id"]] = t
            if o.get("url"):
                ocr_by_url[o["url"].strip()] = t

    sub_by_id = {s["id"]: s for s in subjs}

    # 1. Enrich documents (exam_type, search_year, search_code, search_title)
    doc_stats = {"exam_filled": 0, "year_filled": 0, "search_code_filled": 0, "search_title_filled": 0}
    subj_sems_from_docs: Dict[str, Set[int]] = collections.defaultdict(set)

    for d in docs:
        upd: Dict[str, Any] = {}
        url_file = (d.get("file_url") or "").rsplit("/", 1)[-1]
        ocr_txt = ocr_by_id.get(d["id"]) or ocr_by_url.get((d.get("file_url") or "").strip(), "")
        blob = f"{url_file} {d.get('title') or ''} {ocr_txt[:1000]}"

        if not d.get("exam_type") and d.get("document_category") == "papers":
            et = infer_exam_type(blob)
            if et:
                upd["exam_type"] = et
                doc_stats["exam_filled"] += 1

        if not d.get("search_year"):
            m = re.search(r"\b(201[89]|202[0-6])\b", blob)
            if m:
                upd["search_year"] = int(m.group(1))
                doc_stats["year_filled"] += 1

        sid = d.get("subject_id")
        subj = sub_by_id.get(sid) if sid else None
        if subj:
            if not (d.get("search_code") or "").strip() and (subj.get("subject_code") or "").strip():
                upd["search_code"] = subj["subject_code"].strip().upper()
                doc_stats["search_code_filled"] += 1
            if not (d.get("search_title") or "").strip() and (d.get("title") or "").strip():
                upd["search_title"] = d["title"].strip().lower()
                doc_stats["search_title_filled"] += 1

        desc = (d.get("description") or "").strip()
        if sid and desc.startswith("{"):
            try:
                obj = json.loads(desc)
                for sv in (obj.get("semesters") or []):
                    if str(sv).isdigit() and 1 <= int(sv) <= 8:
                        subj_sems_from_docs[sid].add(int(sv))
                    elif str(sv).upper() in ROMAN_TO_INT:
                        subj_sems_from_docs[sid].add(ROMAN_TO_INT[str(sv).upper()])
                s_one = obj.get("semester")
                if s_one and str(s_one).isdigit() and 1 <= int(s_one) <= 8:
                    subj_sems_from_docs[sid].add(int(s_one))
            except Exception:
                pass

        if upd:
            try:
                db.table("documents").update(upd).eq("id", d["id"]).execute()
            except Exception:
                pass

    # 2. Fill missing subjects.semester from college_subjects and documents
    subj_sems_from_cs: Dict[str, Set[int]] = collections.defaultdict(set)
    for c in cs_rows:
        sid = c.get("subject_id")
        sno = c.get("semester_no")
        if sid and sno and 1 <= int(sno) <= 8:
            subj_sems_from_cs[sid].add(int(sno))

    sem_filled = 0
    for s in subjs:
        if not s.get("is_active") or s.get("semester"):
            continue
        sems = sorted(subj_sems_from_cs.get(s["id"], set()) | subj_sems_from_docs.get(s["id"], set()))
        if sems:
            try:
                db.table("subjects").update({"semester": sems}).eq("id", s["id"]).execute()
                sem_filled += 1
            except Exception:
                pass

    print("Documents enrichment:", doc_stats)
    print("Subjects semester filled:", sem_filled)


if __name__ == "__main__":
    main()
