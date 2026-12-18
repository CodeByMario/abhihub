"""Reusable Cloudflare Turnstile CAPTCHA verification helper and Flask decorator."""

import logging
import os
from functools import wraps

import requests
from flask import jsonify, request

TURNSTILE_VERIFY_URL = 'https://challenges.cloudflare.com/turnstile/v0/siteverify'


def is_turnstile_enabled() -> bool:
    """Return True when Turnstile secret is configured."""
    return bool(os.environ.get('TURNSTILE_SECRET', '').strip())


def extract_turnstile_token() -> str:
    """Extract Turnstile response token from headers, JSON body, or form data."""
    header_token = (request.headers.get('X-Turnstile-Token') or '').strip()
    if header_token:
        return header_token

    json_data = request.get_json(silent=True) or {}
    if isinstance(json_data, dict):
        token = (
            json_data.get('turnstile_token')
            or json_data.get('cf-turnstile-response')
            or ''
        )
        if isinstance(token, str) and token.strip():
            return token.strip()

    form_token = (
        request.form.get('cf-turnstile-response')
        or request.form.get('turnstile_token')
        or ''
    )
    return form_token.strip()


def verify_turnstile_token(token: str, remote_ip: str = '') -> tuple[bool, str]:
    """Verify a Turnstile token with Cloudflare siteverify API."""
    secret = os.environ.get('TURNSTILE_SECRET', '').strip()
    if not secret:
        return True, ''
    if not token:
        return False, 'Please complete the security check'

    try:
        resp = requests.post(
            TURNSTILE_VERIFY_URL,
            data={'secret': secret, 'response': token, 'remoteip': remote_ip},
            timeout=5,
        )
        resp.raise_for_status()
        result = resp.json()
    except Exception as exc:
        logging.warning('[Turnstile] siteverify error: %s', exc)
        return False, 'Security check failed'

    if not result.get('success'):
        return False, 'Security check failed'
    return True, ''


def verify_turnstile_request():
    """Verify the current Flask request; returns None if valid or a (response, 403) tuple."""
    if not is_turnstile_enabled():
        return None
    token = extract_turnstile_token()
    if not token:
        return jsonify({'success': False, 'error': 'Please complete the security check'}), 403
    client_ip = (request.headers.get('X-Forwarded-For', request.remote_addr) or '').split(',')[0].strip()
    ok, error_msg = verify_turnstile_token(token, client_ip)
    if not ok:
        return jsonify({'success': False, 'error': error_msg}), 403
    return None


def require_turnstile(f):
    """Decorator enforcing Cloudflare Turnstile verification on a Flask route."""
    @wraps(f)
    def decorated(*args, **kwargs):
        error_response = verify_turnstile_request()
        if error_response is not None:
            return error_response
        return f(*args, **kwargs)
    return decorated
