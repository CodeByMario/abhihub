#!/usr/bin/env python3
"""
Use `abhihub.document_ocr.structured_json` as ground truth to verify and fix:
1. `documents.exam_type` (using `header.exam_type` and `header.max_marks`)
2. `documents.search_year` and `documents.academic_year` (using `header.year`)
3. `documents.subject_id` and `documents.search_code` (using `header.subject_code`)
4. `subjects.semester` (using `header.semester` when empty)
"""
import collections
import os
import re
import sys
from typing import Any, Dict, List

from dotenv import load_dotenv

load_dotenv()
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from methods.supabase_helper import init_supabase, init_supabase_admin


def norm(val: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (val or "").lower())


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


def main():
    db = init_supabase_admin() or init_supabase()
    if not db:
        raise RuntimeError("Supabase client initialization failed.")

    docs = fetch_all(
        db,
        "documents",
        "id, document_category, exam_type, search_year, academic_year, search_code, subject_id",
    )
    ocr_rows = fetch_all(db, "document_ocr", "file_id, structured_json", order_col="file_id")
    subjs = fetch_all(db, "subjects", "id, subject_code, semester, is_active")
    aliases = fetch_all(db, "subject_aliases", "subject_id, alias")

    ocr_map = {
        o["file_id"]: o["structured_json"]
        for o in ocr_rows
        if isinstance(o.get("structured_json"), dict) and o["structured_json"].get("header")
    }

    code_to_sid: Dict[str, str] = {}
    sub_by_id = {s["id"]: s for s in subjs}
    for s in subjs:
        if s.get("is_active") and s.get("subject_code"):
            code_to_sid.setdefault(norm(s["subject_code"]), s["id"])
    for a in aliases:
        s = sub_by_id.get(a.get("subject_id"))
        if s and s.get("is_active") and a.get("alias"):
            code_to_sid.setdefault(norm(a["alias"]), s["id"])

    stats = {"exam_fixed": 0, "year_fixed": 0, "subject_fixed": 0, "search_code_fixed": 0, "subj_sem_filled": 0}
    subj_sems: Dict[str, set] = collections.defaultdict(set)

    for idx, d in enumerate(docs, 1):
        sj = ocr_map.get(d["id"])
        if not sj:
            continue
        hdr = sj.get("header") or {}
        upd: Dict[str, Any] = {}

        # 1. Verify / fix exam_type for papers
        if d.get("document_category") == "papers":
            h_et = hdr.get("exam_type")
            h_marks = hdr.get("max_marks")
            cur_et = d.get("exam_type")

            target_et = None
            if h_et == "REEXAM":
                target_et = "REEXAM"
            elif h_marks == 50:
                target_et = "ESE"
            elif h_et in ("MSE1", "MSE2", "ESE"):
                target_et = h_et
            elif h_marks in (15, 20, 30) and cur_et in (None, "ESE"):
                target_et = "MSE1"

            if target_et and target_et != cur_et:
                upd["exam_type"] = target_et
                stats["exam_fixed"] += 1

        # 2. Verify / fill search_year & academic_year
        h_yr = hdr.get("year")
        if h_yr and isinstance(h_yr, int) and 2018 <= h_yr <= 2026:
            if not d.get("search_year") or d.get("search_year") != h_yr:
                upd["search_year"] = h_yr
                if not d.get("academic_year") or str(d.get("academic_year")).isdigit():
                    upd["academic_year"] = str(h_yr)
                stats["year_fixed"] += 1

        # 3. Fill missing subject_id & search_code
        sid = d.get("subject_id")
        h_code = (hdr.get("subject_code") or "").strip().upper()
        if not sid and h_code and norm(h_code) in code_to_sid:
            sid = code_to_sid[norm(h_code)]
            upd["subject_id"] = sid
            stats["subject_fixed"] += 1

        if not (d.get("search_code") or "").strip():
            resolved_code = (sub_by_id.get(sid, {}).get("subject_code") if sid else None) or h_code
            if resolved_code:
                upd["search_code"] = resolved_code
                stats["search_code_fixed"] += 1

        # Collect semester for subjects
        h_sem = hdr.get("semester")
        if sid and h_sem:
            if isinstance(h_sem, int) and 1 <= h_sem <= 8:
                subj_sems[sid].add(h_sem)
            elif isinstance(h_sem, list):
                for sv in h_sem:
                    if isinstance(sv, int) and 1 <= sv <= 8:
                        subj_sems[sid].add(sv)

        if upd:
            try:
                db.table("documents").update(upd).eq("id", d["id"]).execute()
            except Exception:
                pass

        if idx % 500 == 0:
            print(f"Progress: {idx}/{len(docs)}...")

    # 4. Fill empty subjects.semester from structured_json
    for sid, sems in subj_sems.items():
        s = sub_by_id.get(sid)
        if s and s.get("is_active") and not s.get("semester") and sems:
            try:
                db.table("subjects").update({"semester": sorted(sems)}).eq("id", sid).execute()
                stats["subj_sem_filled"] += 1
            except Exception:
                pass

    print("Sync from structured_json complete:", stats)


if __name__ == "__main__":
    main()
