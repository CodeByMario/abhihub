"""Offline support for AbhiHub.

Usage in app.py:
    from offline_support import register_offline
    register_offline(app)
"""
import hashlib
import os
import re

from flask import Blueprint, make_response, render_template, request

bp = Blueprint("offline", __name__)

# App shell cached at install.
PRECACHE = [
    "/offline",
    "/static/css/pipeline/bundle.min.css",
    "/static/css/tokens.css",
    "/static/css/apple-ds.css",
    "/static/js/breakpoints.js",
    "/static/images/logo.png",
]

# HTML that must never be stored on the device (money, auth, admin).
PRIVATE = re.compile(r"^/(wallet|passbook|premium|premium-offer|payment|admin|login|logout|signup|forgot-password|reset-password|delete-account)")

_version = None


def _build_version(app):
    """Changes whenever a precached static file changes, so the SW updates itself."""
    global _version
    if _version:
        return _version
    h = hashlib.sha1(app.config.get("APP_VERSION", "2.0.19").encode())
    for url in PRECACHE:
        if url.startswith("/static/"):
            path = os.path.join(app.static_folder, url[len("/static/"):])
            if os.path.exists(path):
                h.update(str(os.path.getmtime(path)).encode())
    _version = h.hexdigest()[:10]
    return _version


@bp.get("/sw.js")
def service_worker():
    from flask import current_app
    resp = make_response(render_template("sw.js", version=_build_version(current_app), precache=PRECACHE))
    resp.headers["Content-Type"] = "application/javascript; charset=utf-8"
    resp.headers["Service-Worker-Allowed"] = "/"
    resp.headers["Cache-Control"] = "no-cache"
    return resp


@bp.get("/offline")
def offline_page():
    return render_template("offline.html")


def _headers(resp):
    path = request.path
    if path.startswith("/static/"):
        if request.args.get("v"):
            resp.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return resp
    if resp.mimetype == "text/html":
        resp.headers["X-Offline"] = "never" if PRIVATE.match(path) else "user"
        resp.headers.setdefault("Cache-Control", "private, no-cache")
    return resp


def register_offline(app):
    app.register_blueprint(bp)
    app.after_request(_headers)
    app.jinja_env.globals["asset_v"] = _build_version(app)
