import io
import os

os.environ.setdefault('FLASK_ENV', 'testing')
os.environ.setdefault('SECRET_KEY', 't' * 48)

from flask import Flask

from methods import backpressure


def _client(monkeypatch, active, user=None):
    application = Flask(__name__)
    application.secret_key = 'test'
    backpressure.install_backpressure(application)
    application.add_url_rule('/page', 'page', lambda: 'ok')
    monkeypatch.setenv('MAX_INFLIGHT_REQUESTS', '10')
    monkeypatch.setattr(backpressure, '_active', active)
    client = application.test_client()
    if user:
        with client.session_transaction() as sess:
            sess['user'] = user
    return client


def test_free_user_shed_but_premium_admitted(monkeypatch):
    busy = _client(monkeypatch, 8).get('/page')
    assert busy.status_code == 503 and busy.headers['Retry-After'] == '3'
    assert _client(monkeypatch, 8, {'is_premium': True}).get('/page').status_code == 200


def test_slot_is_released(monkeypatch):
    client = _client(monkeypatch, 0)
    assert client.get('/page').status_code == 200
    assert backpressure._active == 0


def test_attachment_content_must_match_extension():
    import app
    assert app.validate_attachment_content(io.BytesIO(b'PK\x03\x04rest'), 'a.docx')
    assert not app.validate_attachment_content(io.BytesIO(b'MZ\x90\x00'), 'a.docx')
    assert not app.validate_attachment_content(io.BytesIO(b'<html>'), 'a.pdf')


def test_redirect_to_internal_host_is_blocked(monkeypatch):
    import pytest
    from methods import safe_fetch

    class Redirect:
        status_code = 302
        headers = {'Location': 'http://169.254.169.254/latest/'}

        def close(self):
            pass

    monkeypatch.setattr(safe_fetch.requests, 'get', lambda url, **kw: Redirect())
    with pytest.raises(ValueError):
        safe_fetch.safe_get('https://res.cloudinary.com/x')


def test_revoked_session_is_ended(monkeypatch):
    from app import app
    from services import admin_service
    monkeypatch.setattr(admin_service, 'get_user_token_version', lambda uid: 2)
    client = app.test_client()
    with client.session_transaction() as sess:
        sess['user'] = {'uid': 'u1', 'email': 'a@b.c'}
    response = client.get('/api/anything', base_url='http://localhost')
    assert response.status_code == 401


def test_admin_gate(monkeypatch):
    from app import app
    monkeypatch.setenv('ADMIN_ALLOWED_IPS', '10.0.0.0/8')
    assert app.test_client().get('/admin', base_url='http://localhost').status_code == 404
