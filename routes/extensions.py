"""Sales, activation, license API, and distribution routes for the LNT extension."""

import io
import os
import zipfile

from flask import Blueprint, current_app, jsonify, render_template, request, send_file, session

from methods.extension_licenses import (
    LicenseStoreUnavailable,
    EXTENSION_PLANS,
    get_active_entitlement,
    get_extension_config,
    has_active_lifetime,
    reset_extension_device,
    validate_extension_license,
)
from routes.auth import admin_required, auth_required
from routes.seo import sitemap_page
from methods.supabase_helper import init_supabase_admin

extensions_bp = Blueprint('extensions', __name__)


def _session_user_id():
    user = session.get('user') or {}
    return str(user.get('uid') or user.get('id') or '').strip()


def _request_identity():
    data = request.get_json(silent=True) or {}
    user_id = _session_user_id()
    requested_user_id = str(data.get('userId') or '').strip()
    device_id = str(data.get('deviceId') or '').strip()
    if not requested_user_id or requested_user_id != user_id:
        return None, None, (jsonify({'success': False, 'error': 'Authenticated user mismatch'}), 403)
    if not device_id or len(device_id) > 128:
        return None, None, (jsonify({'success': False, 'error': 'A valid deviceId is required'}), 400)
    return user_id, device_id, None


@extensions_bp.route('/lnt-automation')
@sitemap_page()
def lnt_automation_landing():
    user_id = _session_user_id()
    lifetime_active = False
    entitlement = None
    if user_id:
        try:
            entitlement = get_active_entitlement(user_id)
            lifetime_active = has_active_lifetime(user_id)
        except LicenseStoreUnavailable:
            current_app.logger.exception('Extension license store unavailable on landing page')
    return render_template(
        'lnt_automation_landing.html',
        logged_in=bool(user_id),
        lifetime_active=lifetime_active,
        has_license=bool(entitlement),
        license_plan=entitlement.get('plan') if entitlement else None,
        plans=EXTENSION_PLANS,
    )


@extensions_bp.route('/extension/activate')
def extension_activation_page():
    return render_template(
        'extension_activate.html',
        user_id=_session_user_id(),
    )


@extensions_bp.route('/api/validate-license', methods=['POST'])
@auth_required
def validate_license_api():
    user_id, device_id, error_response = _request_identity()
    if error_response:
        return error_response
    try:
        valid, status, entitlement = validate_extension_license(user_id, device_id, bind_device=True)
    except LicenseStoreUnavailable:
        current_app.logger.exception('Extension license store unavailable')
        return jsonify({'success': False, 'error': 'License service temporarily unavailable'}), 503

    response = jsonify({
        'success': True,
        'valid': valid,
        'status': status,
        'plan': entitlement.get('plan') if entitlement else None,
        'expiresAt': entitlement.get('expires_at') if entitlement else None,
    })
    response.headers['Cache-Control'] = 'no-store'
    return response, 200


@extensions_bp.route('/api/license-config', methods=['POST'])
@auth_required
def license_config_api():
    user_id, device_id, error_response = _request_identity()
    if error_response:
        return error_response
    try:
        valid, status, entitlement = validate_extension_license(user_id, device_id, bind_device=False)
    except LicenseStoreUnavailable:
        current_app.logger.exception('Extension license store unavailable')
        return jsonify({'success': False, 'error': 'License service temporarily unavailable'}), 503
    if not valid:
        return jsonify({'success': False, 'valid': False, 'status': status}), 403
    response = jsonify({
        'success': True,
        'valid': True,
        'status': status,
        'plan': entitlement.get('plan'),
        'expiresAt': entitlement.get('expires_at'),
        'config': get_extension_config(),
    })
    response.headers['Cache-Control'] = 'no-store'
    return response, 200


@extensions_bp.route('/extension/download')
@auth_required
def download_extension():
    user_id = _session_user_id()
    try:
        entitlement = get_active_entitlement(user_id)
    except LicenseStoreUnavailable:
        current_app.logger.exception('Extension license store unavailable during download')
        return jsonify({'success': False, 'error': 'License service temporarily unavailable'}), 503
    if not entitlement:
        return jsonify({'success': False, 'error': 'An active LNT Automation license is required'}), 403

    extension_dir = os.path.join(current_app.root_path, 'lnt automation')
    package_files = ('manifest.json', 'content.js', 'bg-main.js', 'background.js')
    archive = io.BytesIO()
    try:
        with zipfile.ZipFile(archive, 'w', compression=zipfile.ZIP_DEFLATED) as package:
            for name in package_files:
                package.write(os.path.join(extension_dir, name), arcname=name)
    except OSError:
        current_app.logger.exception('Could not package LNT extension')
        return jsonify({'success': False, 'error': 'Extension package is unavailable'}), 500
    archive.seek(0)
    response = send_file(
        archive,
        mimetype='application/zip',
        as_attachment=True,
        download_name='lnt-automation.zip',
    )
    response.headers['Cache-Control'] = 'private, no-store'
    return response


@extensions_bp.route('/admin/api/extensions/licenses/<license_id>/reset-device', methods=['POST'])
@admin_required
def reset_extension_device_api(license_id):
    client = init_supabase_admin()
    if not client:
        return jsonify({'success': False, 'error': 'License service temporarily unavailable'}), 503
    result = (
        client.table('extension_licenses')
        .select('user_id')
        .eq('id', license_id)
        .limit(1)
        .execute()
    )
    if not result.data:
        return jsonify({'success': False, 'error': 'License not found'}), 404
    user_id = str(result.data[0].get('user_id') or '')
    try:
        reset_count = reset_extension_device(user_id)
    except LicenseStoreUnavailable:
        current_app.logger.exception('Could not reset extension device binding')
        return jsonify({'success': False, 'error': 'License service temporarily unavailable'}), 503
    from routes.auth import log_admin_action
    log_admin_action(
        'extension_license_device_reset',
        target=license_id,
        details={'user_id': user_id, 'active_licenses_reset': reset_count},
    )
    return jsonify({'success': True, 'active_licenses_reset': reset_count}), 200
