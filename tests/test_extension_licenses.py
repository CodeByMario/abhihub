import io
import json
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from methods.extension_licenses import EXTENSION_CONFIG, EXTENSION_PLANS, _add_calendar_months, validate_extension_license


USER_ID = "e38b0a96-6b5c-4c8f-a821-a4157d690b77"


def test_extension_plan_prices_are_server_owned():
    assert EXTENSION_PLANS["lnt_6mo"]["amount_inr"] == 499
    assert EXTENSION_PLANS["lnt_1yr"]["amount_inr"] == 999
    assert EXTENSION_PLANS["lnt_lifetime"]["amount_inr"] == 2000


def test_extension_manifest_declares_firefox_submission_requirements():
    manifest_path = Path(__file__).parents[1] / "lnt automation" / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    gecko = manifest["browser_specific_settings"]["gecko"]

    assert gecko["id"] == "lnt-automation@abhihub.edu.eu.org"
    assert gecko["strict_min_version"] == "140.0"
    assert set(gecko["data_collection_permissions"]["required"]) == {
        "authenticationInfo",
        "personallyIdentifyingInfo",
    }
    assert manifest["background"]["scripts"] == ["background.js"]
    assert manifest["background"]["service_worker"] == "background.js"
    assert manifest["minimum_chrome_version"] == "121"


def test_calendar_month_addition_clamps_end_of_month():
    start = datetime(2026, 8, 31, 12, 0, tzinfo=timezone.utc)
    assert _add_calendar_months(start, 6) == datetime(2027, 2, 28, 12, 0, tzinfo=timezone.utc)


def test_license_rejects_a_different_bound_device():
    row = {
        "id": "license-1",
        "plan": "6mo",
        "status": "active",
        "expires_at": (datetime.now(timezone.utc) + timedelta(days=30)).isoformat(),
        "device_id": "original-device",
    }
    with patch("methods.extension_licenses._rows_for_user", return_value=[row]):
        valid, status, entitlement = validate_extension_license(USER_ID, "other-device")
    assert (valid, status, entitlement) == (False, "device_mismatch", None)


def test_license_binds_device_on_first_validation():
    row = {
        "id": "license-1",
        "plan": "6mo",
        "status": "active",
        "expires_at": (datetime.now(timezone.utc) + timedelta(days=30)).isoformat(),
        "device_id": None,
    }

    class Query:
        def __init__(self):
            self.payload = None

        def select(self, *_args):
            return self

        def update(self, payload):
            self.payload = payload
            return self

        def eq(self, *_args):
            return self

        def is_(self, *_args):
            return self

        def order(self, *_args, **_kwargs):
            return self

        def execute(self):
            if self.payload:
                row.update(self.payload)
            return SimpleNamespace(data=[dict(row)])

    class Client:
        def table(self, _name):
            return Query()

    with patch("methods.extension_licenses._client", return_value=Client()):
        valid, status, entitlement = validate_extension_license(USER_ID, "new-device")

    assert valid is True
    assert status == "active"
    assert entitlement["device_id"] == "new-device"
    assert row["device_id"] == "new-device"


@pytest.mark.parametrize(
    ("row_status", "expires_at", "expected_status"),
    [
        ("revoked", None, "revoked"),
        ("active", (datetime.now(timezone.utc) - timedelta(days=1)).isoformat(), "expired"),
    ],
)
def test_inactive_license_statuses_are_rejected(row_status, expires_at, expected_status):
    row = {
        "id": "license-1",
        "plan": "6mo",
        "status": row_status,
        "expires_at": expires_at,
        "device_id": None,
    }
    with patch("methods.extension_licenses._rows_for_user", return_value=[row]):
        valid, status, entitlement = validate_extension_license(USER_ID, "device-1")
    assert valid is False
    assert status == expected_status
    assert entitlement is None


def test_extension_config_contains_only_json_settings():
    assert set(EXTENSION_CONFIG) == {"settings", "runtime", "policy"}
    assert all(not callable(value) for value in EXTENSION_CONFIG.values())


def test_license_endpoints_require_existing_auth_and_match_session_user():
    from app import app

    client = app.test_client()
    unauthenticated = client.post(
        "/api/validate-license",
        json={"userId": USER_ID, "deviceId": "device-1"},
    )
    assert unauthenticated.status_code == 401

    with client.session_transaction() as session:
        session["user"] = {"uid": USER_ID}

    mismatch = client.post(
        "/api/validate-license",
        json={"userId": "d6196c99-0fb1-422e-8f3a-6c8df845f278", "deviceId": "device-1"},
    )
    assert mismatch.status_code == 403


def test_license_config_is_not_returned_for_invalid_license():
    from app import app

    client = app.test_client()
    with client.session_transaction() as session:
        session["user"] = {"uid": USER_ID}

    with patch("routes.extensions.validate_extension_license", return_value=(False, "revoked", None)):
        response = client.post(
            "/api/license-config",
            json={"userId": USER_ID, "deviceId": "device-1"},
        )
    assert response.status_code == 403
    assert "config" not in response.get_json()


def test_extension_landing_page_shows_checkout_plans_and_existing_ad_slot():
    from app import app

    response = app.test_client().get("/lnt-automation")
    assert response.status_code == 200
    assert b"How it helps" in response.data
    assert b"How to use it" in response.data
    assert b"Install in Chrome or Chromium" in response.data
    assert b"Developer mode" in response.data
    assert b"Load unpacked" in response.data
    assert b"Auto play" in response.data
    assert b"499" in response.data
    assert b"999" in response.data
    assert b"2,000" in response.data
    assert b"/ad-frame.html?slot=320x50" in response.data


def test_extension_download_requires_an_active_license():
    from app import app

    client = app.test_client()
    with client.session_transaction() as session:
        session["user"] = {"uid": USER_ID}

    with patch("routes.extensions.get_active_entitlement", return_value=None):
        response = client.get("/extension/download")
    assert response.status_code == 403


def test_licensed_extension_download_contains_only_distribution_files():
    from app import app

    client = app.test_client()
    with client.session_transaction() as session:
        session["user"] = {"uid": USER_ID}

    with patch("routes.extensions.get_active_entitlement", return_value={"plan": "6mo"}):
        response = client.get("/extension/download")

    assert response.status_code == 200
    with zipfile.ZipFile(io.BytesIO(response.data)) as archive:
        assert set(archive.namelist()) == {
            "manifest.json",
            "content.js",
            "bg-main.js",
            "background.js",
        }


@pytest.mark.parametrize(
    ("plan_id", "expected_amount"),
    [("lnt_6mo", 499), ("lnt_1yr", 999), ("lnt_lifetime", 2000)],
)
def test_extension_order_uses_server_price(plan_id, expected_amount):
    from app import app

    client = app.test_client()
    with client.session_transaction() as session:
        session["user"] = {"uid": USER_ID, "email": "student@example.com"}

    with patch("methods.payment_plans.is_payments_feature_enabled", return_value=True), \
         patch("methods.extension_licenses.has_active_lifetime", return_value=False), \
         patch("methods.razorpay_service.create_order", return_value={
             "id": "order-extension",
             "amount": expected_amount * 100,
             "currency": "INR",
         }) as create_order, \
         patch("data.transactions.save_transaction_record"), \
         patch("routes.payments.init_supabase", return_value=None):
        response = client.post(
            "/api/payment/initiate",
            json={"extension_plan": plan_id, "amount": 1},
        )

    assert response.status_code == 200
    assert response.get_json()["amount"] == expected_amount * 100
    assert create_order.call_args.kwargs["amount_inr"] == expected_amount


def test_verified_extension_payment_creates_license_with_stored_plan_and_amount():
    from app import app

    client = app.test_client()
    with client.session_transaction() as session:
        session["user"] = {"uid": USER_ID, "email": "student@example.com"}

    record = {
        "user_id": USER_ID,
        "amount": 499,
        "admin_notes": "extension_plan=lnt_6mo",
    }
    with patch("data.transactions.get_transaction_record", return_value=record), \
         patch("data.transactions.is_order_completed", return_value=False), \
         patch("methods.razorpay_service.verify_payment_signature", return_value=True), \
         patch("routes.webhooks.fulfill_order_transaction"), \
         patch("methods.extension_licenses.create_extension_license") as create_license, \
         patch("routes.payments.init_supabase", return_value=None):
        response = client.post(
            "/api/payment/verify",
            json={
                "razorpay_order_id": "order-extension",
                "razorpay_payment_id": "pay-extension",
                "razorpay_signature": "verified-signature",
            },
        )

    assert response.status_code == 200
    create_license.assert_called_once_with("pay-extension", USER_ID, "lnt_6mo", 499.0)


def test_payment_verification_rejects_unknown_or_foreign_orders():
    from app import app

    client = app.test_client()
    with client.session_transaction() as session:
        session["user"] = {"uid": USER_ID}

    with patch("data.transactions.get_transaction_record", return_value={}):
        unknown = client.post(
            "/api/payment/verify",
            json={
                "razorpay_order_id": "missing-order",
                "razorpay_payment_id": "pay-unknown",
                "razorpay_signature": "valid",
            },
        )
    assert unknown.status_code == 404

    with patch("data.transactions.get_transaction_record", return_value={"user_id": "another-user"}), \
         patch("methods.razorpay_service.verify_payment_signature") as verify_signature:
        foreign = client.post(
            "/api/payment/verify",
            json={
                "razorpay_order_id": "order-foreign",
                "razorpay_payment_id": "pay-foreign",
                "razorpay_signature": "valid",
            },
        )
    assert foreign.status_code == 403
    verify_signature.assert_not_called()


def test_razorpay_checkout_is_enabled_by_default_and_can_be_disabled(monkeypatch):
    from methods.payment_plans import is_payments_feature_enabled

    monkeypatch.delenv("FEATURE_PAYMENTS", raising=False)
    assert is_payments_feature_enabled() is True

    monkeypatch.setenv("FEATURE_PAYMENTS", "false")
    assert is_payments_feature_enabled() is False


def test_razorpay_order_reports_missing_oci_credentials():
    from app import app

    client = app.test_client()
    with client.session_transaction() as session:
        session["user"] = {"uid": USER_ID}

    with patch("methods.payment_plans.is_payments_feature_enabled", return_value=True), \
         patch(
             "methods.razorpay_service.create_order",
             side_effect=ValueError("Razorpay API credentials not configured"),
         ), \
         patch("routes.payments.init_supabase", return_value=None):
        response = client.post(
            "/api/payment/initiate",
            json={"amount": 49, "purpose": "Payment"},
        )

    assert response.status_code == 503
    assert "Configure its API credentials in Oracle Cloud" in response.get_json()["error"]


def test_captured_extension_webhook_creates_license_without_premium_upgrade():
    from app import app

    payload = {
        "event": "payment.captured",
        "payload": {
            "payment": {
                "entity": {
                    "id": "pay-extension-webhook",
                    "order_id": "order-extension-webhook",
                    "amount": 99900,
                    "notes": {
                        "extension_plan": "lnt_1yr",
                        "user_id": USER_ID,
                    },
                }
            }
        },
    }
    with patch("methods.payment_plans.verify_razorpay_signature", return_value=True), \
         patch("data.transactions.get_transaction_record", return_value={}), \
         patch("routes.webhooks.fulfill_order_transaction"), \
         patch("methods.extension_licenses.create_extension_license") as create_license, \
         patch("methods.payment_plans.fulfill_premium_subscription") as premium:
        response = app.test_client().post(
            "/api/webhooks/razorpay",
            json=payload,
            headers={"X-Razorpay-Signature": "valid"},
        )

    assert response.status_code == 200
    create_license.assert_called_once_with("pay-extension-webhook", USER_ID, "lnt_1yr", 999.0)
    premium.assert_not_called()
