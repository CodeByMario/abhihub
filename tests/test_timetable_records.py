from unittest.mock import MagicMock, patch

from services import timetable_service as service
from services import academic_calendar_service as calendar


def test_semester_filter_uses_existing_text_column():
    query = MagicMock()
    service._apply_semester_filter(query, "3")
    query.or_.assert_called_once_with("semester.eq.III,semester.eq.3")


def test_empty_semester_does_not_query_adjacent_semester():
    client = MagicMock()
    query = MagicMock()
    client.table.return_value = query
    for method in ("select", "eq", "or_", "order", "limit"):
        getattr(query, method).return_value = query
    query.execute.return_value.data = []
    with patch.object(service, "init_supabase_admin", return_value=client):
        result = service.get_timetables({"college_id": "college", "semester": "3"})
    assert result["success"] is True
    assert result["exams"] == [] and result["classes"] == []
    assert [call.args[0] for call in client.table.call_args_list] == ["exam_schedules", "class_schedules"]


def test_class_insert_preserves_details():
    client = MagicMock()
    query = MagicMock()
    client.table.return_value = query
    query.insert.return_value.execute.return_value.data = [{"id": "class-1"}]
    data = {
        "college_id": "college", "department_id": "dept", "subject_id": "subject",
        "semester": "3", "section": "B", "day_of_week": "1",
        "start_time": "09:00", "end_time": "10:00", "room_number": "204",
        "programme": "B.Tech", "academic_term": "Winter 2026",
        "faculty_name": "Faculty", "session_type": "Lab", "batch": "B1",
        "subject_name": "Networks",
    }
    with patch.object(service, "init_supabase_admin", return_value=client), patch.object(service, "_invalidate_tt_cache"):
        result = service.submit_user_class_entry(data, user={"id": "user"})
    assert result["success"] is True
    record = query.insert.call_args.args[0]
    assert record["program"] == data["programme"]
    assert record["semester_no"] == 3
    for key in ("academic_term", "faculty_name", "session_type", "batch", "room_number", "section"):
        assert record[key] == data[key]
    assert record["semester"] == "III"


def test_missing_calendar_does_not_return_another_colleges_dates():
    client = MagicMock()
    query = MagicMock()
    client.table.return_value = query
    for method in ("select", "eq", "order", "limit"):
        getattr(query, method).return_value = query
    query.execute.return_value.data = []
    with patch.object(calendar, "init_supabase_admin", return_value=client):
        result = calendar.get_college_academic_schedule("other-college")
    assert result["schedule"] == {}
    assert result["not_found"] is True
