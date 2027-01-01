"""
AbhiHub modular routes package.
"""
from .site import site_bp
from .auth import auth_bp
from .library import library_bp
from .app_pages import app_pages_bp
from .api import api_bp
from .admin import admin_bp
from .webhooks import webhooks_bp
from .seo import seo_bp
from .store_room import store_room_bp
from .payments import payments_bp
from .premium import premium_bp
from .ai import ai_bp
from .channels import channels_bp
from .observability import observability_bp
from .extensions import extensions_bp
from .followup import followup_bp
from .notifications_hub import notif_hub_bp

def register_blueprints(app):
    """Register all modular route blueprints."""
    app.register_blueprint(observability_bp)
    app.register_blueprint(seo_bp)
    app.register_blueprint(site_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(library_bp)
    app.register_blueprint(app_pages_bp)
    app.register_blueprint(api_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(webhooks_bp)
    app.register_blueprint(store_room_bp)
    app.register_blueprint(payments_bp)
    app.register_blueprint(premium_bp)
    app.register_blueprint(ai_bp)
    app.register_blueprint(channels_bp)
    app.register_blueprint(extensions_bp)
    app.register_blueprint(followup_bp)
    app.register_blueprint(notif_hub_bp)
    from tarika_api import tarika_bp
    app.register_blueprint(tarika_bp)
