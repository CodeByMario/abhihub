"""Optional second lock on the admin panel: set ADMIN_ALLOWED_IPS to turn it on.

Example: ADMIN_ALLOWED_IPS=203.0.113.7,10.0.0.0/8  (empty means off)
"""
import ipaddress
import logging
import os

from flask import abort, request

ADMIN_PREFIXES = ('/admin', '/api/admin')


def install_admin_gate(app):
    @app.before_request
    def _admin_gate():
        allowed = [x.strip() for x in os.getenv('ADMIN_ALLOWED_IPS', '').split(',') if x.strip()]
        if not allowed or not request.path.startswith(ADMIN_PREFIXES):
            return None
        try:
            address = ipaddress.ip_address(request.remote_addr or '')
            if any(address in ipaddress.ip_network(net, strict=False) for net in allowed):
                return None
        except ValueError:
            logging.warning('[admin-gate] bad address or ADMIN_ALLOWED_IPS entry')
        logging.warning('[admin-gate] blocked %s on %s', request.remote_addr, request.path)
        abort(404)
