#!/usr/bin/env python3
"""
Parse `abhihub.document_ocr.extracted_text` into structured JSON:
{
  "header": { "subject_code", "exam_type", "year", "max_marks", "duration" },
  "questions": [
    { "q_no": "1", "sub_q": "a", "text": "...", "marks": 5, "chapter": "CO1", "co": "CO1" }
  ],
  "total_questions": N
}
Handles EasyOCR quirks (6)->b), COI/COL->CO1, COS->CO5, C02->CO2, Max; Marks, etc.)
and stores in `abhihub.document_ocr.structured_json`.
"""
import os
import re
import sys
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv

load_dotenv()
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from methods.supabase_helper import init_supabase, init_supabase_admin

INSTR_NOISE = re.compile(
    r"^(all questions carry|assume suitable data|due credit will be|use of non-?programmable|neat sketches|figures to the right|illustrate your answer)",
    re.I,
)


ORDINAL_SEM = {
    "first": 1, "1st": 1, "i": 1,
    "second": 2, "2nd": 2, "ii": 2,
    "third": 3, "3rd": 3, "iii": 3,
    "fourth": 4, "4th": 4, "iv": 4,
    "fifth": 5, "5th": 5, "v": 5,
    "sixth": 6, "6th": 6, "vi": 6,
    "seventh": 7, "7th": 7, "vii": 7,
    "eighth": 8, "8th": 8, "viii": 8,
}


def extract_semester_and_term(hdr: str):
    sems = []
    # e.g. "Third Term", "Fourth & Fifth Term", "2nd Sem", "Semester: III"
    for m in re.finditer(r"\b(first|second|third|fourth|fifth|sixth|seventh|eighth|1st|2nd|3rd|[4-8]th)\b(?=(?:[^.\n]{0,25})\bterm\b)", hdr, re.I):
        val = ORDINAL_SEM.get(m.group(1).lower())
        if val and val not in sems:
            sems.append(val)
    for m in re.finditer(r"\b(?:semester|sem)\s*[:\-]?\s*([1-8]|I{1,3}V?|V?I{1,3})\b|\b([1-8])(?:st|nd|rd|th)?\s*sem\b", hdr, re.I):
        raw = (m.group(1) or m.group(2) or "").lower()
        val = int(raw) if raw.isdigit() else ORDINAL_SEM.get(raw)
        if val and val not in sems:
            sems.append(val)

    term = None
    tm = re.search(r"\b(Winter|Summer|Even|Odd)\s*(?:Term)?[\s:\-~_]*?(20\d{2})?\b", hdr, re.I)
    if tm:
        season = tm.group(1).capitalize()
        yr = tm.group(2) or ""
        term = f"{season} {yr}".strip() if yr else f"{season} Term"
    semester = sems[0] if len(sems) == 1 else (sems if sems else None)
    return semester, term


def norm_co(raw: str) -> Optional[str]:
    if not raw:
        return None
    s = re.sub(r"\s+", "", raw.upper())
    s = s.replace("CC", "CO").replace("C0", "CO")
    if re.fullmatch(r"CO[IL1\]\}l]", s):
        return "CO1"
    if re.fullmatch(r"CO[S\$5]", s):
        return "CO5"
    m = re.fullmatch(r"CO([1-6])", s)
    return f"CO{m.group(1)}" if m else None


def extract_co_and_marks(txt: str):
    co = None
    for m in re.finditer(r"\b(C[O0C][1-6IL\]\}lS\$])\b", txt, re.I):
        c = norm_co(m.group(1))
        if c:
            co = c
            break

    marks = None
    m_co = re.search(r"\b(\d{1,2})\s+C[O0C][1-6IL\]\}lS\$]\b", txt, re.I)
    if m_co:
        v = int(m_co.group(1))
        if 1 <= v <= 25:
            marks = v
    if marks is None:
        m_mk = re.search(r"(?:\bMarks?\s*[:\-]?\s*(\d{1,2})|\[(\d{1,2})\]|\b(\d{1,2})\s*(?:M|Marks?)\b)", txt, re.I)
        if m_mk:
            v = int(m_mk.group(1) or m_mk.group(2) or m_mk.group(3))
            if 1 <= v <= 25:
                marks = v
    return co, marks


def parse_ocr_to_json(text: str, url: str = "") -> Dict[str, Any]:
    if not text or not text.strip():
        return {"header": {}, "questions": [], "total_questions": 0}

    hdr_block = text[:1600]
    code_m = re.search(r"\b([A-Z]{2,6}\d{2,4}[A-Z0-9]{0,2})\b", hdr_block)
    if not code_m and url:
        code_m = re.search(r"([A-Z]{2,6}\d{2,4}[A-Z0-9]{0,2})", url.rsplit("/", 1)[-1])
    yr_m = re.search(r"\b(201[89]|202[0-6])\b", hdr_block)
    mm_m = re.search(r"Max[.,;:\s]*Marks\s*[:\-]?\s*(\d{1,3})", hdr_block, re.I)
    dur_m = re.search(r"Time\s*[:\-]?\s*([^\n\]|]+)", hdr_block, re.I)

    hl = hdr_block.lower()
    exam_type = None
    if re.search(r"\b(cae[\s\-]*1|mse[\s\-]*1|mid[\s\-]*sem[\s\-]*1|first\s+sessional)\b", hl):
        exam_type = "MSE1"
    elif re.search(r"\b(cae[\s\-]*2|mse[\s\-]*2|mid[\s\-]*sem[\s\-]*2|second\s+sessional)\b", hl):
        exam_type = "MSE2"
    elif re.search(r"\b(vacation|summer\s+term|re[\s\-]?exam|supplementary)\b", hl):
        exam_type = "REEXAM"
    elif re.search(r"\b(end[\s\-]*sem(?:ester)?|eud\s+semester|ese|regular\s+exam)\b", hl):
        exam_type = "ESE"

    max_marks = int(mm_m.group(1)) if mm_m else None
    if max_marks == 50 and exam_type != "REEXAM":
        exam_type = "ESE"

    semester, term = extract_semester_and_term(hdr_block)
    header = {
        "subject_code": code_m.group(1) if code_m else None,
        "exam_type": exam_type,
        "year": int(yr_m.group(1)) if yr_m else None,
        "semester": semester,
        "term": term,
        "max_marks": max_marks,
        "duration": dur_m.group(1).strip()[:40] if dur_m else None,
    }

    # Find start of questions section
    q_sec = re.search(r"(?:Q\.?\s*No\.?[:\s]*Questions|Questions\s+Marks\s+COs?|Section\s+A\s*:)", text, re.I)
    q_text = text[q_sec.end():] if q_sec and q_sec.start() < 2000 else text

    # Line-by-line state machine to handle OCR quirks cleanly
    lines = [ln.strip() for ln in q_text.splitlines() if ln.strip()]
    questions: List[Dict[str, Any]] = []
    cur_q_no = "1"
    cur_sub_q: Optional[str] = None
    buf: List[str] = []

    def flush():
        nonlocal buf
        raw = re.sub(r"\s+", " ", " ".join(buf)).strip()
        buf = []
        if len(raw) < 12 or INSTR_NOISE.match(raw):
            return
        if re.fullmatch(r"[\d\s\W]*(?:ABHIHUB|ENGINEER|NOTES?|MOTES?|ROTTS?)\s*", raw, re.I):
            return
        co, marks = extract_co_and_marks(raw)
        unit_m = re.search(r"\bUnit\s*[-:]?\s*([1-5]|I{1,3}V?|V)\b", raw, re.I)
        chapter = f"Unit {unit_m.group(1)}" if unit_m else co
        questions.append({
            "q_no": cur_q_no,
            "sub_q": cur_sub_q,
            "text": raw[:1000],
            "marks": marks,
            "chapter": chapter,
            "co": co,
        })

    # Patterns for question boundaries
    main_sub_re = re.compile(r"^(?:Q\.?\s*)?(\d{1,2})\s*[._\s]\s*\(?([a-dA-D6])\)?[.)]\s+(.+)$")
    main_only_re = re.compile(r"^(?:Q\.?\s*)?(\d{1,2})\s*[.)_]\s+(.+)$")
    main_space_re = re.compile(r"^(?:Q\.?\s*)?([1-9])\s+([A-Z][a-zA-Z].+)$")
    sub_only_re = re.compile(r"^\(?([a-dA-D6])[.)]\s+(.+)$")

    for ln in lines:
        if re.match(r"^(?:Q\.?\s*No\.?|Questions\s+Marks|Marks\s+COs?|ABHIHUB|ENGINEER|Notes?|Notts|Motes|Page\s+\d+\s+of\s+\d+)$", ln, re.I):
            continue
        if INSTR_NOISE.match(ln):
            continue

        m1 = main_sub_re.match(ln)
        if m1 and int(m1.group(1)) <= 12:
            flush()
            cur_q_no = m1.group(1)
            sq = m1.group(2).lower()
            cur_sub_q = "b" if sq == "6" else sq
            buf.append(m1.group(3))
            continue

        m2 = main_only_re.match(ln)
        if m2 and int(m2.group(1)) <= 12:
            flush()
            cur_q_no = m2.group(1)
            cur_sub_q = None
            buf.append(m2.group(2))
            continue

        m3 = main_space_re.match(ln)
        if m3 and len(m3.group(2)) >= 12:
            flush()
            cur_q_no = m3.group(1)
            cur_sub_q = None
            buf.append(m3.group(2))
            continue

        m4 = sub_only_re.match(ln)
        if m4:
            flush()
            sq = m4.group(1).lower()
            cur_sub_q = "b" if sq == "6" else sq
            buf.append(m4.group(2))
            continue

        buf.append(ln)

    flush()

    return {
        "header": header,
        "questions": questions,
        "total_questions": len(questions),
    }


def main():
    db = init_supabase_admin() or init_supabase()
    if not db:
        raise RuntimeError("Supabase client initialization failed.")

    rows, off = [], 0
    while True:
        b = db.table("document_ocr").select("file_id, url, extracted_text").order("file_id").range(off, off + 999).execute().data or []
        rows.extend(b)
        if len(b) < 1000:
            break
        off += 1000

    print(f"Loaded {len(rows)} document_ocr rows.")
    updated = 0
    for idx, r in enumerate(rows, 1):
        txt = (r.get("extracted_text") or "").strip()
        if not txt:
            continue
        parsed = parse_ocr_to_json(txt, r.get("url") or "")
        try:
            db.table("document_ocr").update({"structured_json": parsed}).eq("file_id", r["file_id"]).execute()
            updated += 1
        except Exception as e:
            if "structured_json" in str(e):
                print("[ERROR] structured_json column missing.")
                return
        if idx % 500 == 0:
            print(f"Progress: {idx}/{len(rows)} (updated={updated})...")

    print(f"Backfill complete: {updated} document_ocr rows updated.")


if __name__ == "__main__":
    main()
