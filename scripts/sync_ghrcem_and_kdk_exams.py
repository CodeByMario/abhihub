import sys
import json
import re
sys.path.insert(0, r'e:\Users\abhihub\New folder\abhihub')
from methods.supabase_helper import supabase

GHRCEM_ID = "6cb7003b-e434-4296-9636-1a2b154af357"
KDK_ID = "e5afcadb-0212-472b-9b38-2a71cf367592"

def sync_exams():
    print("=== Step 1: Ensure Necessary Departments Exist & Linked to GHRCEM ===")
    known_depts = {
        "CSE": "f65efcc5-e398-4654-98e8-949e946f96cb",
        "AI": "900531a4-9337-4ef8-88d5-e0001531a4ce",
        "IT": "340e6cb1-f598-4860-9393-8fc4b3cc9442",
        "DS": "f0162277-54e1-4eed-a51d-dc696fb6b12a",
        "CYS": "7a971d60-d075-4750-ac1b-5287ccf7afce",
        "Civil": "bd5450ee-a3ee-4b86-a073-64ed83d6c4d2",
        "CVE": "bd5450ee-a3ee-4b86-a073-64ed83d6c4d2",
        "EE": "039b8b35-ddef-4a54-a6d6-a0706d208a1f",
        "ELE": "039b8b35-ddef-4a54-a6d6-a0706d208a1f",
        "ETC": "64e63896-00b0-481c-ba04-a601909273d3",
        "E &TC": "64e63896-00b0-481c-ba04-a601909273d3",
        "ME": "e7c28e85-91c0-4c59-b862-90872615004a",
        "MECH": "e7c28e85-91c0-4c59-b862-90872615004a",
        "MEC": "e7c28e85-91c0-4c59-b862-90872615004a",
        "ALL": "ae3269b7-b0f5-4427-8c76-cceac2285644",
    }
    
    extra_depts = [
        ("BBA", "Bachelor of Business Administration"),
        ("BCA", "Bachelor of Computer Applications"),
        ("BCA (Old Scheme)", "Bachelor of Computer Applications (Old Scheme)"),
        ("BCCA", "Bachelor of Commerce in Computer Application"),
        ("MCA", "Master of Computer Applications"),
        ("BSC-CS", "B.Sc Computer Science"),
        ("BSC-CYS", "B.Sc Cyber Security"),
    ]
    
    for abbr, name in extra_depts:
        res = supabase.schema('abhihub').table('departments').select('id').eq('abbreviation', abbr).execute().data
        if res:
            known_depts[abbr] = res[0]['id']

    # Ensure ALL referenced department IDs exist in college_departments for GHRCEM
    all_needed_dept_ids = set(known_depts.values())
    cd_links = supabase.schema('abhihub').table('college_departments').select('department_id').eq('college_id', GHRCEM_ID).execute().data
    existing_dept_ids = set(l['department_id'] for l in cd_links)
    
    for did in all_needed_dept_ids:
        if did not in existing_dept_ids:
            supabase.schema('abhihub').table('college_departments').insert({'college_id': GHRCEM_ID, 'department_id': did}).execute()
            print(f"Linked GHRCEM to department {did}")

    print("\n=== Step 2: Load Parsed GHRCEM Schedules ===")
    with open(r"C:\Users\abhij\.gemini\antigravity\brain\6da08edf-0887-4ae4-9ed2-c2d28c26986e\scratch\parsed_ghrcem_schedules.json", "r", encoding="utf-8") as f:
        schedules = json.load(f)
    print(f"Loaded {len(schedules)} GHRCEM schedules from PDF.")

    print("\n=== Step 3: Resolve / Create Subjects ===")
    existing_subjects = supabase.schema('abhihub').table('subjects').select('id, subject_code, name, semester').execute().data
    subject_map = {s['subject_code'].upper(): s for s in existing_subjects if s.get('subject_code')}
    
    rows_to_insert = []
    
    for item in schedules:
        code = item['code'].strip().upper()
        name = item['name'].strip()
        sem_no = item['semester_no']
        branch = item['branch']
        dept_id = known_depts.get(branch, known_depts.get("ALL"))

        subj = subject_map.get(code)
        if not subj:
            words = re.findall(r'[A-Za-z0-9]+', name)
            abbr = "".join(w[0].upper() for w in words if w.lower() not in ('and', 'in', 'of', 'for', 'with', 'to', 'the', '&'))
            if not abbr:
                abbr = code[:8]
            
            ins = supabase.schema('abhihub').table('subjects').insert({
                'name': name,
                'subject_code': code,
                'department_id': dept_id,
                'abbreviation': abbr[:10],
                'semester': [sem_no]
            }).execute().data[0]
            subj = ins
            subject_map[code] = subj
            print(f"Created subject [{code}] {name}")

        rows_to_insert.append({
            'college_id': GHRCEM_ID,
            'subject_id': subj['id'],
            'department_id': dept_id,
            'programme': item.get('prog', 'B.Tech'),
            'semester': item['semester'],
            'semester_no': sem_no,
            'exam_date': item['date'],
            'start_time': item['start'],
            'end_time': item['end'],
            'exam_type': 'THEORY',
            'academic_term': 'Winter 2026',
            'is_active': True
        })

    print(f"\n=== Step 4: Ensure exam_schedules Has Only GHRCEM & KDK ===")
    # Delete non-KDK and non-GHRCEM
    supabase.schema('abhihub').table('exam_schedules').delete().neq('college_id', KDK_ID).execute()
    print("Purged any older non-KDK exam schedules.")

    # Insert GHRCEM records in batches of 50
    batch_size = 50
    inserted_count = 0
    for i in range(0, len(rows_to_insert), batch_size):
        batch = rows_to_insert[i:i+batch_size]
        ins_res = supabase.schema('abhihub').table('exam_schedules').insert(batch).execute()
        inserted_count += len(ins_res.data or [])
        print(f"Inserted batch {i//batch_size + 1}: {len(ins_res.data or [])} rows")

    print(f"\nTotal GHRCEM records inserted: {inserted_count}")

    print("\n=== Step 5: Final Verification ===")
    all_scheds = supabase.schema('abhihub').table('exam_schedules').select('college_id, semester_no').execute().data
    from collections import Counter
    c_counts = Counter(s['college_id'] for s in all_scheds)
    colleges = supabase.schema('abhihub').table('colleges').select('id, name, abbreviation').in_('id', list(c_counts.keys())).execute().data
    for c in colleges:
        print(f"College: {c['name']} ({c['abbreviation']}) -> {c_counts[c['id']]} schedules")

if __name__ == '__main__':
    sync_exams()
