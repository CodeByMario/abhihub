#!/usr/bin/env python3
"""
Use `abhihub.document_ocr` (`file_id` / `url` -> `extracted_text`) to fill missing
`subject_id`, `exam_type`, `search_year`, and `search_text` in `abhihub.documents`,
and normalize any remaining non-standard `exam_type` values.
"""
import collections
import os
import re
import sys
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv

load_dotenv()
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from methods.supabase_helper import init_supabase, init_supabase_admin

CODE_RE = re.compile(r"\b([A-Za-z]{2,6}\d{2,4}[A-Za-z0-9]{0,3})\b")

EXAM_CLEAN = {
    "end semester": "ESE",
    "end-sem (ese)": "ESE",
    "end semester examination": "ESE",
    "end-sem": "ESE",
    "end": "ESE",
    "vacation / summer term examination": "Re-Exam",
    "vacation examination": "Re-Exam",
    "medium": None,
    "other": None,
    "digital image processing": None,
    "elective ii/iv": None,
}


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


def infer_exam_from_ocr(header: str) -> Optional[str]:
    h = header.lower()
    if re.search(r"\b(cae[\s\-:]*1|cae[\s\-:]*i\b|mse[\s\-:]*1|mse[\s\-:]*i\b|first\s+sessional|test[\s\-:]*i\b)\b", h):
        return "CAE-1"
    if re.search(r"\b(cae[\s\-:]*2|cae[\s\-:]*ii\b|mse[\s\-:]*2|mse[\s\-:]*ii\b|second\s+sessional|test[\s\-:]*ii\b)\b", h):
        return "CAE-2"
    if re.search(r"\b(vacation|summer\s+term|re[\s\-]?exam|supplementary)\b", h):
        return "Re-Exam"
    if re.search(r"\b(end\s+sem(?:ester)?|ese\b|regular\s+term\s+exam)\b", h):
        return "ESE"
    if re.search(r"\b(mid\s+sem|unit\s+test|sessional)\b", h):
        return "Mid Sem"
    if re.search(r"\bterm\s+examination\b", h):
        return "ESE"
    return None


def infer_year_from_ocr(header: str) -> Optional[int]:
    m = re.search(r"\b(201[89]|202[0-6])\b", header)
    return int(m.group(1)) if m else None


def main():
    db = init_supabase_admin() or init_supabase()
    if not db:
        raise RuntimeError("Supabase client initialization failed.")

    docs = fetch_all(
        db,
        "documents",
        "id, title, file_url, document_category, exam_type, search_year, search_text, subject_id, department_id, college_id",
    )
    ocr_rows = fetch_all(db, "document_ocr", "file_id, url, extracted_text, status", order_col="file_id")
    print(f"Loaded {len(docs)} documents and {len(ocr_rows)} document_ocr rows.")

    ocr_by_id: Dict[str, str] = {}
    ocr_by_url: Dict[str, str] = {}
    for o in ocr_rows:
        txt = (o.get("extracted_text") or "").strip()
        if not txt:
            continue
        if o.get("file_id"):
            ocr_by_id[o["file_id"]] = txt
        if o.get("url"):
            ocr_by_url[o["url"].strip()] = txt

    subjects = fetch_all(db, "subjects", "id, department_id, name, subject_code, is_active")
    aliases = fetch_all(db, "subject_aliases", "subject_id, alias")
    depts = {d["id"]: d for d in fetch_all(db, "departments", "id, abbreviation, name")}
    colleges = {c["id"]: c for c in fetch_all(db, "colleges", "id, abbreviation, name")}

    code_map: Dict[str, List[Dict[str, Any]]] = collections.defaultdict(list)
    name_map: Dict[str, List[Dict[str, Any]]] = collections.defaultdict(list)
    sub_by_id = {s["id"]: s for s in subjects}

    for s in subjects:
        if not s.get("is_active"):
            continue
        cn = norm(s.get("subject_code") or "")
        nn = norm(s.get("name") or "")
        if cn and len(cn) >= 4:
            code_map[cn].append(s)
        if nn and len(nn) >= 6:
            name_map[nn].append(s)
    for a in aliases:
        s = sub_by_id.get(a.get("subject_id"))
        if s and s.get("is_active"):
            an = norm(a.get("alias") or "")
            if an and len(an) >= 4:
                code_map[an].append(s)

    def pick(cands: List[Dict[str, Any]], dept_id: str) -> str:
        for c in cands:
            if c.get("department_id") == dept_id:
                return c["id"]
        return cands[0]["id"]

    stats = {"ocr_matched": 0, "subj_filled": 0, "exam_fixed": 0, "year_filled": 0, "search_enriched": 0, "titles_rebuilt": 0}

    for idx, d in enumerate(docs, 1):
        did = d["id"]
        ocr_txt = ocr_by_id.get(did) or ocr_by_url.get((d.get("file_url") or "").strip(), "")
        if ocr_txt:
            stats["ocr_matched"] += 1
        header = ocr_txt[:900]
        updates: Dict[str, Any] = {}

        # 1. Fill missing subject_id from OCR header
        sid = d.get("subject_id")
        if not sid and header:
            for m in CODE_RE.findall(header):
                tn = norm(m)
                if tn in code_map:
                    sid = pick(code_map[tn], d.get("department_id"))
                    updates["subject_id"] = sid
                    stats["subj_filled"] += 1
                    break
            if not sid:
                hdr_norm = norm(header)
                for nn, cands in name_map.items():
                    if nn in hdr_norm:
                        sid = pick(cands, d.get("department_id"))
                        updates["subject_id"] = sid
                        stats["subj_filled"] += 1
                        break

        # 2. Fix noisy exam_type or infer missing exam_type from OCR
        et = d.get("exam_type")
        if et:
            et_low = et.strip().lower()
            if et_low in EXAM_CLEAN and EXAM_CLEAN[et_low] != et:
                updates["exam_type"] = EXAM_CLEAN[et_low]
                et = EXAM_CLEAN[et_low]
                stats["exam_fixed"] += 1
        if not et and header and d.get("document_category") == "papers":
            inferred = infer_exam_from_ocr(header)
            if inferred:
                updates["exam_type"] = inferred
                et = inferred
                stats["exam_fixed"] += 1

        # 3. Fill missing search_year from OCR
        yr = d.get("search_year")
        if not yr and header:
            inferred_yr = infer_year_from_ocr(header)
            if inferred_yr:
                updates["search_year"] = inferred_yr
                yr = inferred_yr
                stats["year_filled"] += 1

        # 4. Enrich empty/short search_text with OCR snippet
        cur_st = (d.get("search_text") or "").strip()
        if ocr_txt and len(cur_st) < 40:
            snippet = re.sub(r"\s+", " ", ocr_txt[:400]).strip().lower()
            updates["search_text"] = f"{cur_st} {snippet}".strip()
            stats["search_enriched"] += 1

        # 5. Rebuild generic title if subject_id is now known
        title = d.get("title") or ""
        if sid and re.match(r"^(Papers|Notes|Practical|Syllabus|Question Bank)\s*-", title, re.I):
            subj = sub_by_id.get(sid)
            if subj:
                dept = depts.get(d.get("department_id"))
                col = colleges.get(d.get("college_id"))
                parts = [subj["name"].strip()]
                if (subj.get("subject_code") or "").strip():
                    parts.append(subj["subject_code"].strip())
                parts.append((d.get("document_category") or "papers").replace("_", " ").title())
                if et and str(et).strip():
                    parts.append(str(et).strip())
                if yr:
                    parts.append(str(yr))
                if dept and (dept.get("abbreviation") or dept.get("name")):
                    parts.append((dept.get("abbreviation") or dept.get("name")).strip())
                if col and (col.get("abbreviation") or col.get("name")):
                    parts.append((col.get("abbreviation") or col.get("name")).strip())
                updates["title"] = " - ".join(parts)
                stats["titles_rebuilt"] += 1

        if updates:
            try:
                db.table("documents").update(updates).eq("id", did).execute()
            except Exception:
                pass

        if idx % 500 == 0:
            print(f"Progress: {idx}/{len(docs)}...")

    print("OCR enrichment complete:", stats)


if __name__ == "__main__":
    main()
