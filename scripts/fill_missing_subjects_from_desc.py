#!/usr/bin/env python3
"""
Fill missing `subject_id` (and `search_year`) in `abhihub.documents`
using structured JSON / text in `documents.description`.
Matches existing `subjects` / `subject_aliases` / `abbreviation`,
and creates missing canonical subjects when a valid `subject_code` exists.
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
OCR_PREFIX_RE = re.compile(r"^(?:Li|Cf|Ra|Ctf|Cr|Tr|Pa|Cy|Or|Sans|Nagour|Set|Iet)\s+", re.I)


def norm(val: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (val or "").lower())


def make_abbr(name: str) -> str:
    words = [w for w in re.split(r"[^A-Za-z0-9]+", name) if w]
    sig = [w for w in words if w.lower() not in STOPWORDS] or words
    abbr = "".join(w[0].upper() for w in sig[:6])
    return abbr[:10] if abbr else "SUB"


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


def parse_desc(desc: str) -> Dict[str, Any]:
    if not desc:
        return {}
    s = desc.strip()
    if s.startswith("{"):
        try:
            obj = json.loads(s)
            if isinstance(obj, dict):
                return obj
        except Exception:
            pass
    return {"text_description": s}


def clean_subj_name(raw: str, code: str) -> str:
    s = re.sub(r"\([^)]*\)", "", raw or "")
    s = re.sub(r"\bUnknown\s+Subject\b", "", s, flags=re.I)
    s = re.sub(r"\bUnknown\b", "", s, flags=re.I)
    s = re.sub(r"\bSet\s+Question\b", "", s, flags=re.I)
    s = OCR_PREFIX_RE.sub("", s.strip())
    s = re.sub(r"\s+", " ", s).strip(" -_")
    if len(s) < 3:
        return f"Subject {code}" if code else ""
    return s


def main():
    db = init_supabase_admin() or init_supabase()
    if not db:
        raise RuntimeError("Supabase client initialization failed.")

    docs = []
    off = 0
    while True:
        b = (
            db.table("documents")
            .select("id, title, description, department_id, search_year")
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

    print(f"Docs with null subject_id: {len(docs)}")

    subjects = fetch_all(db, "subjects", "id, department_id, name, subject_code, abbreviation, is_active")
    aliases = fetch_all(db, "subject_aliases", "subject_id, alias")

    code_map: Dict[str, List[Dict[str, Any]]] = collections.defaultdict(list)
    name_map: Dict[str, List[Dict[str, Any]]] = collections.defaultdict(list)
    abbr_map: Dict[str, List[Dict[str, Any]]] = collections.defaultdict(list)
    sub_by_id = {s["id"]: s for s in subjects}

    def index_subject(s: Dict[str, Any]):
        cn = norm(s.get("subject_code") or "")
        nn = norm(s.get("name") or "")
        ab = norm(s.get("abbreviation") or "")
        if cn:
            code_map[cn].append(s)
        if nn:
            name_map[nn].append(s)
        if ab:
            abbr_map[ab].append(s)

    for s in subjects:
        if s.get("is_active"):
            index_subject(s)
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

    stats = {"matched_existing": 0, "created_subjects": 0, "year_filled": 0, "unmatched": 0}

    for idx, d in enumerate(docs, 1):
        meta = parse_desc(d.get("description") or "")
        dept_id = d.get("department_id")
        raw_code = (meta.get("subject_code") or "").strip().upper()
        raw_subj = (meta.get("subject") or "").strip()
        raw_yr = str(meta.get("year") or "").strip()

        if not raw_code and raw_subj:
            m = re.search(r"\(([A-Z0-9]{4,14})\)", raw_subj)
            if m:
                raw_code = m.group(1)

        clean_name = clean_subj_name(raw_subj, raw_code)
        cn = norm(raw_code)
        nn = norm(clean_name)
        nn_raw = norm(re.sub(r"\([^)]*\)", "", raw_subj))

        sid: Optional[str] = None
        if cn and cn in code_map:
            sid = pick(code_map[cn], dept_id)
        elif nn and nn in name_map:
            sid = pick(name_map[nn], dept_id)
        elif nn_raw and nn_raw in name_map:
            sid = pick(name_map[nn_raw], dept_id)
        elif nn_raw and nn_raw in abbr_map:
            sid = pick(abbr_map[nn_raw], dept_id)

        if sid:
            stats["matched_existing"] += 1
        elif raw_code and len(raw_code) >= 4 and re.search(r"\d", raw_code):
            # Create canonical subject for valid course code not yet in subjects
            sems = []
            for s_val in (meta.get("semesters") or []):
                if str(s_val).isdigit():
                    sems.append(int(s_val))
            payload = {
                "department_id": dept_id,
                "name": clean_name or f"Subject {raw_code}",
                "subject_code": raw_code,
                "abbreviation": make_abbr(clean_name or raw_code),
                "semester": sems,
                "aliases": [],
                "is_active": True,
            }
            try:
                ins = db.table("subjects").insert(payload).execute()
                created = ins.data[0]
                sid = created["id"]
                sub_by_id[sid] = created
                index_subject(created)
                stats["created_subjects"] += 1
            except Exception:
                # In case of race/unique conflict, look up by subject_code
                res = db.table("subjects").select("id").ilike("subject_code", raw_code).limit(1).execute()
                if res.data:
                    sid = res.data[0]["id"]
                    stats["matched_existing"] += 1

        updates: Dict[str, Any] = {}
        if sid:
            updates["subject_id"] = sid
        else:
            stats["unmatched"] += 1

        if not d.get("search_year") and re.fullmatch(r"20\d{2}", raw_yr):
            updates["search_year"] = int(raw_yr)
            stats["year_filled"] += 1

        if updates:
            try:
                db.table("documents").update(updates).eq("id", d["id"]).execute()
            except Exception:
                pass

        if idx % 200 == 0:
            print(f"Progress: {idx}/{len(docs)}...")

    print("Fill from description complete:", stats)


if __name__ == "__main__":
    main()
