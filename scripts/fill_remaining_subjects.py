#!/usr/bin/env python3
"""
Resolve remaining `subject_id IS NULL` documents using:
1. Course codes in `description` text/JSON, `title`, and `file_url`
2. Workspace reference files (`data/ghrce_winter_2026_*.json`)
3. Cleaned subject names & abbreviations in `subjects` / `subject_aliases`
4. Rebuilds generic `'Papers - ...'` titles once linked.
"""
import collections
import json
import os
import re
import sys
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv

load_dotenv()
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from methods.supabase_helper import init_supabase, init_supabase_admin

STOPWORDS = {"and", "of", "in", "for", "to", "the", "a", "an", "with", "using", "on", "its", "from", "by", "as"}
OCR_PREFIX_RE = re.compile(r"^(?:Hy|Li|Cf|Ra|Ctf|Cr|Tr|Pa|Cy|Or|Sans|Nagour|Set|Iet|Ct|Lie)\s+", re.I)
CODE_RE = re.compile(r"\b([A-Za-z]{2,6}\d{2,4}[A-Za-z0-9]{0,3})\b")


def norm(val: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (val or "").lower())


def make_abbr(name: str) -> str:
    words = [w for w in re.split(r"[^A-Za-z0-9]+", name) if w]
    sig = [w for w in words if w.lower() not in STOPWORDS] or words
    return ("".join(w[0].upper() for w in sig[:6]) or "SUB")[:10]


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


def load_timetable_codes() -> Dict[str, str]:
    mapping: Dict[str, str] = {}
    for fname in ("data/ghrce_winter_2026_full_timetable.json", "data/ghrce_winter_2026_practical_timetable.json"):
        if not os.path.exists(fname):
            continue
        try:
            with open(fname, encoding="utf-8") as f:
                data = json.load(f)
            items = data if isinstance(data, list) else data.get("schedules", data.get("data", []))
            for it in items:
                if isinstance(it, dict):
                    c = (it.get("course_code") or it.get("subject_code") or "").strip().upper()
                    n = (it.get("course_name") or it.get("subject_name") or "").strip()
                    if c and n:
                        mapping[norm(c)] = n
        except Exception:
            pass
    return mapping


def clean_name(raw: str, code: str) -> str:
    s = re.sub(r"\([^)]*\)", "", raw or "")
    if code:
        s = re.sub(rf"\b{re.escape(code)}\b", "", s, flags=re.I)
    s = re.sub(r"\bUnknown\s+Subject\b|\bUnknown\b|\bOpen\s+Elective\s*-?[A-Z]?\b|\bElective\s+[IVX]+\b", "", s, flags=re.I)
    s = OCR_PREFIX_RE.sub("", s.strip())
    s = re.sub(r"\s+", " ", s).strip(" -_")
    return s if len(s) >= 3 else (f"Subject {code}" if code else "")


def main():
    db = init_supabase_admin() or init_supabase()
    if not db:
        raise RuntimeError("Supabase client initialization failed.")

    tt_codes = load_timetable_codes()
    docs = []
    off = 0
    while True:
        b = (
            db.table("documents")
            .select("id, title, file_url, description, document_category, exam_type, search_year, department_id, college_id")
            .is_("subject_id", "null")
            .order("id")
            .range(off, off + 999)
            .execute()
            .data
            or []
        )
        docs.extend(b)
        if len(b) < 1000:
            break
        off += 1000

    subjects = fetch_all(db, "subjects", "id, department_id, name, subject_code, abbreviation, is_active")
    aliases = fetch_all(db, "subject_aliases", "subject_id, alias")
    depts = {d["id"]: d for d in fetch_all(db, "departments", "id, abbreviation, name")}
    colleges = {c["id"]: c for c in fetch_all(db, "colleges", "id, abbreviation, name")}

    code_map: Dict[str, List[Dict[str, Any]]] = collections.defaultdict(list)
    name_map: Dict[str, List[Dict[str, Any]]] = collections.defaultdict(list)
    abbr_map: Dict[str, List[Dict[str, Any]]] = collections.defaultdict(list)
    sub_by_id = {s["id"]: s for s in subjects}

    def idx_sub(s: Dict[str, Any]):
        for key, m in ((norm(s.get("subject_code") or ""), code_map), (norm(s.get("name") or ""), name_map), (norm(s.get("abbreviation") or ""), abbr_map)):
            if key:
                m[key].append(s)

    for s in subjects:
        if s.get("is_active"):
            idx_sub(s)
    for a in aliases:
        s = sub_by_id.get(a.get("subject_id"))
        if s and s.get("is_active"):
            an = norm(a.get("alias") or "")
            if an:
                code_map[an].append(s)

    def pick(cands: List[Dict[str, Any]], dept_id: str) -> str:
        for c in cands:
            if c.get("department_id") == dept_id:
                return c["id"]
        return cands[0]["id"]

    stats = {"matched": 0, "created": 0, "titles_rebuilt": 0, "unmatched": 0}

    for d in docs:
        title = d.get("title") or ""
        desc = d.get("description") or ""
        url_file = (d.get("file_url") or "").rsplit("/", 1)[-1]
        dept_id = d.get("department_id")

        # Extract candidate codes from description, title, and URL filename
        cand_codes = []
        for src in (desc, title, url_file):
            for m in CODE_RE.findall(src):
                up = m.upper()
                if not re.fullmatch(r"(20\d{2}|CAE\d|MSE\d|IMG\d+|WA\d+|VOC\d*)", up):
                    cand_codes.append(up)

        # Extract candidate subject name from JSON or Official examination paper text
        raw_name = ""
        if desc.strip().startswith("{"):
            try:
                raw_name = (json.loads(desc).get("subject") or "").strip()
            except Exception:
                pass
        elif "Official examination paper for " in desc:
            m = re.search(r"Official examination paper for (.+?)(?:\(| from )", desc)
            if m:
                raw_name = m.group(1).strip()
        elif "Academic examination resource for " in desc:
            m = re.search(r"Academic examination resource for ([^.]+)", desc)
            if m:
                raw_name = m.group(1).strip()
        if not raw_name:
            raw_name = title.split(" - ")[0].strip()

        sid: Optional[str] = None
        chosen_code = cand_codes[0] if cand_codes else ""
        for c in cand_codes:
            if norm(c) in code_map:
                sid = pick(code_map[norm(c)], dept_id)
                chosen_code = c
                break

        cleaned = clean_name(raw_name, chosen_code)
        if not sid:
            for nm in (norm(cleaned), norm(re.sub(r"\([^)]*\)", "", raw_name))):
                if nm and nm in name_map:
                    sid = pick(name_map[nm], dept_id)
                    break
        if not sid:
            # Check abbreviation token before -CAE/-MSE
            abbr_tok = norm(re.split(r"[-_\s]", raw_name)[0])
            if abbr_tok and len(abbr_tok) >= 2 and abbr_tok in abbr_map:
                sid = pick(abbr_map[abbr_tok], dept_id)

        if sid:
            stats["matched"] += 1
        elif chosen_code:
            final_name = tt_codes.get(norm(chosen_code)) or cleaned or f"Subject {chosen_code}"
            try:
                ins = db.table("subjects").insert({
                    "department_id": dept_id,
                    "name": final_name,
                    "subject_code": chosen_code,
                    "abbreviation": make_abbr(final_name),
                    "semester": [],
                    "aliases": [],
                    "is_active": True,
                }).execute()
                created = ins.data[0]
                sid = created["id"]
                sub_by_id[sid] = created
                idx_sub(created)
                stats["created"] += 1
            except Exception:
                res = db.table("subjects").select("id").ilike("subject_code", chosen_code).limit(1).execute()
                if res.data:
                    sid = res.data[0]["id"]
                    stats["matched"] += 1

        if sid:
            updates: Dict[str, Any] = {"subject_id": sid}
            subj = sub_by_id.get(sid)
            if subj and re.match(r"^(Papers|Notes|Practical|Syllabus|Question Bank)\s*-", title, re.I):
                dept = depts.get(dept_id)
                col = colleges.get(d.get("college_id"))
                parts = [subj["name"].strip()]
                if (subj.get("subject_code") or "").strip():
                    parts.append(subj["subject_code"].strip())
                parts.append((d.get("document_category") or "papers").replace("_", " ").title())
                if (d.get("exam_type") or "").strip():
                    parts.append(d["exam_type"].strip())
                if d.get("search_year"):
                    parts.append(str(d["search_year"]))
                if dept and (dept.get("abbreviation") or dept.get("name")):
                    parts.append((dept.get("abbreviation") or dept.get("name")).strip())
                if col and (col.get("abbreviation") or col.get("name")):
                    parts.append((col.get("abbreviation") or col.get("name")).strip())
                updates["title"] = " - ".join(parts)
                stats["titles_rebuilt"] += 1
            db.table("documents").update(updates).eq("id", d["id"]).execute()
        else:
            stats["unmatched"] += 1

    print("Remaining subject_id fill complete:", stats)


if __name__ == "__main__":
    main()
