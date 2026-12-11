import os
import json
import pytest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
DIST_DIR = ROOT_DIR / "dist" / "production-artifact"
MANIFEST_FILE = ROOT_DIR / "release" / "production-manifest.json"


def test_manifest_structure():
    assert MANIFEST_FILE.exists(), "release/production-manifest.json must exist"
    with open(MANIFEST_FILE, "r", encoding="utf-8") as f:
        data = json.load(f)
    assert "allowlist" in data
    assert "denylist" in data
    assert "required_environment_variables" in data
    assert "SECRET_KEY" in data["required_environment_variables"]
    assert "SUPABASE_URL" in data["required_environment_variables"]
    assert "SUPABASE_KEY" in data["required_environment_variables"]


def test_ad_frame_serves_only_configured_adsterra_slots(monkeypatch):
    monkeypatch.delenv("FEATURE_ADS", raising=False)
    from methods.ad_manager import is_ads_feature_enabled
    from app import app

    assert is_ads_feature_enabled() is True
    response = app.test_client().get("/ad-frame.html?slot=300x250")
    assert response.status_code == 200
    assert b"www.highperformanceformat.com" in response.data
    assert b"Explore free study resources" not in response.data
    assert b"araplhn.org" not in response.data


def test_boosted_waiting_ads_use_only_visible_banner_slots(monkeypatch):
    from types import SimpleNamespace
    import methods.ad_manager as ad_manager

    monkeypatch.setenv("FEATURE_ADS", "true")
    monkeypatch.setattr(ad_manager, "get_user_tier", lambda user: "free")
    monkeypatch.setattr(ad_manager, "get_ad_config", lambda: {"level": 3})
    monkeypatch.setattr(
        ad_manager,
        "get_redis_client",
        lambda: SimpleNamespace(get=lambda key: None),
    )

    decision = ad_manager.resolve_waiting_screen_ads(
        user={"uid": "free-user"},
        queue_status="waiting",
        viewport_width=360,
        eta_s=30,
    )

    assert decision is not None
    assert decision["slots"] == ["300x250", "320x50", "320x50"]
    assert "native" not in decision["slots"]


def test_global_ad_uses_sandboxed_responsive_banner_after_navigation():
    template = (ROOT_DIR / "templates" / "ads" / "third_party.html").read_text(encoding="utf-8")
    structure = (ROOT_DIR / "templates" / "p_struct.html").read_text(encoding="utf-8")

    assert "bauval.org/21/" not in template
    assert "data-responsive-ad-slot" in template
    assert "iframe.setAttribute('sandbox'" in template
    assert structure.index("</header>") < structure.index("{% include 'ads/third_party.html' %}")


def test_mobile_ad_bar_uses_sandboxed_adsterra_banner_without_partner_fallback():
    mobile_ad = (ROOT_DIR / "templates" / "ads" / "mobile_bottom_nav_ad.html").read_text(encoding="utf-8")
    seo_head = (ROOT_DIR / "templates" / "includes" / "seo_head.html").read_text(encoding="utf-8")

    assert "/ad-frame.html?slot=320x50" in mobile_ad
    assert 'sandbox="allow-scripts allow-popups allow-popups-to-escape-sandbox"' in mobile_ad
    assert "araplhn.org" not in mobile_ad
    assert "pagead2.googlesyndication.com" not in seo_head


def test_account_drawer_metrics_link_to_their_destination_pages():
    template = (ROOT_DIR / "templates" / "p_struct.html").read_text(encoding="utf-8")

    assert 'href="{{ url_for(\'app_pages.settings\') }}#section-study-credits"' in template
    assert 'href="/wallet"' in template
    assert 'href="/creator/hub#overview"' in template
    assert 'href="/earnings"' in template


def test_study_credits_page_has_premium_checkout_and_collapsible_history():
    template = (ROOT_DIR / "templates" / "settings" / "_study_credits.html").read_text(encoding="utf-8")
    purchase_script = (ROOT_DIR / "static" / "js" / "premium_purchase.js").read_text(encoding="utf-8")

    assert 'id="premiumAccessCard"' in template
    assert 'id="premiumPlanList"' in template
    assert 'id="creditHistoryDetails"' in template
    assert "Academic Reputation &amp; Impact" not in template
    assert "/api/payments/plans" in purchase_script
    assert "/api/payment/razorpay/initiate" in purchase_script
    assert "/api/payment/razorpay/verify" in purchase_script


def test_settings_renders_active_premium_status(monkeypatch):
    from datetime import datetime, timedelta, timezone
    import app
    import routes.app_pages as app_pages
    import methods.gamification_service as gamification_service

    expiry = (datetime.now(timezone.utc) + timedelta(days=7)).isoformat()
    monkeypatch.setattr(app_pages, "get_student_profile", lambda _user_id: {
        "success": True,
        "data": {"subscription_tier": "premium", "subscription_expires_at": expiry}
    })
    monkeypatch.setattr(app_pages, "get_all_colleges", lambda: {"success": True, "data": []})
    monkeypatch.setattr(app_pages, "get_all_branches", lambda: {"success": True, "data": []})
    monkeypatch.setattr(gamification_service, "get_all_badges_with_user_status", lambda *_args, **_kwargs: [])
    monkeypatch.setattr(app, "_get_quota", lambda: {"credits": 7})

    client = app.app.test_client()
    with client.session_transaction() as session:
        session["user"] = {"uid": "premium-settings-test", "name": "Test Student"}

    response = client.get("/settings")

    assert response.status_code == 200
    assert b'data-premium-active="true"' in response.data
    assert b"Premium is active" in response.data


def test_build_and_inspect_artifact():
    # Run the packager
    import importlib.util
    builder_path = ROOT_DIR / "release" / "build-production-artifact.py"
    spec = importlib.util.spec_from_file_location("packager", builder_path)
    packager = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(packager)

    file_count, total_bytes = packager.build_artifact()
    assert file_count > 0
    assert total_bytes > 0

    # Ensure critical runtime files exist in packaged output
    assert (DIST_DIR / "app.py").exists()
    assert (DIST_DIR / "gunicorn.conf.py").exists()
    assert (DIST_DIR / "Procfile").exists()
    assert (DIST_DIR / "requirements.txt").exists()
    assert (DIST_DIR / "static" / "sw.js").exists()
    assert (DIST_DIR / "static" / "manifest.json").exists()
    assert (DIST_DIR / "static" / "js" / "premium_purchase.js").exists()
    assert (DIST_DIR / "templates" / "offline.html").exists()

    # Ensure forbidden files DO NOT exist
    assert not (DIST_DIR / ".env").exists()
    assert not (DIST_DIR / ".git").exists()
    assert not (DIST_DIR / "tests").exists()
    assert not (DIST_DIR / "docs").exists()
    assert not (DIST_DIR / "conductor").exists()
    assert not (DIST_DIR / "README.md").exists()
    assert not (DIST_DIR / "bot.py").exists()
    assert not (DIST_DIR / "setup.py").exists()
