import pytest

from methods.upload_metadata import parse_upload_units


@pytest.mark.parametrize(('values', 'expected'), [
    (['1,2,3,4,5'], [1, 2, 3, 4, 5]),
    (['1, 3', '5', '3'], [1, 3, 5]),
    (['All Units'], [1, 2, 3, 4, 5]),
    (['Unit 2', 'Unit 4'], [2, 4]),
    (['', '0,6,invalid'], []),
])
def test_parse_upload_units(values, expected):
    assert parse_upload_units(values) == expected


def test_upload_progress_is_scoped_to_user_and_upload(monkeypatch):
    from methods import upload_progress

    values = {}
    monkeypatch.setattr(upload_progress, "cache_set_json",
                        lambda key, value, ttl_seconds: values.update({key: value}))
    monkeypatch.setattr(upload_progress, "cache_get_json", values.get)
    upload_progress.set_upload_stage("user-a", "upload-1", "store")
    assert upload_progress.get_upload_stage("user-a", "upload-1") == {"stage": "store"}
    assert upload_progress.get_upload_stage("user-b", "upload-1") is None
    assert upload_progress.get_upload_stage("user-a", "upload-2") is None
