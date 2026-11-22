#!/usr/bin/env python3
"""
Sync Artificial Intelligence curriculum subjects to Supabase (subjects & college_subjects).
Department: Artificial Intelligence (900531a4-9337-4ef8-88d5-e0001531a4ce)
College: G H Raisoni College of Engineering (87928d20-edb3-4185-94e3-b0678470e850)
"""
import os
import sys
import csv
import io
from dotenv import load_dotenv

load_dotenv()
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from methods.supabase_helper import init_supabase_admin, init_supabase

GHRCE_COLLEGE_ID = "87928d20-edb3-4185-94e3-b0678470e850"
AI_DEPT_ID = "900531a4-9337-4ef8-88d5-e0001531a4ce"

ROMAN_TO_INT = {
    'I': 1, 'II': 2, 'III': 3, 'IV': 4,
    'V': 5, 'VI': 6, 'VII': 7, 'VIII': 8
}

CURRICULUM_CSV = """Semester,Subject Code,Subject Name,Course Category,Credits,Theory (L),Tutorial (T),Practical (P),Total Contact Hours,Department
I,UNBSL103,Matrices and Differential Calculus,BSC1,3,2,1,0,3,Artificial Intelligence
I,UNBSL101 / UNBSP101,Engineering Physics,BSC2,3,1,1,2,4,Artificial Intelligence
I,UNEEL101 / UNEEP101,Basic Electrical Engineering,ESC1,4,3,0,2,5,Artificial Intelligence
I,UNECL101 / UNECP101,Digital Logic Design,ESC2,4,3,0,2,5,Artificial Intelligence
I,UNXXL1XX / UNXXP1XX,Vocational and Skill Enhancement Elective-I,VSEC1,2,1,0,2,3,Artificial Intelligence
I,UNHUL101 / UNHUP101,Communication Skills,AEC1,2,1,0,2,3,Artificial Intelligence
I,UNHUP10X,Liberal Learning Courses-I,CC1,2,0,0,4,4,Artificial Intelligence
II,UNBSL104,Integral Calculus and Differential Equations,BSC3,3,2,1,0,3,Artificial Intelligence
II,UNBSL105,Linear Algebra and Statistics,BSC4,3,2,1,0,3,Artificial Intelligence
II,UNBSL102 / UNBSP102,Environmental Chemistry,BSC5,2,1,0,2,3,Artificial Intelligence
II,UNITL102 / UNITP102,Programming for Problem Solving,ESC3,4,3,0,2,5,Artificial Intelligence
II,UNAIL101 / UNAIP101,Introduction to Artificial Intelligence and Machine Learning,PCC1,2,1,0,2,3,Artificial Intelligence
II,UNXXL1XX / UNXXP1XX,Vocational and Skill Enhancement Elective-II,VSEC2,2,1,0,2,3,Artificial Intelligence
II,UNISL1XX,Indian Knowledge System,IKS,2,2,0,0,2,Artificial Intelligence
II,UNHUP10X,Liberal Learning Courses-II,CC2,2,0,0,4,4,Artificial Intelligence
III,UNBSL201,Discrete Mathematics and Graph Theory,PCC2,4,3,1,0,4,Artificial Intelligence
III,UNCSL201 / UNCSP201,Data Structure and Algorithms,PCC3,4,3,0,2,5,Artificial Intelligence
III,UNXXLXX,Multidisciplinary Minor I,MDM1,2,2,0,0,2,Artificial Intelligence
III,UNAILOXXX,Open Elective I,OE1,4,4,0,0,4,Artificial Intelligence
III,UNMBL221,Engineering Economics and Industrial Management,EEMC1,2,2,0,0,2,Artificial Intelligence
III,UNHUL20X,Humanities Elective,VEC1,2,2,0,0,2,Artificial Intelligence
III,UNAIP210,Minor Project,P,2,0,0,4,4,Artificial Intelligence
IV,UNBSL202,Transform and Numerical Method,PCC4,4,3,1,0,4,Artificial Intelligence
IV,UNAIL201 / UNAIP201,Machine Learning Algorithm,PCC5,4,3,0,2,5,Artificial Intelligence
IV,UNXXLXX,Multidisciplinary Minor II,MDM2,2,2,0,0,2,Artificial Intelligence
IV,UNAILOXXX,Open Elective II,OE2,2,2,0,0,2,Artificial Intelligence
IV,UNXXL1XX / UNXXP1XX,Vocational and Skill Enhancement Elective III,VSEC3,2,1,0,2,3,Artificial Intelligence
IV,UNHUL216 / UNHUP216,Aptitude and Employability Skill,AEC2,2,1,0,2,3,Artificial Intelligence
IV,UNHUL203,Entrepreneurship Development Practices,EEMC2,2,2,0,0,2,Artificial Intelligence
IV,UNHUL204,Universal Human Values 2: Understanding Harmony,VEC2,2,2,0,0,2,Artificial Intelligence
V,UNAIL301 / UNAIP301,Soft Computing,PCC6,4,3,0,2,5,Artificial Intelligence
V,UNCSL301,Formal Language and Automata,PCC7,3,3,0,0,3,Artificial Intelligence
V,UNCSL304,Operating System,PCC8,3,3,0,0,3,Artificial Intelligence
V,UNXXLXXX / UNXXPXXX,Program Elective I,PEC1,4,3,0,2,5,Artificial Intelligence
V,UNXXLXXX / UNXXPXXX,Multidisciplinary Minor III,MDM3,4,3,0,2,5,Artificial Intelligence
V,UNSLXXX,Open Elective III,OE3,2,2,0,0,2,Artificial Intelligence
VI,UNAIL302 / UNAIP302,Natural Language Processing,PCC9,4,3,0,2,5,Artificial Intelligence
VI,UNAIL303 / UNAIP303,Deep Learning,PCC10,4,3,0,2,5,Artificial Intelligence
VI,UNXXLXX / UNXXPXX,Program Elective II,PEC2,4,3,0,2,5,Artificial Intelligence
VI,UNXXLXX,Program Elective III,PEC3,4,4,0,0,4,Artificial Intelligence
VI,UNXXLXX,Multidisciplinary Minor IV,MDM4,2,2,0,0,2,Artificial Intelligence
VI,UNXXL1XX / UNXXP1XX,Vocational and Skill Enhancement Elective IV,VSEC4,2,1,0,2,3,Artificial Intelligence
VII,UNAIL306,Data Networks,PCC11,3,3,0,0,3,Artificial Intelligence
VII,UNAIL401 / UNAIP401,Responsible AI,PCC12,3,2,0,2,4,Artificial Intelligence
VII,UNCSL303 / UNCSP303,Design and Analysis of Algorithms,PCC13,4,3,0,2,5,Artificial Intelligence
VII,UNXXLXX,Program Elective IV,PEC4,4,4,0,0,4,Artificial Intelligence
VII,UNXXLXX,Multidisciplinary Minor V,MDM5,4,4,0,0,4,Artificial Intelligence
VII,UNAIP460,Project,P,4,0,0,8,8,Artificial Intelligence
VIII,UNXXLXX,Program Elective V (MOOCs Based),PEC5,4,4,0,0,4,Artificial Intelligence
VIII,UNISP401,Research Methodology,RM,4,4,0,0,4,Artificial Intelligence
VIII,UNAIP461,Internship I,Internship/OJT,12,0,0,24,24,Artificial Intelligence"""

def sync():
    client = init_supabase_admin() or init_supabase()
    if not client:
        print("[ERROR] Supabase client initialization failed.")
        return

    reader = csv.DictReader(io.StringIO(CURRICULUM_CSV))
    records = list(reader)
    print(f"Loaded {len(records)} curriculum records for sync.")

    success_sub = 0
    success_college_sub = 0

    for r in records:
        sem_roman = r['Semester'].strip()
        sem_num = ROMAN_TO_INT.get(sem_roman, 1)
        code = r['Subject Code'].strip()
        name = r['Subject Name'].strip()
        category = r.get('Course Category', '').strip()
        credits_val = 3
        try:
            credits_val = float(r['Credits'].strip())
        except Exception:
            pass

        # Disambiguate placeholder elective codes with their course category
        is_placeholder = 'X' in code
        stored_code = f"{code} ({category})" if (is_placeholder and category) else code
        primary_code = stored_code.split('/')[0].strip()

        # 1. Check or upsert into subjects table
        subj_res = client.table('subjects').select('id, name, subject_code, aliases')\
            .eq('department_id', AI_DEPT_ID)\
            .eq('subject_code', primary_code)\
            .limit(1).execute()

        if not subj_res.data:
            subj_res = client.table('subjects').select('id, name, subject_code, aliases')\
                .eq('department_id', AI_DEPT_ID)\
                .ilike('name', name)\
                .limit(1).execute()

        subject_id = None
        if subj_res.data:
            subject_id = subj_res.data[0]['id']
            existing_aliases = subj_res.data[0].get('aliases') or []
            if '/' in code:
                parts = [p.strip() for p in code.split('/')]
                for p in parts:
                    if p not in existing_aliases and p != primary_code:
                        existing_aliases.append(p)
            client.table('subjects').update({
                'name': name,
                'subject_code': primary_code,
                'semester': sem_num,
                'aliases': existing_aliases,
                'is_active': True
            }).eq('id', subject_id).execute()
        else:
            aliases = [p.strip() for p in code.split('/')[1:]] if '/' in code else []
            ins = client.table('subjects').insert({
                'department_id': AI_DEPT_ID,
                'name': name,
                'subject_code': primary_code,
                'semester': sem_num,
                'aliases': aliases,
                'is_active': True
            }).execute()
            if ins.data:
                subject_id = ins.data[0]['id']
        success_sub += 1

        # 2. Upsert into college_subjects
        try:
            college_sub_rec = {
                'college_id': GHRCE_COLLEGE_ID,
                'department_id': AI_DEPT_ID,
                'semester': str(sem_num),
                'semester_no': sem_num,
                'subject_name': name,
                'subject_code': stored_code,
                'credits': credits_val,
                'regulation': 'Autonomous Scheme',
                'academic_year': '2025-2026',
                'subject_id': subject_id,
                'is_active': True
            }

            # Check existing by (college, department, semester, subject_code) or subject_id
            existing_cs = client.table('college_subjects').select('id')\
                .eq('college_id', GHRCE_COLLEGE_ID)\
                .eq('department_id', AI_DEPT_ID)\
                .eq('semester', str(sem_num))\
                .eq('subject_code', stored_code)\
                .limit(1).execute()

            if not existing_cs.data and subject_id:
                existing_cs = client.table('college_subjects').select('id')\
                    .eq('college_id', GHRCE_COLLEGE_ID)\
                    .eq('department_id', AI_DEPT_ID)\
                    .eq('semester_no', sem_num)\
                    .eq('subject_id', subject_id)\
                    .limit(1).execute()

            if existing_cs.data:
                client.table('college_subjects').update(college_sub_rec).eq('id', existing_cs.data[0]['id']).execute()
            else:
                client.table('college_subjects').insert(college_sub_rec).execute()
            success_college_sub += 1
        except Exception as e:
            print(f"Warning syncing college_subjects for {name} ({stored_code}): {e}")

    print(f"Sync complete: {success_sub} subjects processed, {success_college_sub} college_subjects registered.")

if __name__ == '__main__':
    sync()
