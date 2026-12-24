from routes.library import _serialize_study_kit_file, _validate_study_kit_metadata


def test_study_kit_uses_linked_subject_semester_and_optional_session():
    doc = {
        "id": "doc", "document_category": "papers", "college_id": "college",
        "department_id": "dept", "exam_type": "END",
        "subjects": {"name": "Networks", "subject_code": "CS301", "semester": [3]},
        "description": "{}",
    }
    result = _serialize_study_kit_file(doc)
    assert result["sem"] == "III"
    assert result["missing"] is False


def test_ambiguous_subject_semesters_are_not_guessed():
    doc = {
        "id": "doc", "document_category": "notes", "college_id": "college",
        "department_id": "dept", "subjects": {"semester": [3, 4]},
        "description": '{"units":[1]}',
    }
    result = _serialize_study_kit_file(doc)
    assert not result["sem"]
    assert result["missing"] is True


def test_optional_metadata_matches_upload_rules():
    common = {"college_id": "college", "department_id": "dept", "semester": "III"}
    for dtype, extra in [
        ("pyq", {"exam_type": "END"}),
        ("notes", {"units": [1, 2]}),
        ("lab", {"practical_kind": "Record"}),
    ]:
        _, error = _validate_study_kit_metadata(dtype, {**common, **extra})
        assert error is None
