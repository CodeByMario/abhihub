import sys
sys.path.insert(0, r'e:\Users\abhihub\New folder\abhihub')
from methods.supabase_helper import supabase

def run_migration():
    print("=== Step 1: Fix Department Abbreviations ===")
    abbr_updates = {
        '6c098781-e0de-4482-b350-55a98f452d20': 'CSE (AI)',
        '7896be22-5ffc-406a-819d-bbda243b9505': 'CSE (AIML)',
        '7a971d60-d075-4750-ac1b-5287ccf7afce': 'CSE (CS)',
        '35900ff2-8e32-4152-bc7f-246c9a05b980': 'CSE (IOT)',
        '76cbf258-9ede-4c7c-99ab-e9eeb4359201': 'MBA',
        '8a5dd1be-d920-42de-9ec7-a18810bb58bb': 'SE',
        '3bd228cf-9fc5-436e-8723-57764ccf1ad0': 'TE',
        'b7e8da49-6c67-409e-8aef-eb4589c2fc42': 'IPS',
        'b665ce32-bec6-4b0d-a599-37a2c632294d': 'ETX',
    }
    for did, abbr in abbr_updates.items():
        supabase.schema('abhihub').table('departments').update({'abbreviation': abbr}).eq('id', did).execute()
        print(f"Updated department {did} -> abbreviation: {abbr}")

    print("\n=== Step 2: Merge Duplicate Departments ===")
    merge_pairs = [
        # (duplicate_id, canonical_id, canonical_name)
        ('4abdea39-4b55-4415-ac83-f178dc7d19c5', '6c098781-e0de-4482-b350-55a98f452d20', 'Computer Science & Engineering (AI)'),
        ('142bb8f2-eb80-4c57-8ee7-299505db70a6', '7896be22-5ffc-406a-819d-bbda243b9505', 'Computer Science & Engineering (AIML)'),
        ('48def74c-f644-48a0-96eb-18c40a516136', '35900ff2-8e32-4152-bc7f-246c9a05b980', 'Computer Science & Engineering (IoT)'),
        ('81451c98-610a-4dcd-bc2f-d76579ce81cd', '64e63896-00b0-481c-ba04-a601909273d3', 'Electronics and Telecommunication Engineering'),
    ]

    for dup_id, canon_id, name in merge_pairs:
        print(f"\nMerging {dup_id} -> {canon_id} ({name}):")
        
        # 1. Repoint subjects
        res = supabase.schema('abhihub').table('subjects').update({'department_id': canon_id}).eq('department_id', dup_id).execute()
        print(f"  Repointed subjects: {len(res.data)}")

        # 2. Repoint exam_schedules
        res = supabase.schema('abhihub').table('exam_schedules').update({'department_id': canon_id}).eq('department_id', dup_id).execute()
        print(f"  Repointed exam_schedules: {len(res.data)}")

        # 3. Repoint documents
        try:
            res = supabase.schema('abhihub').table('documents').update({'department_id': canon_id}).eq('department_id', dup_id).execute()
            print(f"  Repointed documents: {len(res.data)}")
        except Exception as e:
            print(f"  Documents repoint: {e}")

        # 4. Repoint college_subjects
        try:
            res = supabase.schema('abhihub').table('college_subjects').update({'department_id': canon_id}).eq('department_id', dup_id).execute()
            print(f"  Repointed college_subjects: {len(res.data)}")
        except Exception as e:
            print(f"  College_subjects repoint: {e}")

        # 5. Repoint profiles
        try:
            res = supabase.schema('abhihub').table('profiles').update({'department_id': canon_id}).eq('department_id', dup_id).execute()
            print(f"  Repointed profiles: {len(res.data)}")
        except Exception as e:
            print(f"  Profiles repoint: {e}")

        # 6. Handle college_departments links
        dup_links = supabase.schema('abhihub').table('college_departments').select('college_id').eq('department_id', dup_id).execute().data
        for dl in dup_links:
            cid = dl['college_id']
            # Check if link to canonical already exists
            exists = supabase.schema('abhihub').table('college_departments').select('college_id').eq('college_id', cid).eq('department_id', canon_id).execute().data
            if not exists:
                supabase.schema('abhihub').table('college_departments').insert({'college_id': cid, 'department_id': canon_id}).execute()
                print(f"  Added college_departments link: {cid} <---> {canon_id}")
            # Delete old link
            supabase.schema('abhihub').table('college_departments').delete().eq('college_id', cid).eq('department_id', dup_id).execute()
            print(f"  Removed obsolete link: {cid} <---> {dup_id}")

        # 7. Mark duplicate inactive and merged
        supabase.schema('abhihub').table('departments').update({
            'is_active': False,
            'merged_into': canon_id
        }).eq('id', dup_id).execute()
        print(f"  Marked {dup_id} as is_active=False, merged_into={canon_id}")

    print("\n=== Step 3: Link Missing College Departments ===")
    needed_links = [
        ('6cb7003b-e434-4296-9636-1a2b154af357', 'f0162277-54e1-4eed-a51d-dc696fb6b12a'), # GHRCEM <---> DS
        ('e5afcadb-0212-472b-9b38-2a71cf367592', '7896be22-5ffc-406a-819d-bbda243b9505'), # KDKCE <---> CSE (AIML)
        ('86673f92-5fb7-41d2-b3ef-947f09793220', '6c098781-e0de-4482-b350-55a98f452d20'), # SVPCET <---> CSE (AI)
        ('1e9c2658-7f61-4db3-8560-db5136c6a2a8', 'f65efcc5-e398-4654-98e8-949e946f96cb'), # GHRU <---> CSE
        ('e6aeed10-bc17-411a-9e06-2a203d891e21', 'f65efcc5-e398-4654-98e8-949e946f96cb'), # GHRSTU <---> CSE
        ('7ef9e6bf-4347-4851-bf48-347275e71bbb', 'f65efcc5-e398-4654-98e8-949e946f96cb'), # SVC <---> CSE
        ('3a49ffcc-be33-4ce3-81fc-ab43ca7a5e68', '039b8b35-ddef-4a54-a6d6-a0706d208a1f'), # GPA <---> EE
        ('60a92d89-ff7f-42b0-8f59-38dc15517fce', '340e6cb1-f598-4860-9393-8fc4b3cc9442'), # AH <---> IT
        ('60a92d89-ff7f-42b0-8f59-38dc15517fce', 'ae3269b7-b0f5-4427-8c76-cceac2285644'), # AH <---> ALL
    ]
    for cid, did in needed_links:
        exists = supabase.schema('abhihub').table('college_departments').select('college_id').eq('college_id', cid).eq('department_id', did).execute().data
        if not exists:
            supabase.schema('abhihub').table('college_departments').insert({'college_id': cid, 'department_id': did}).execute()
            print(f"Linked College {cid} <---> Dept {did}")

    print("\n=== All Steps Completed Successfully ===")

if __name__ == '__main__':
    run_migration()
