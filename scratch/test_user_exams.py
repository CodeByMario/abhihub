import sys
sys.path.insert(0, '.')
from services.recommendation_service import get_completed_exam_subjects_for_user
from methods.supabase_helper import get_student_profile

for uid in ['bc3fc8cc-52cc-48e5-90d6-dadc4e9a453e', 'e53e385c-da0e-4357-9ec3-40f277176e12', '211d7c97-2a14-48ea-995c-19ac6c371ac9', '3b135f8c-f872-4c50-ad33-2fcc0b9bda97']:
    p = get_student_profile(uid)
    data = p.get('data') if p else {}
    email = data.get('student_email')
    name = data.get('student_name')
    print(f"User {uid} ({email} - {name}):")
    print("  College:", data.get('college_name'), data.get('college_id'))
    print("  Branch:", data.get('branch_name'), data.get('branch_id'))
    print("  Semester:", data.get('semester'))
    res = get_completed_exam_subjects_for_user(user_id=uid)
    print("  Completed exams count:", len(res))
    for r in res[:3]:
        print("   *", r['exam_date'], r['subject_name'], r['semester'])
