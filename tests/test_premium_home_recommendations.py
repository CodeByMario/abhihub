from services.recommendation_service import rank_premium_home_documents


def test_premium_home_picks_are_profile_relevant_and_trending_is_deduplicated():
    files = [
        {'id': 'popular-other', 'college_id': 'college-b', 'department_id': 'dept-b', 'view_count': 500},
        {'id': 'same-college', 'college_id': 'college-a', 'department_id': 'dept-c', 'view_count': 5},
        {'id': 'same-department', 'college_id': 'college-a', 'department_id': 'dept-a', 'view_count': 20},
        {'id': 'recommended', 'college_id': 'college-c', 'department_id': 'dept-c', 'view_count': 1},
    ]

    relevant, trending = rank_premium_home_documents(
        files,
        profile={'college_id': 'college-a', 'department_id': 'dept-a'},
        recommended_ids={'recommended'},
        limit=2,
    )

    assert [file['id'] for file in relevant] == ['recommended', 'same-department']
    assert [file['id'] for file in trending] == ['popular-other', 'same-college']
    assert not ({file['id'] for file in relevant} & {file['id'] for file in trending})
