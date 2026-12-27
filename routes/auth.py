import os
import logging
from functools import wraps
from datetime import datetime
from flask import (
    Blueprint, session, request, redirect, url_for, jsonify, abort,
    render_template, make_response, current_app
)

auth_bp = Blueprint('auth', __name__)

ADMIN_EMAILS = [
    e.strip().lower()
    for e in (os.getenv('ADMIN_EMAILS') or os.getenv('ADMIN_EMAIL') or '').split(',')
    if e.strip()
]


def is_safe_redirect_url(target):
    """Ensure redirect targets are relative same-site paths to prevent Open Redirect vulnerabilities."""
    if not target or not isinstance(target, str):
        return False
    return target.startswith('/') and not target.startswith('//') and '\\' not in target and '://' not in target


def _is_api_request() -> bool:
    """Detect if the current request is an API call expecting JSON response."""
    return (
        request.path.startswith(('/api/', '/admin/api/', '/store-room/api/'))
        or request.is_json
        or request.headers.get('Accept', '').find('application/json') != -1
    )


def auth_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user' not in session:
            if _is_api_request():
                return jsonify({'success': False, 'message': 'Unauthorized', 'error': 'Authentication required'}), 401
            next_url = request.full_path if request.query_string else request.path
            return redirect(url_for('auth.login', next=next_url))

        return f(*args, **kwargs)
    return decorated_function


@auth_bp.before_app_request
def enforce_session_version():
    """End sessions that were revoked (force logout or "log out other devices").

    Runs for every page and API, not only @auth_required ones.
    """
    if request.path.startswith(('/static/', '/health')) or request.path in ('/auth', '/logout'):
        return None
    # During admin "view as", session['user'] is someone else.
    if session.get('view_as'):
        return None
    user = session.get('user') or {}
    uid = user.get('uid') or user.get('id')
    if not uid:
        return None
    try:
        from services.admin_service import get_user_token_version
        current_version = get_user_token_version(uid)
    except Exception:
        return None
    if current_version is None or current_version <= session.get('token_version', 1):
        return None
    session.clear()
    if _is_api_request():
        return jsonify({'success': False, 'message': 'Session expired or revoked. Please log in again.'}), 401
    return redirect(url_for('auth.login', next=request.path))


@auth_bp.route('/settings/devices')
@auth_required
def login_devices():
    """Recent sign-ins, with a button to log out every other device."""
    user = session.get('user') or {}
    sessions = []
    try:
        from methods.supabase_helper import init_supabase_admin, init_supabase
        db = init_supabase_admin() or init_supabase()
        if db:
            sessions = (db.table('user_sessions')
                        .select('id,login_time,logout_time,device_type,ip_address,user_agent')
                        .eq('user_id', user.get('uid')).order('login_time', desc=True).limit(20).execute()).data or []
    except Exception as e:
        logging.warning("[AUTH] Device list failed (error_type=%s)", type(e).__name__)
    return render_template('account_devices.html', sessions=sessions, current_id=session.get('session_id'))


@auth_bp.route('/api/account/logout-others', methods=['POST'])
@auth_required
def logout_other_devices():
    import time
    from methods.supabase_helper import init_supabase_admin, init_supabase
    from services import admin_service
    uid = (session.get('user') or {}).get('uid')
    db = init_supabase_admin() or init_supabase()
    current = admin_service.get_user_token_version(uid) if db else None
    if current is None:
        return jsonify({'success': False, 'message': 'Could not do that right now. Please try again.'}), 503
    new_version = current + 1
    db.table('profiles').update({'token_version': new_version}).eq('id', uid).execute()
    admin_service._token_version_cache[uid] = {'version': new_version, 'time': time.time()}
    session['token_version'] = new_version
    return jsonify({'success': True})


def is_admin_user(user: dict) -> bool:
    """Check if session user has administrative privileges (moderator, admin, or superadmin)."""
    if not user or not isinstance(user, dict):
        return False
    user_email = (user.get('email') or '').lower().strip()
    user_role = (user.get('role') or '').lower().strip()
    if user_role in ('admin', 'superadmin', 'moderator') or bool(user.get('is_admin')):
        return True
    active_admin_emails = ADMIN_EMAILS or ['abhihub.02@gmail.com']
    return bool(user_email and user_email in active_admin_emails)


def role_required(min_role: str = 'admin'):
    """
    Role-based access decorator supporting hierarchy:
    superadmin (40) > admin (30) > moderator (20) > student (5).
    """
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            user = session.get('user')
            if not user:
                if _is_api_request():
                    return jsonify({'success': False, 'message': 'Unauthorized: Please log in'}), 401
                next_url = request.full_path if request.query_string else request.path
                return redirect(url_for('auth.login', next=next_url))

            from services.admin_service import has_min_role, get_user_role
            if not has_min_role(user, min_role):
                user_role = get_user_role(user)
                if _is_api_request():
                    return jsonify({
                        'success': False,
                        'message': f"Forbidden: '{min_role}' privileges required (current: '{user_role}')"
                    }), 403
                abort(403)
            return f(*args, **kwargs)
        return decorated_function
    return decorator


# Convenience aliases
admin_required = role_required('admin')
moderator_required = role_required('moderator')
superadmin_required = role_required('superadmin')


def log_admin_action(action: str, target: str = None, details: dict = None):
    """Structured audit logging for administrative modifications; persists to DB."""
    try:
        user = session.get('user', {})
        admin_email = user.get('email', 'unknown')
        admin_id = user.get('uid') or user.get('id', 'unknown')
        client_ip = request.headers.get('X-Forwarded-For', request.remote_addr or '').split(',')[0].strip()
        user_agent = request.headers.get('User-Agent', '')

        from services.admin_service import record_audit_log
        record_audit_log(
            admin_id=admin_id,
            admin_email=admin_email,
            action=action,
            target_type='action',
            target_id=target,
            new_value=details,
            ip_address=client_ip,
            user_agent=user_agent
        )
    except Exception as e:
        logging.warning("Failed to record admin audit log (error_type=%s)", type(e).__name__)


@auth_bp.route('/auth-callback')
def auth_callback():
    """Handle OAuth callback from Supabase"""
    try:
        next_url = request.args.get('next', '')
        dest = next_url if is_safe_redirect_url(next_url) else url_for('app_pages.app_shell')
        if 'user' in session:
            return redirect(dest)
        else:
            return render_template('site/login.html')
    except Exception as e:
        logging.debug("Auth callback failed (error_type=%s)", type(e).__name__)
        return redirect(url_for('auth.login'))


@auth_bp.route('/login')
def login():
    if 'user' in session:
        next_url = request.args.get('next', '').strip()
        if is_safe_redirect_url(next_url) and next_url not in ('/', '/landing'):
            dest = next_url
        else:
            dest = url_for('app_pages.app_shell')
        return redirect(dest)
    else:
        return render_template('site/login.html')


@auth_bp.route('/signup')
def signup():
    if 'user' in session:
        return redirect(url_for('app_pages.app_shell'))
    else:
        return render_template('site/signup.html')


@auth_bp.route('/register')
def register():
    """Register page (alias for signup)"""
    return redirect(url_for('auth.signup'))


@auth_bp.route('/reset-password')
def reset_password():
    if 'user' in session:
        return redirect(url_for('app_pages.app_shell'))
    else:
        return render_template('forgot_password.html')


@auth_bp.route('/reset-password-confirm')
def reset_password_confirm():
    """Handle password reset confirmation from Supabase email link"""
    try:
        return render_template('reset_password_form.html')
    except Exception as e:
        logging.debug("Password reset confirm failed (error_type=%s)", type(e).__name__)
        return redirect(url_for('auth.reset_password'))


@auth_bp.route('/logout', methods=['GET', 'POST'])
def logout():
    session_id = session.get('session_id')
    if session_id:
        try:
            from data.profiles import UserSession
            UserSession.log_logout(session_id)
        except Exception as e:
            logging.warning("Failed to log session logout (error_type=%s)", type(e).__name__)
    session.clear()
    response = make_response(render_template('logout_clear.html'))
    response.set_cookie(current_app.config.get('SESSION_COOKIE_NAME', 'session'), '', expires=0, path='/')
    return response
