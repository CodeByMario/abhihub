#!/usr/bin/env python3
"""
Insert missing `abhihub.document_ocr` rows into `abhihub.documents`
and populate all metadata (`subject_id`, `department_id`, `college_id`,
`title`, `document_category`, `exam_type`, `search_year`, `search_text`,
`storage_provider`, `file_type`) from `extracted_text` and `url`.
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

GHRCE_ID = "87928d20-edb3-4185-94e3-b0678470e850"
AI_DEPT_ID = "900531a4-9337-4ef8-88d5-e0001531a4ce"
DEFAULT_UPLOADER_ID = "e53e385c-da0e-4357-9ec3-40f277176e12"

CODE_RE = re.compile(r"\b([A-Za-z]{2,6}\d{2,4}[A-Za-z0-9]{0,3})\b")
OCR_PREFIX_RE = re.compile(r"^(?:Hy|Li|Cf|Ra|Ctf|Cr|Tr|Pa|Cy|Or|Sans|Nagour|Set|Iet|Ct|Lie)\s+", re.I)
STOPWORDS = {"and", "of", "in", "for", "to", "the", "a", "an", "with", "using", "on", "its", "from", "by", "as"}


def norm(val: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (val or "").lower())


def make_abbr(name: str) -> str:
    words = [w for w in re.split(r"[^A-Za-z0-9]+", name) if w]
    sig = [w for w in words if w.lower() not in STOPWORDS] or words
    return ("".join(w[0].upper() for w in sig[:6]) or "SUB")[:10]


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
    h = blob.lower()
    if re.search(r"\b(cae[\s\-_:]*1|cae[\s\-_:]*i\b|mse[\s\-_:]*1|ms1\b|first\s+sessional)\b", h):
        return "CAE-1"
    if re.search(r"\b(cae[\s\-_:]*2|cae[\s\-_:]*ii\b|mse[\s\-_:]*2|ms2\b|second\s+sessional)\b", h):
        return "CAE-2"
    if re.search(r"\b(vacation|summer\s+term|re[\s\-]?exam|supplementary)\b", h):
        return "Re-Exam"
    if re.search(r"\b(end\s+sem(?:ester)?|ese\b|term\s+examination)\b", h):
        return "ESE"
    if re.search(r"\b(mid\s+sem|unit\s+test|sessional)\b", h):
        return "Mid Sem"
    return None


def infer_year(blob: str) -> Optional[int]:
    m = re.search(r"\b(201[89]|202[0-6])\b", blob)
    return int(m.group(1)) if m else None


def extract_subject_from_url(url_file: str) -> str:
    base = url_file.rsplit(".", 1)[0]
    # Remove cloudinary random suffix like _v9k7vs
    base = re.sub(r"_[a-z0-9]{6}$", "", base, flags=re.I)
    # Cut at Term_Examination / Vacation / Year / CAE
    base = re.split(r"(?:_?(?:Vacation|Summer|Term_Examination|CAE\d|MSE\d|MS\d|_20\d{2}))", base, maxsplit=1, flags=re.I)[0]
    base = base.replace("_", " ").strip(" -")
    base = OCR_PREFIX_RE.sub("", base).strip()
    return re.sub(r"\s+", " ", base)


def main():
    db = init_supabase_admin() or init_supabase()
    if not db:
        raise RuntimeError("Supabase client initialization failed.")

    docs = fetch_all(db, "documents", "id, file_url")
    doc_ids = {d["id"] for d in docs}
    doc_urls = {(d.get("file_url") or "").strip() for d in docs if d.get("file_url")}

    ocr_rows = fetch_all(db, "document_ocr", "file_id, url, extracted_text, status", order_col="file_id")
    missing = []
    seen_urls = set(doc_urls)
    for o in ocr_rows:
        u = (o.get("url") or "").strip()
        if o["file_id"] not in doc_ids and u and u not in seen_urls:
            seen_urls.add(u)
            missing.append(o)

    print(f"Missing unique document_ocr rows to insert: {len(missing)}")

    subjects = fetch_all(db, "subjects", "id, department_id, name, subject_code, abbreviation, is_active")
    aliases = fetch_all(db, "subject_aliases", "subject_id, alias")
    depts = {d["id"]: d for d in fetch_all(db, "departments", "id, abbreviation, name")}
    colleges = {c["id"]: c for c in fetch_all(db, "colleges", "id, abbreviation, name")}

    code_map: Dict[str, Dict[str, Any]] = {}
    name_map: Dict[str, Dict[str, Any]] = {}
    abbr_map: Dict[str, Dict[str, Any]] = {}
    sub_by_id = {s["id"]: s for s in subjects}

    def idx_sub(s: Dict[str, Any]):
        cn = norm(s.get("subject_code") or "")
        nn = norm(s.get("name") or "")
        ab = norm(s.get("abbreviation") or "")
        if cn and len(cn) >= 4:
            code_map.setdefault(cn, s)
        if nn and len(nn) >= 5:
            name_map.setdefault(nn, s)
        if ab and len(ab) >= 2:
            abbr_map.setdefault(ab, s)

    for s in subjects:
        if s.get("is_active"):
            idx_sub(s)
    for a in aliases:
        s = sub_by_id.get(a.get("subject_id"))
        if s and s.get("is_active"):
            an = norm(a.get("alias") or "")
            if an and len(an) >= 4:
                code_map.setdefault(an, s)

    to_insert: List[Dict[str, Any]] = []
    created_subjs = 0

    for o in missing:
        fid = o["file_id"]
        url = (o.get("url") or "").strip()
        url_file = url.rsplit("/", 1)[-1]
        ocr_txt = (o.get("extracted_text") or "").strip()
        header = f"{url_file} {ocr_txt[:900]}"

        # 1. Resolve subject
        subj = None
        cand_codes = []
        for src in (url_file.replace("_", " "), ocr_txt[:600]):
            for m in CODE_RE.findall(src):
                up = m.upper()
                if not re.fullmatch(r"(20\d{2}|CAE\d|MSE\d|MS\d|IMG\d+|WA\d+|UNKNOWN)", up):
                    cand_codes.append(up)

        for c in cand_codes:
            if norm(c) in code_map:
                subj = code_map[norm(c)]
                break

        url_subj_name = extract_subject_from_url(url_file)
        if not subj and url_subj_name:
            nn = norm(url_subj_name)
            if nn in name_map:
                subj = name_map[nn]
            elif nn in abbr_map:
                subj = abbr_map[nn]

        if not subj and cand_codes:
            chosen_code = cand_codes[0]
            final_name = url_subj_name if len(url_subj_name) >= 3 and "unknown" not in url_subj_name.lower() else f"Subject {chosen_code}"
            try:
                ins = db.table("subjects").insert({
                    "department_id": AI_DEPT_ID,
                    "name": final_name,
                    "subject_code": chosen_code,
                    "abbreviation": make_abbr(final_name),
                    "semester": [],
                    "aliases": [],
                    "is_active": True,
                }).execute()
                subj = ins.data[0]
                sub_by_id[subj["id"]] = subj
                idx_sub(subj)
                created_subjs += 1
            except Exception:
                res = db.table("subjects").select("id, department_id, name, subject_code").ilike("subject_code", chosen_code).limit(1).execute()
                if res.data:
                    subj = res.data[0]

        sid = subj["id"] if subj else None
        dept_id = (subj.get("department_id") if subj else None) or AI_DEPT_ID
        col_id = GHRCE_ID

        exam_type = infer_exam_type(header)
        yr = infer_year(header)
        cat = "notes" if "note" in url_file.lower() and not exam_type else "papers"

        dept = depts.get(dept_id)
        col = colleges.get(col_id)
        if subj:
            parts = [subj["name"].strip()]
            if (subj.get("subject_code") or "").strip():
                parts.append(subj["subject_code"].strip())
            parts.append(cat.title())
        else:
            parts = [url_subj_name or "Study Material", cat.title()]
        if exam_type:
            parts.append(exam_type)
        if yr:
            parts.append(str(yr))
        if dept and (dept.get("abbreviation") or dept.get("name")):
            parts.append((dept.get("abbreviation") or dept.get("name")).strip())
        if col and (col.get("abbreviation") or col.get("name")):
            parts.append((col.get("abbreviation") or col.get("name")).strip())
        title = " - ".join(parts)

        ext = url_file.rsplit(".", 1)[-1].lower() if "." in url_file else "pdf"
        ftype = "image" if ext in ("webp", "jpg", "jpeg", "png", "gif") else "pdf"
        provider = "cloudinary" if "cloudinary.com" in url.lower() else "firebase"
        snippet = re.sub(r"\s+", " ", ocr_txt[:400]).strip().lower()
        search_text = f"{title.lower()} {snippet}".strip()

        to_insert.append({
            "id": fid,
            "uploader_id": DEFAULT_UPLOADER_ID,
            "college_id": col_id,
            "department_id": dept_id,
            "subject_id": sid,
            "title": title,
            "document_category": cat,
            "file_url": url,
            "storage_provider": provider,
            "file_type": ftype,
            "status": "approved",
            "exam_type": exam_type,
            "search_year": yr,
            "search_text": search_text,
        })

    inserted = 0
    for i in range(0, len(to_insert), 50):
        batch = to_insert[i : i + 50]
        try:
            res = db.table("documents").insert(batch).execute()
            inserted += len(res.data or [])
        except Exception:
            for row in batch:
                try:
                    db.table("documents").insert(row).execute()
                    inserted += 1
                except Exception:
                    pass

    print(f"Restore complete: inserted={inserted}, created_subjects={created_subjs}")


if __name__ == "__main__":
    main()
