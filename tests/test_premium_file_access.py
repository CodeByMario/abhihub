from unittest.mock import MagicMock, patch

from data.pricing import has_document_access, has_premium_file_access
from app import app


def _premium_profile_result(profile):
    result = MagicMock()
    result.data = [profile] if profile else []
    return result


def _document_access_result(enabled):
    result = MagicMock()
    result.data = [{'premium_free_access': enabled}]
    return result


def test_premium_included_file_requires_active_database_entitlement():
    client = MagicMock()
    client.table.return_value.select.return_value.eq.return_value.limit.return_value.execute.side_effect = [
        _premium_profile_result({
            'subscription_tier': 'premium',
            'subscription_expires_at': '2999-01-01T00:00:00+00:00',
        }),
        _document_access_result(True),
    ]
    document = {
        'id': 'doc-included',
        'premium_free_access': False,
    }

    with patch('methods.supabase_helper.init_supabase_admin', return_value=client), \
         patch('methods.supabase_helper.init_supabase', return_value=None):
        assert has_premium_file_access('premium-user', document)
    assert document['premium_free_access'] is True


def test_premium_file_access_uses_latest_database_flag_for_cached_documents():
    client = MagicMock()
    client.table.return_value.select.return_value.eq.return_value.limit.return_value.execute.side_effect = [
        _premium_profile_result({
            'subscription_tier': 'premium',
            'subscription_expires_at': '2999-01-01T00:00:00+00:00',
        }),
        _document_access_result(True),
    ]
    document = {
        'is_paid': True,
        'price': 49,
        'premium_free_access': False,
    }

    with patch('methods.supabase_helper.init_supabase_admin', return_value=client), \
         patch('methods.supabase_helper.init_supabase', return_value=None):
        assert has_document_access('premium-user', 'doc-cached-false', document)
    assert document['premium_free_access'] is True


def test_premium_file_access_respects_admin_revocation_despite_cached_true():
    client = MagicMock()
    client.table.return_value.select.return_value.eq.return_value.limit.return_value.execute.side_effect = [
        _premium_profile_result({
            'subscription_tier': 'premium',
            'subscription_expires_at': '2999-01-01T00:00:00+00:00',
        }),
        _document_access_result(False),
    ]

    with patch('methods.supabase_helper.init_supabase_admin', return_value=client), \
         patch('methods.supabase_helper.init_supabase', return_value=None):
        assert not has_premium_file_access(
            'premium-user',
            {'id': 'doc-revoked', 'premium_free_access': True},
        )


def test_premium_included_file_denies_expired_or_nonpremium_users():
    client = MagicMock()
    client.table.return_value.select.return_value.eq.return_value.limit.return_value.execute.return_value = (
        _premium_profile_result({
            'subscription_tier': 'premium',
            'subscription_expires_at': '2000-01-01T00:00:00+00:00',
        })
    )

    with patch('methods.supabase_helper.init_supabase_admin', return_value=client), \
         patch('methods.supabase_helper.init_supabase', return_value=None):
        assert not has_premium_file_access(
            'expired-user',
            {'id': 'doc-expired', 'premium_free_access': True},
        )
        assert not has_premium_file_access(
            'free-user',
            {'id': 'doc-free-user', 'premium_free_access': True},
        )
        assert not has_premium_file_access(
            None,
            {'id': 'doc-no-user', 'premium_free_access': True},
        )


def test_premium_inclusion_does_not_make_file_free_for_nonpremium_users():
    document = {
        'id': 'doc-paid',
        'is_paid': True,
        'price': 49,
        'premium_free_access': True,
        'uploader_id': 'seller',
    }

    with app.test_request_context():
        with patch('methods.supabase_helper.init_supabase_admin', return_value=None), \
             patch('methods.supabase_helper.init_supabase', return_value=None):
            assert not has_document_access('free-user', 'doc-paid', document)


def test_protected_file_api_allows_active_premium_when_flagged():
    from flask import session
    from routes.api import has_document_access as api_has_document_access

    client = MagicMock()
    client.table.return_value.select.return_value.eq.return_value.limit.return_value.execute.side_effect = [
        _premium_profile_result({
            'subscription_tier': 'premium',
            'subscription_expires_at': '2999-01-01T00:00:00+00:00',
        }),
        _document_access_result(True),
    ]
    document = {
        'id': 'doc-paid',
        'is_paid': True,
        'price': 49,
        'premium_free_access': True,
    }

    with app.test_request_context():
        session['user'] = {'uid': 'premium-user', 'role': 'student'}
        with patch('methods.supabase_helper.init_supabase_admin', return_value=client), \
             patch('methods.supabase_helper.init_supabase', return_value=None):
            assert api_has_document_access('premium-user', 'doc-paid', document)


def test_admin_can_toggle_premium_file_inclusion(monkeypatch):
    monkeypatch.setitem(app.config, 'WTF_CSRF_ENABLED', False)
    client = app.test_client()
    with client.session_transaction() as session:
        session['user'] = {
            'uid': '00000000-0000-4000-8000-000000000123',
            'email': 'admin@example.test',
            'role': 'admin',
        }

    db = MagicMock()
    db.table.return_value.update.return_value.eq.return_value.eq.return_value.gt.return_value.select.return_value.execute.return_value.data = [{
        'id': 'doc-paid',
        'is_paid': True,
        'price': 49,
        'premium_free_access': True,
    }]
    with patch('routes.admin.init_supabase_admin', return_value=db), \
         patch('routes.admin.init_supabase', return_value=None), \
         patch('routes.admin.log_admin_action'):
        response = client.post(
            '/api/admin/files/doc-paid/premium-access',
            json={'premium_free_access': True},
        )

    assert response.status_code == 200
    assert response.get_json()['document']['premium_free_access'] is True
    db.table.return_value.update.assert_called_once_with({'premium_free_access': True})


def test_admin_file_list_remains_available_before_premium_access_migration():
    from services.admin_service import list_files

    db = MagicMock()
    initial_query = MagicMock()
    initial_query.order.return_value.range.return_value.execute.side_effect = Exception(
        "{'message': 'column documents.premium_free_access does not exist', 'code': '42703'}"
    )
    fallback_query = MagicMock()
    fallback_result = MagicMock()
    fallback_result.data = [{'id': 'doc-1', 'title': 'Existing file'}]
    fallback_result.count = 1
    fallback_query.order.return_value.range.return_value.execute.return_value = fallback_result
    db.table.return_value.select.side_effect = [initial_query, fallback_query]

    with patch('services.admin_service.get_db', return_value=db):
        result = list_files()

    assert result['success'] is True
    assert result['files'][0]['premium_free_access'] is False
