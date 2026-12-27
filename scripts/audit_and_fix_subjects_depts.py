#!/usr/bin/env python3
"""
Audit and fix `departments`, `subjects`, and `college_subjects` in Supabase:
- Merge duplicate department CSE-AIML into CSE (AIML)
- Fix junk/typo subject names and missing abbreviations
- Reassign & remove/deactivate empty-code duplicates and synthetic duplicates
- Clean wrong aliases and ensure FK integrity
"""
import os
import re
import sys
from typing import Any, Dict, List

from dotenv import load_dotenv

load_dotenv()
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from methods.supabase_helper import init_supabase, init_supabase_admin

STOPWORDS = {"and", "of", "in", "for", "to", "the", "a", "an", "with", "using", "on", "its", "from", "by", "as"}

NAME_FIXES = {
    "Techinical Seminar": "Technical Seminar",
    "Data Visualiztion": "Data Visualization",
    "System Designe for IoT": "System Design for IoT",
    "Applied Mathmatics -2": "Applied Mathematics - 2",
    "Multidisciplin ary Minor - III": "Multidisciplinary Minor - III",
    "User Interface Design and User Experiance": "User Interface Design and User Experience",
}

BAD_ALIASES = {"Design Analysis and Algorithm", "UDIL201", "UNCSL202"}


def make_abbr(name: str) -> str:
    words = [w for w in re.split(r"[^A-Za-z0-9]+", name) if w]
    sig = [w for w in words if w.lower() not in STOPWORDS] or words
    abbr = "".join(w[0].upper() for w in sig[:6])
    return abbr[:10] if abbr else "SUB"


def fetch_all(db, table: str, cols: str) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    offset = 0
    while True:
        batch = db.table(table).select(cols).range(offset, offset + 999).execute().data or []
        rows.extend(batch)
        if len(batch) < 1000:
            break
        offset += 1000
    return rows


def has_any_refs(db, subject_id: str) -> bool:
    for tbl in ["documents", "college_subjects", "exam_schedules", "subject_units", "subject_outcomes", "subject_references", "subject_practicals"]:
        try:
            cnt = db.table(tbl).select("id", count="exact").eq("subject_id", subject_id).limit(1).execute().count
            if cnt and cnt > 0:
                return True
        except Exception:
            pass
    return False


def reassign_subject_refs(db, old_id: str, new_id: str):
    for tbl in ["documents", "exam_schedules", "subject_units", "subject_outcomes", "subject_references", "subject_practicals"]:
        try:
            db.table(tbl).update({"subject_id": new_id}).eq("subject_id", old_id).execute()
        except Exception:
            pass
    # college_subjects & subject_aliases may have unique constraints
    cs_rows = db.table("college_subjects").select("id").eq("subject_id", old_id).execute().data or []
    for row in cs_rows:
        try:
            db.table("college_subjects").update({"subject_id": new_id}).eq("id", row["id"]).execute()
        except Exception:
            pass
    try:
        db.table("subject_aliases").delete().eq("subject_id", old_id).execute()
    except Exception:
        pass


def main():
    db = init_supabase_admin() or init_supabase()
    if not db:
        raise RuntimeError("Supabase client initialization failed.")

    stats = {
        "dept_merged": 0,
        "names_fixed": 0,
        "abbr_filled": 0,
        "aliases_cleaned": 0,
        "subjects_merged_deleted": 0,
        "subjects_deactivated": 0,
    }

    # 1. Merge duplicate department CSE-AIML -> CSE (AIML)
    dup_dept = "31224684-4113-4b21-a1e7-5e7c69661063"
    canon_dept = "7896be22-5ffc-406a-819d-bbda243b9505"
    for tbl in ["subjects", "profiles", "exam_schedules"]:
        try:
            res = db.table(tbl).update({"department_id": canon_dept}).eq("department_id", dup_dept).execute()
            if res.data:
                stats["dept_merged"] += len(res.data)
        except Exception:
            pass
    cs_dup = db.table("college_subjects").select("id").eq("department_id", dup_dept).execute().data or []
    for r in cs_dup:
        try:
            db.table("college_subjects").update({"department_id": canon_dept}).eq("id", r["id"]).execute()
            stats["dept_merged"] += 1
        except Exception:
            pass
    db.table("departments").update({"is_active": False, "merged_into": canon_dept}).eq("id", dup_dept).execute()

    # 2. Fix "o" (UHUL303) -> Engineering Economics and Industrial Management
    db.table("subjects").update({
        "name": "Engineering Economics and Industrial Management",
        "abbreviation": "EEIM",
    }).eq("id", "be18c62a-d1bf-446f-bdea-cce3cb7726a7").execute()
    stats["names_fixed"] += 1

    # 3. Merge Brain Machine Interface (ELEC-BRAINMACHI) -> UNECL310
    reassign_subject_refs(db, "46b72e92-a9dc-490d-8adf-91856f2197ce", "88992ea7-1286-4108-b326-fc4688a08d17")
    db.table("subjects").delete().eq("id", "46b72e92-a9dc-490d-8adf-91856f2197ce").execute()
    stats["subjects_merged_deleted"] += 1

    # 4. Merge empty-code Digital Image Processing and Its Applications -> UNECLM313
    reassign_subject_refs(db, "aa950121-ad3c-4083-a398-3bcee18a8809", "3c4156fe-f5e0-4565-9038-d04c6cff7ec9")
    db.table("subjects").delete().eq("id", "aa950121-ad3c-4083-a398-3bcee18a8809").execute()
    stats["subjects_merged_deleted"] += 1

    # 5. Give Advanced Embedded Systems (19 docs) a proper code
    db.table("subjects").update({"subject_code": "AES-ETE"}).eq("id", "022ea43a-75a4-471b-867a-e018ee99ab08").execute()

    # 6. Delete 0-ref junk & deactivate doc-referenced junk
    for jid in ["7cc9024f-1bfc-4db9-a4bb-0930db3cddf5", "3e04c965-2834-4cb6-88c2-463b02b39122"]:
        if not has_any_refs(db, jid):
            db.table("subjects").delete().eq("id", jid).execute()
            stats["subjects_merged_deleted"] += 1

    for jid in [
        "0be990ca-74de-4494-8bcc-0ced35c4f2da",
        "5352071f-dcf4-4247-97fb-e643feaa5919",
        "f8ed6450-aa27-4f1f-9ac5-85c3fcfa92e7",
        "0484ed27-e15e-4eb8-b294-babeddd05012",
    ]:
        db.table("subjects").update({"is_active": False}).eq("id", jid).execute()
        stats["subjects_deactivated"] += 1

    # 7. Delete all remaining unreferenced empty-code subjects
    empty_subs = db.table("subjects").select("id, name, subject_code").or_("subject_code.is.null,subject_code.eq.").execute().data or []
    for s in empty_subs:
        if not has_any_refs(db, s["id"]):
            try:
                db.table("subject_aliases").delete().eq("subject_id", s["id"]).execute()
                db.table("subjects").delete().eq("id", s["id"]).execute()
                stats["subjects_merged_deleted"] += 1
            except Exception:
                pass

    # 8. Normalize names, fix typos, fill missing abbreviations, clean bad aliases
    all_subs = fetch_all(db, "subjects", "id, name, subject_code, abbreviation, aliases, is_active, merged_into")
    for s in all_subs:
        updates: Dict[str, Any] = {}
        raw_name = s.get("name") or ""
        clean_name = re.sub(r"\s+", " ", raw_name).strip()
        clean_name = NAME_FIXES.get(clean_name, clean_name)
        if clean_name != raw_name and clean_name:
            updates["name"] = clean_name
            stats["names_fixed"] += 1

        if not (s.get("abbreviation") or "").strip():
            updates["abbreviation"] = make_abbr(clean_name or raw_name)
            stats["abbr_filled"] += 1

        aliases = s.get("aliases") or []
        if isinstance(aliases, list):
            new_aliases = [a for a in aliases if a not in BAD_ALIASES]
            if len(new_aliases) != len(aliases):
                updates["aliases"] = new_aliases
                stats["aliases_cleaned"] += 1

        if s.get("merged_into") and s.get("is_active") is True:
            updates["is_active"] = False
            stats["subjects_deactivated"] += 1

        if updates:
            try:
                db.table("subjects").update(updates).eq("id", s["id"]).execute()
            except Exception:
                pass

    print("Audit & cleanup complete:", stats)


if __name__ == "__main__":
    main()
