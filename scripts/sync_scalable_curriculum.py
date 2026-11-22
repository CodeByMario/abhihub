#!/usr/bin/env python3
"""
Scalable Curriculum & Syllabus Sync Script
Extracts missing subjects, unit-wise syllabus, course outcomes, reference books,
and practical lists from GHRCE curricula into Supabase.

Strictly updates existing records and prevents duplicate inserts or deletions.
"""

import os
import sys
import json
from datetime import datetime, timezone
from dotenv import load_dotenv

load_dotenv()
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from methods.supabase_helper import init_supabase_admin, init_supabase
from scripts.curriculum_catalog import CURRICULUM_CATALOG

GHRCE_COLLEGE_ID = "87928d20-edb3-4185-94e3-b0678470e850"
AI_DEPT_ID = "900531a4-9337-4ef8-88d5-e0001531a4ce"
CSE_AI_DEPT_ID = "6c098781-e0de-4482-b350-55a98f452d20"

def sync():
    client = init_supabase_admin() or init_supabase()
    if not client:
        print("[ERROR] Supabase client could not be initialized.")
        return

    print("Syncing curriculum to Supabase (Scalable Schema)...")
    print(f"Total catalog subjects to process: {len(CURRICULUM_CATALOG)}")

    updated_cs_count = 0
    inserted_cs_count = 0

    for c in CURRICULUM_CATALOG:
        sem = c['semester']
        code = c['subject_code'].strip()
        name = c['subject_name'].strip()
        codes = [item.strip() for item in code.split('/') if item.strip()]
        primary_code = codes[0] if codes else code
        credits_val = c.get('credits', 3)

        # -------------------------------------------------------------
        # 1. Subject Resolution (abhihub.subjects)
        # Search globally across entire subjects table to avoid duplicates
        # -------------------------------------------------------------
        subject_record = None
        for cand_code in codes:
            res = client.table('subjects').select('id, name, subject_code, semester, aliases')\
                .ilike('subject_code', cand_code)\
                .limit(1).execute()
            if res.data:
                subject_record = res.data[0]
                break

        if not subject_record:
            res = client.table('subjects').select('id, name, subject_code, semester, aliases')\
                .ilike('name', name)\
                .limit(1).execute()
            if res.data:
                subject_record = res.data[0]

        subject_id = None
        if subject_record:
            subject_id = subject_record['id']
            existing_sem = subject_record.get('semester') or []
            if not isinstance(existing_sem, list):
                existing_sem = [existing_sem]
            if sem not in existing_sem:
                existing_sem.append(sem)

            existing_aliases = subject_record.get('aliases') or []
            if not isinstance(existing_aliases, list):
                existing_aliases = []
            for extra_code in codes:
                if extra_code != subject_record.get('subject_code') and extra_code not in existing_aliases:
                    existing_aliases.append(extra_code)

            client.table('subjects').update({
                'name': name,
                'semester': existing_sem,
                'aliases': existing_aliases,
                'is_active': True
            }).eq('id', subject_id).execute()
        else:
            ins = client.table('subjects').insert({
                'department_id': AI_DEPT_ID,
                'name': name,
                'subject_code': primary_code,
                'semester': [sem],
                'aliases': codes[1:] if len(codes) > 1 else [],
                'is_active': True
            }).execute()
            if ins.data:
                subject_id = ins.data[0]['id']

        # -------------------------------------------------------------
        # 2. Markdown Syllabus Generation
        # -------------------------------------------------------------
        syl_md_lines = [
            f"# {name} ({code})",
            f"**Semester**: {sem} | **Credits**: {credits_val} | **Category**: {c.get('category', 'Core')}",
            "",
            "## Course Objectives"
        ]
        for obj in c.get('objectives', []):
            syl_md_lines.append(f"- {obj}")

        syl_md_lines.extend(["", "## Course Outcomes"])
        for co in c.get('outcomes', []):
            syl_md_lines.append(f"- **{co['co']}**: {co['text']}")

        syl_md_lines.extend(["", "## Units & Course Contents"])
        for u in c.get('units', []):
            syl_md_lines.append(f"### Unit {u['unit']}: {u['title']} ({u.get('hours', 6)} Hours)")
            syl_md_lines.append(u['contents'])
            syl_md_lines.append("")

        if c.get('practicals'):
            syl_md_lines.append("## List of Practicals / Experiments")
            for p in c['practicals']:
                syl_md_lines.append(f"{p['sr_no']}. {p['title']} [{p.get('co', '')}]")
            syl_md_lines.append("")

        if c.get('references'):
            syl_md_lines.append("## Textbooks & References")
            for ref in c['references']:
                syl_md_lines.append(f"- [{ref['type']}] {ref['details']}")

        syllabus_markdown = "\n".join(syl_md_lines)

        # -------------------------------------------------------------
        # 3. College Subject Resolution (abhihub.college_subjects)
        # Match existing record strictly before considering insertion
        # -------------------------------------------------------------
        cs_rec = {
            'college_id': GHRCE_COLLEGE_ID,
            'department_id': AI_DEPT_ID,
            'semester': str(sem),
            'semester_no': sem,
            'subject_name': name,
            'subject_code': code,
            'syllabus_text': syllabus_markdown,
            'credits': credits_val,
            'regulation': 'Autonomous NEP 2023',
            'academic_year': '2025-2026',
            'subject_id': subject_id,
            'is_active': True
        }

        # Step A: Match exact college, dept, semester, code
        existing_cs = client.table('college_subjects').select('id')\
            .eq('college_id', GHRCE_COLLEGE_ID)\
            .eq('department_id', AI_DEPT_ID)\
            .eq('semester', str(sem))\
            .eq('subject_code', code)\
            .limit(1).execute()

        # Step B: Match by subject_id & semester_no
        if not existing_cs.data and subject_id:
            existing_cs = client.table('college_subjects').select('id')\
                .eq('college_id', GHRCE_COLLEGE_ID)\
                .eq('department_id', AI_DEPT_ID)\
                .eq('semester_no', sem)\
                .eq('subject_id', subject_id)\
                .limit(1).execute()

        # Step C: Match by partial/primary code
        if not existing_cs.data:
            for cand_code in codes:
                existing_cs = client.table('college_subjects').select('id')\
                    .eq('college_id', GHRCE_COLLEGE_ID)\
                    .eq('department_id', AI_DEPT_ID)\
                    .eq('semester_no', sem)\
                    .ilike('subject_code', f"%{cand_code}%")\
                    .limit(1).execute()
                if existing_cs.data:
                    break

        # Step D: Match by subject_name in same semester
        if not existing_cs.data:
            existing_cs = client.table('college_subjects').select('id')\
                .eq('college_id', GHRCE_COLLEGE_ID)\
                .eq('department_id', AI_DEPT_ID)\
                .eq('semester', str(sem))\
                .ilike('subject_name', name)\
                .limit(1).execute()

        # Step E: Match by subject_name in department regardless of semester
        if not existing_cs.data:
            existing_cs = client.table('college_subjects').select('id')\
                .eq('college_id', GHRCE_COLLEGE_ID)\
                .eq('department_id', AI_DEPT_ID)\
                .ilike('subject_name', name)\
                .limit(1).execute()

        college_sub_id = None
        if existing_cs.data:
            college_sub_id = existing_cs.data[0]['id']
            client.table('college_subjects').update(cs_rec).eq('id', college_sub_id).execute()
            updated_cs_count += 1
        else:
            ins_cs = client.table('college_subjects').insert(cs_rec).execute()
            if ins_cs.data:
                college_sub_id = ins_cs.data[0]['id']
                inserted_cs_count += 1

        # -------------------------------------------------------------
        # 4. Normalized Tables Upsert (No duplicates, in-place update)
        # -------------------------------------------------------------
        if college_sub_id:
            # Units
            for u in c.get('units', []):
                try:
                    existing_u = client.table('subject_units').select('id')\
                        .eq('college_subject_id', college_sub_id)\
                        .eq('unit_number', u['unit'])\
                        .limit(1).execute()
                    u_data = {
                        'subject_id': subject_id,
                        'college_subject_id': college_sub_id,
                        'unit_number': u['unit'],
                        'title': u['title'],
                        'contents': u['contents'],
                        'hours': u.get('hours', 6)
                    }
                    if existing_u.data:
                        client.table('subject_units').update(u_data).eq('id', existing_u.data[0]['id']).execute()
                    else:
                        client.table('subject_units').insert(u_data).execute()
                except Exception as ex:
                    pass

            # Outcomes
            for co in c.get('outcomes', []):
                try:
                    existing_co = client.table('subject_outcomes').select('id')\
                        .eq('college_subject_id', college_sub_id)\
                        .eq('co_code', co['co'])\
                        .limit(1).execute()
                    co_data = {
                        'subject_id': subject_id,
                        'college_subject_id': college_sub_id,
                        'co_code': co['co'],
                        'description': co['text']
                    }
                    if existing_co.data:
                        client.table('subject_outcomes').update(co_data).eq('id', existing_co.data[0]['id']).execute()
                    else:
                        client.table('subject_outcomes').insert(co_data).execute()
                except Exception as ex:
                    pass

            # References
            for ref in c.get('references', []):
                try:
                    existing_ref = client.table('subject_references').select('id')\
                        .eq('college_subject_id', college_sub_id)\
                        .eq('details', ref['details'])\
                        .limit(1).execute()
                    ref_data = {
                        'subject_id': subject_id,
                        'college_subject_id': college_sub_id,
                        'reference_type': ref['type'],
                        'details': ref['details']
                    }
                    if existing_ref.data:
                        client.table('subject_references').update(ref_data).eq('id', existing_ref.data[0]['id']).execute()
                    else:
                        client.table('subject_references').insert(ref_data).execute()
                except Exception as ex:
                    pass

            # Practicals
            for p in c.get('practicals', []):
                try:
                    existing_p = client.table('subject_practicals').select('id')\
                        .eq('college_subject_id', college_sub_id)\
                        .eq('sr_no', p['sr_no'])\
                        .limit(1).execute()
                    p_data = {
                        'subject_id': subject_id,
                        'college_subject_id': college_sub_id,
                        'sr_no': p['sr_no'],
                        'title': p['title'],
                        'mapped_co': p.get('co', '')
                    }
                    if existing_p.data:
                        client.table('subject_practicals').update(p_data).eq('id', existing_p.data[0]['id']).execute()
                    else:
                        client.table('subject_practicals').insert(p_data).execute()
                except Exception as ex:
                    pass

        print(f"Synced: {code} - {name} (Sem {sem})")

    print(f"\n[DONE] Curriculum sync completed: {updated_cs_count} updated, {inserted_cs_count} new inserted.")

if __name__ == '__main__':
    sync()
