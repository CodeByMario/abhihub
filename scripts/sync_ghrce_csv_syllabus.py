#!/usr/bin/env python3
"""
Sync GHRCE Nagpur B.Tech AI / CSE(AI) / CSE(AIML) syllabus CSV into Supabase.
Deduplicates subjects globally in `abhihub.subjects`, links department curricula
in `abhihub.college_subjects`, and populates `subject_aliases`, `subject_units`,
`subject_outcomes`, `subject_references`, and `subject_practicals`.
"""
import csv
import os
import re
import sys
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from dotenv import load_dotenv

load_dotenv()
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from methods.supabase_helper import init_supabase, init_supabase_admin

GHRCE_COLLEGE_ID = "87928d20-edb3-4185-94e3-b0678470e850"
PROGRAM_TO_DEPT = {
    "B.Tech AI": "900531a4-9337-4ef8-88d5-e0001531a4ce",
    "B.Tech CSE (AI)": "6c098781-e0de-4482-b350-55a98f452d20",
    "B.Tech CSE (AI) - Course Book": "6c098781-e0de-4482-b350-55a98f452d20",
    "B.Tech CSE (AIML)": "7896be22-5ffc-406a-819d-bbda243b9505",
}
ROMAN_TO_INT = {
    "I": 1, "II": 2, "III": 3, "IV": 4,
    "V": 5, "VI": 6, "VII": 7, "VIII": 8,
}
ROMAN_UNIT_MAP = {
    "I": 1, "II": 2, "III": 3, "IV": 4, "V": 5,
    "VI": 6, "VII": 7, "VIII": 8, "1": 1, "2": 2,
    "3": 3, "4": 4, "5": 5, "6": 6,
}


def exec_retry(fn, retries: int = 3):
    for attempt in range(retries):
        try:
            return fn()
        except Exception as e:
            if attempt == retries - 1:
                raise
            time.sleep(1.5 * (attempt + 1))


def norm_text(val: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (val or "").lower())


def parse_semesters(sem_str: str, code: str) -> List[int]:
    s = (sem_str or "").strip().upper()
    if not s:
        if "312" in code or "31" in code:
            return [6]
        return [6]
    parts = [p.strip() for p in re.split(r"[/,]", s) if p.strip()]
    nums = [ROMAN_TO_INT[p] for p in parts if p in ROMAN_TO_INT]
    if not nums and s.isdigit():
        nums = [int(s)]
    return nums or [6]


def parse_units(text: str) -> List[Dict[str, Any]]:
    if not text or not text.strip():
        return []
    pattern = re.compile(
        r"(?:^|\n)\s*Unit\s*[-–:]?\s*(I{1,3}V?|V?I{0,3}|\d+)\s*[:\-–]\s*(.+?)(?=(?:\n\s*Unit\s*[-–:]?\s*(?:I{1,3}V?|V?I{0,3}|\d+)\s*[:\-–])|\Z)",
        re.IGNORECASE | re.DOTALL,
    )
    units: List[Dict[str, Any]] = []
    seen = set()
    for m in pattern.finditer(text.strip()):
        u_raw = m.group(1).upper()
        u_num = ROMAN_UNIT_MAP.get(u_raw)
        if not u_num or u_num in seen:
            continue
        seen.add(u_num)
        body = m.group(2).strip()
        hrs_match = re.search(r"\[(\d+)\s*(?:hrs?|hours?)\]", body, re.IGNORECASE)
        hours = int(hrs_match.group(1)) if hrs_match else 6
        first_line, *rest = body.split("\n", 1)
        if ":" in first_line and len(first_line.split(":", 1)[0]) < 80:
            title, first_content = first_line.split(":", 1)
            contents = (first_content + ("\n" + rest[0] if rest else "")).strip()
        else:
            title = f"Unit {u_num}"
            contents = body
        units.append({
            "unit_number": u_num,
            "title": title.strip()[:200] or f"Unit {u_num}",
            "contents": contents.strip(),
            "hours": hours,
        })
    return units


def parse_outcomes(text: str) -> List[Dict[str, str]]:
    if not text or not text.strip():
        return []
    pattern = re.compile(r"(?:^|\n)\s*(CO\s*\d+)\s*[:\-–.]?\s*(.+?)(?=(?:\n\s*CO\s*\d+\s*[:\-–.])|\Z)", re.IGNORECASE | re.DOTALL)
    out: List[Dict[str, str]] = []
    seen = set()
    for m in pattern.finditer(text.strip()):
        code = re.sub(r"\s+", "", m.group(1).upper())
        desc = re.sub(r"\s+", " ", m.group(2)).strip()
        if code and desc and code not in seen:
            seen.add(code)
            out.append({"co_code": code, "description": desc})
    return out


def parse_practicals(text: str) -> List[Dict[str, Any]]:
    if not text or not text.strip():
        return []
    items: List[Dict[str, Any]] = []
    idx = 0
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        m = re.match(r"^(\d+)\s*[.)\-]\s*(.+)$", line)
        if m:
            idx = int(m.group(1))
            title = m.group(2).strip()
        else:
            idx += 1
            title = line
        co_m = re.search(r"\[(CO[\d,\s]+)\]", title, re.IGNORECASE)
        items.append({
            "sr_no": idx,
            "title": title,
            "mapped_co": co_m.group(1).strip() if co_m else "",
        })
    return items


def parse_references(row: Dict[str, str]) -> List[Dict[str, str]]:
    refs: List[Dict[str, str]] = []
    mapping = [
        ("Text books", "Textbook"),
        ("Reference books", "Reference Book"),
        ("E-books", "E-Book"),
        ("Online material", "Online Material"),
    ]
    for col, ref_type in mapping:
        val = (row.get(col) or "").strip()
        if not val:
            continue
        for line in val.splitlines():
            clean = line.strip()
            if clean:
                refs.append({"reference_type": ref_type, "details": clean})
    return refs


def build_markdown(row: Dict[str, str], sem: int, code: str, name: str) -> str:
    lines = [
        f"# {name} ({code})",
        f"**Program**: {row.get('Program', '').strip()} | **Semester**: {sem} | **Credits**: {row.get('Credits') or '-'} | **Category**: {row.get('Category') or '-'}",
        f"**Scheme**: {row.get('Scheme year', '').strip()}",
        "",
    ]
    for heading, col in [
        ("Course Objectives", "Course objectives"),
        ("Course Outcomes", "Course outcomes"),
        ("Units & Course Contents", "Unit-wise syllabus"),
        ("Practicals / Experiments", "Practicals / experiments"),
        ("Text Books", "Text books"),
        ("Reference Books", "Reference books"),
        ("E-Books", "E-books"),
        ("Online Material", "Online material"),
    ]:
        val = (row.get(col) or "").strip()
        if val:
            lines.append(f"## {heading}")
            lines.append(val)
            lines.append("")
    return "\n".join(lines).strip()


def load_deduped_rows(csv_path: str) -> List[Dict[str, Any]]:
    with open(csv_path, encoding="utf-8-sig") as f:
        raw_rows = list(csv.DictReader(f))

    best_by_key: Dict[Tuple[str, int, str], Dict[str, Any]] = {}
    for r in raw_rows:
        prog = (r.get("Program") or "").strip()
        dept_id = PROGRAM_TO_DEPT.get(prog)
        if not dept_id:
            continue
        raw_code = (r.get("Course code(s)") or "").strip()
        name = re.sub(r"\s+", " ", (r.get("Course name") or "").strip())
        if not name:
            continue
        cat = (r.get("Category") or "").strip()
        track = (r.get("Elective track") or "").strip()
        sems = parse_semesters(r.get("Semester", ""), raw_code)
        primary_sem = sems[0]

        if not raw_code:
            slug = re.sub(r"[^A-Z0-9]+", "", name.upper())[:10]
            stored_code = f"ELEC-{slug}"
            is_placeholder = True
        elif "X" in raw_code.upper():
            suffix = cat or track or re.sub(r"[^A-Z0-9]+", "", name.upper())[:8]
            stored_code = f"{raw_code} ({suffix})"
            is_placeholder = True
        else:
            stored_code = raw_code
            is_placeholder = False

        score = (
            1 if (r.get("Syllabus status") or "").strip() == "Found" else 0,
            len((r.get("Unit-wise syllabus") or "").strip()),
            1 if "2023" in (r.get("Scheme year") or "") else 0,
        )
        key = (dept_id, primary_sem, norm_text(stored_code) if not is_placeholder else f"{norm_text(stored_code)}_{norm_text(name)}")
        prev = best_by_key.get(key)
        if not prev or score > prev["_score"]:
            r_copy = dict(r)
            r_copy["_dept_id"] = dept_id
            r_copy["_sems"] = sems
            r_copy["_primary_sem"] = primary_sem
            r_copy["_raw_code"] = raw_code
            r_copy["_stored_code"] = stored_code
            r_copy["_name"] = name
            r_copy["_is_placeholder"] = is_placeholder
            r_copy["_score"] = score
            best_by_key[key] = r_copy

    return list(best_by_key.values())


def resolve_subject(db, existing_subjects: List[Dict[str, Any]], row: Dict[str, Any]) -> Tuple[str, bool]:
    """Find canonical subject in `abhihub.subjects` or create one without duplicates."""
    stored_code = row["_stored_code"]
    raw_code = row["_raw_code"]
    name = row["_name"]
    dept_id = row["_dept_id"]
    sems = row["_sems"]
    is_placeholder = row["_is_placeholder"]
    codes = [c.strip() for c in raw_code.split("/") if c.strip()] if not is_placeholder else []
    primary_code = codes[0] if codes else stored_code
    name_n = norm_text(name)

    match = None
    if not is_placeholder:
        code_norms = {norm_text(c) for c in codes}
        for s in existing_subjects:
            if s.get("merged_into"):
                continue
            s_code_n = norm_text(s.get("subject_code") or "")
            s_aliases_n = {norm_text(a) for a in (s.get("aliases") or [])}
            s_name_n = norm_text(s.get("name") or "")
            if (s_code_n in code_norms or (code_norms & s_aliases_n)) and (s_name_n == name_n or name_n in s_name_n or s_name_n in name_n):
                match = s
                break
        if not match:
            for s in existing_subjects:
                if s.get("merged_into"):
                    continue
                if norm_text(s.get("name") or "") == name_n:
                    match = s
                    break
    else:
        for s in existing_subjects:
            if s.get("merged_into"):
                continue
            if s.get("department_id") == dept_id and norm_text(s.get("subject_code") or "") == norm_text(stored_code):
                match = s
                break

    if not match:
        for s in existing_subjects:
            if s.get("merged_into"):
                continue
            if norm_text(s.get("subject_code") or "") == norm_text(primary_code):
                match = s
                break

    if match:
        sid = match["id"]
        cur_sems = match.get("semester") or []
        if not isinstance(cur_sems, list):
            cur_sems = [cur_sems]
        cur_sems_int = sorted({int(x) for x in cur_sems if str(x).isdigit()})
        new_sems = sorted(set(cur_sems_int) | set(sems))

        cur_aliases = list(match.get("aliases") or [])
        new_aliases = list(cur_aliases)
        for c in codes:
            if c != match.get("subject_code") and c not in new_aliases:
                new_aliases.append(c)

        if new_sems != cur_sems_int or new_aliases != cur_aliases:
            exec_retry(lambda: db.table("subjects").update({
                "semester": new_sems,
                "aliases": new_aliases,
                "is_active": True,
            }).eq("id", sid).execute())
            match["semester"] = new_sems
            match["aliases"] = new_aliases
        return sid, False

    aliases = codes[1:] if len(codes) > 1 else []
    payload = {
        "department_id": dept_id,
        "name": name,
        "subject_code": primary_code,
        "semester": sems,
        "aliases": aliases,
        "is_active": True,
    }
    res = exec_retry(lambda: db.table("subjects").insert(payload).execute())
    created = res.data[0]
    existing_subjects.append(created)
    return created["id"], True


def sync_aliases(db, alias_cache: Dict[str, set], subject_id: str, raw_code: str, is_placeholder: bool):
    if is_placeholder or "/" not in raw_code:
        return
    parts = [p.strip() for p in raw_code.split("/") if p.strip()]
    existing_norms = alias_cache.setdefault(subject_id, set())
    for i, p in enumerate(parts):
        pn = norm_text(p)
        if pn not in existing_norms:
            try:
                exec_retry(lambda p=p, i=i: db.table("subject_aliases").insert({
                    "subject_id": subject_id,
                    "alias": p,
                    "priority": 100 - i * 10,
                }).execute())
                existing_norms.add(pn)
            except Exception:
                pass


def sync(csv_path: str):
    db = init_supabase_admin() or init_supabase()
    if not db:
        raise RuntimeError("Supabase client initialization failed.")

    rows = load_deduped_rows(csv_path)
    print(f"Loaded {len(rows)} deduplicated curriculum rows from CSV.")

    # Load all existing subjects once for fast in-memory resolution
    existing_subjects: List[Dict[str, Any]] = []
    offset = 0
    while True:
        batch = db.table("subjects").select("id, department_id, name, subject_code, semester, aliases, merged_into").range(offset, offset + 999).execute().data or []
        existing_subjects.extend(batch)
        if len(batch) < 1000:
            break
        offset += 1000

    # Load existing GHRCE college_subjects & aliases for fast lookup
    existing_cs = exec_retry(lambda: db.table("college_subjects").select("id, department_id, semester, semester_no, subject_code, subject_name, subject_id").eq("college_id", GHRCE_COLLEGE_ID).execute()).data or []
    cs_by_key = {(x["department_id"], str(x["semester"]), norm_text(x["subject_code"])): x for x in existing_cs}
    cs_by_subj = {(x["department_id"], str(x["semester"]), x["subject_id"]): x for x in existing_cs if x.get("subject_id")}

    alias_rows = exec_retry(lambda: db.table("subject_aliases").select("subject_id, alias").execute()).data or []
    alias_cache: Dict[str, set] = {}
    for a in alias_rows:
        alias_cache.setdefault(a["subject_id"], set()).add(norm_text(a.get("alias") or ""))

    stats = {
        "subjects_created": 0, "subjects_reused": 0,
        "cs_inserted": 0, "cs_updated": 0,
        "units": 0, "outcomes": 0, "refs": 0, "practicals": 0,
    }

    for idx, r in enumerate(rows, 1):
        sid, created_sub = resolve_subject(db, existing_subjects, r)
        stats["subjects_created" if created_sub else "subjects_reused"] += 1
        sync_aliases(db, alias_cache, sid, r["_raw_code"], r["_is_placeholder"])

        dept_id = r["_dept_id"]
        sem = r["_primary_sem"]
        code = r["_stored_code"]
        name = r["_name"]
        try:
            credits_val = float((r.get("Credits") or "3").strip())
        except ValueError:
            credits_val = 3.0

        syllabus_md = build_markdown(r, sem, code, name)
        reg = f"Autonomous {r.get('Scheme year', '').strip()}"[:100]
        cs_payload = {
            "college_id": GHRCE_COLLEGE_ID,
            "department_id": dept_id,
            "semester": str(sem),
            "semester_no": sem,
            "subject_name": name,
            "subject_code": code,
            "syllabus_text": syllabus_md,
            "credits": credits_val,
            "regulation": reg,
            "academic_year": "2025-2026",
            "subject_id": sid,
            "is_active": True,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }

        existing = cs_by_key.get((dept_id, str(sem), norm_text(code))) or cs_by_subj.get((dept_id, str(sem), sid))
        if existing:
            cs_id = existing["id"]
            exec_retry(lambda: db.table("college_subjects").update(cs_payload).eq("id", cs_id).execute())
            stats["cs_updated"] += 1
        else:
            ins = exec_retry(lambda: db.table("college_subjects").insert(cs_payload).execute())
            cs_id = ins.data[0]["id"]
            cs_by_key[(dept_id, str(sem), norm_text(code))] = {"id": cs_id, **cs_payload}
            cs_by_subj[(dept_id, str(sem), sid)] = {"id": cs_id, **cs_payload}
            stats["cs_inserted"] += 1

        # Normalized child tables (replace-in-place if present to avoid duplicates)
        units = parse_units(r.get("Unit-wise syllabus", ""))
        if units:
            exec_retry(lambda: db.table("subject_units").delete().eq("college_subject_id", cs_id).execute())
            exec_retry(lambda: db.table("subject_units").insert([
                {"subject_id": sid, "college_subject_id": cs_id, **u} for u in units
            ]).execute())
            stats["units"] += len(units)

        outcomes = parse_outcomes(r.get("Course outcomes", ""))
        if outcomes:
            exec_retry(lambda: db.table("subject_outcomes").delete().eq("college_subject_id", cs_id).execute())
            exec_retry(lambda: db.table("subject_outcomes").insert([
                {"subject_id": sid, "college_subject_id": cs_id, **co} for co in outcomes
            ]).execute())
            stats["outcomes"] += len(outcomes)

        refs = parse_references(r)
        if refs:
            exec_retry(lambda: db.table("subject_references").delete().eq("college_subject_id", cs_id).execute())
            exec_retry(lambda: db.table("subject_references").insert([
                {"subject_id": sid, "college_subject_id": cs_id, **ref} for ref in refs
            ]).execute())
            stats["refs"] += len(refs)

        practicals = parse_practicals(r.get("Practicals / experiments", ""))
        if practicals:
            try:
                exec_retry(lambda: db.table("subject_practicals").delete().eq("college_subject_id", cs_id).execute())
                exec_retry(lambda: db.table("subject_practicals").insert([
                    {"subject_id": sid, "college_subject_id": cs_id, **p} for p in practicals
                ]).execute())
                stats["practicals"] += len(practicals)
            except Exception:
                pass

        if idx % 50 == 0:
            print(f"Progress: {idx}/{len(rows)} rows processed...")

    print("Sync complete:", stats)


if __name__ == "__main__":
    csv_file = sys.argv[1] if len(sys.argv) > 1 else r"e:\Users\abhij\Downloads\btech_ai_cse_subjects_syllabus.csv"
    sync(csv_file)
