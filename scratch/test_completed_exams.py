import zoneinfo
from datetime import datetime
from services.recommendation_service import get_completed_exam_subjects_for_user

kolkata = zoneinfo.ZoneInfo('Asia/Kolkata')
now = datetime.now(kolkata)
today_str = now.strftime('%Y-%m-%d')
time_str = now.strftime('%H:%M:%S')

print(f"Current Kolkata Time: {today_str} {time_str}")

# Test profile 1: GHRCE AI Sem 3
p1 = {
    'college_id': '87928d20-edb3-4185-94e3-b0678470e850',
    'branch_id': '900531a4-9337-4ef8-88d5-e0001531a4ce',
    'semester': '3',
    'degree': 'B.Tech'
}
res1 = get_completed_exam_subjects_for_user(prof_data=p1)
print(f"GHRCE AI Sem 3 completed exams count: {len(res1)}")
for r in res1:
    print(f" - {r['exam_date']} | {r['subject_name']} ({r['subject_code']}) | {r['exam_type']}")
    assert r['exam_date'] <= today_str, f"Exam date {r['exam_date']} is in future!"
    if r['exam_date'] == today_str:
        assert r['end_time'] <= time_str

# Test profile 2: KDK Sem 3 AIDS (starts 25/11/2026, today is 22/11/2026)
p2 = {
    'college_id': 'e5afcadb-0212-472b-9b38-2a71cf367592',
    'branch_id': '900531a4-9337-4ef8-88d5-e0001531a4ce',
    'semester': '3',
    'degree': 'B.Tech'
}
res2 = get_completed_exam_subjects_for_user(prof_data=p2)
print(f"KDK AIDS Sem 3 completed exams count (should be 0 because KDK exams start 25/11/2026): {len(res2)}")
assert len(res2) == 0, f"Expected 0 completed exams for KDK before 25/11/2026, got {len(res2)}"

print("All completed exam filter assertions PASSED successfully!")
