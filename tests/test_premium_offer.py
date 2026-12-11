from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from services import premium_offer_service


def test_referral_attribution_and_reward_use_server_rpcs(monkeypatch):
    from methods import supabase_helper

    class FakeClient:
        def __init__(self):
            self.calls = []

        def rpc(self, name, params):
            self.calls.append((name, params))
            self.current_name = name
            return self

        def execute(self):
            status = "attributed" if self.current_name == "register_referral_attribution" else "awarded"
            return SimpleNamespace(data=[{
                "result_status": status,
                "referrer_id": "referrer-123",
            }])

    client = FakeClient()
    monkeypatch.setattr(supabase_helper, "init_supabase_admin", lambda: client)

    result = supabase_helper.register_referral("invitee-123", "code-123")

    assert result == {
        "success": True,
        "referrer_id": "referrer-123",
        "credit_inviter": 5,
        "credit_invitee": 5,
        "reward_status": "awarded",
    }
    assert client.calls == [
        (
            "register_referral_attribution",
            {"p_new_user_id": "invitee-123", "p_referrer_code": "CODE-123"},
        ),
        ("award_qualified_referral_reward", {"p_invitee_id": "invitee-123"}),
    ]


def test_offer_form_uses_ist_and_keeps_entitlement_terms_fixed():
    payload = premium_offer_service.validate_offer_form({
        "slug": "winter-premium",
        "title": "Six months, on us",
        "description": "A limited student offer.",
        "starts_at": "2026-12-11T12:00",
        "ends_at": "",
        "is_active": "on",
    })

    assert payload == {
        "slug": "winter-premium",
        "title": "Six months, on us",
        "description": "A limited student offer.",
        "is_active": True,
        "starts_at": "2026-12-11T06:30:00+00:00",
        "ends_at": None,
    }
    assert "duration_months" not in payload
    assert "eligibility_created_before" not in payload


def test_offer_form_rejects_bad_slug_and_end_before_start():
    data = {
        "slug": "../claim",
        "title": "Offer",
        "description": "Details",
        "starts_at": "2026-12-11T12:00",
        "ends_at": "2026-12-10T12:00",
    }
    with pytest.raises(ValueError, match="URL slug"):
        premium_offer_service.validate_offer_form(data)

    data["slug"] = "student-offer"
    with pytest.raises(ValueError, match="end date"):
        premium_offer_service.validate_offer_form(data)


def test_offer_availability_respects_active_flag_and_schedule():
    offer = {
        "is_active": True,
        "starts_at": "2026-12-11T00:00:00+00:00",
        "ends_at": "2026-12-12T00:00:00+00:00",
    }

    assert premium_offer_service.offer_is_available(
        offer, datetime(2026, 12, 11, 12, tzinfo=timezone.utc)
    )
    assert not premium_offer_service.offer_is_available(
        offer, datetime(2026, 12, 12, 1, tzinfo=timezone.utc)
    )
    assert not premium_offer_service.offer_is_available(
        {**offer, "is_active": False},
        datetime(2026, 12, 11, 12, tzinfo=timezone.utc),
    )


def test_claim_offer_uses_server_side_atomic_rpc(monkeypatch):
    class FakeClient:
        def __init__(self):
            self.call = None

        def rpc(self, name, params):
            self.call = (name, params)
            return self

        def execute(self):
            return SimpleNamespace(data=[{
                "result_status": "success",
                "premium_expires_at": "2027-06-11T12:00:00+00:00",
            }])

    client = FakeClient()
    invalidated = []
    monkeypatch.setattr(
        "methods.redis_client.cache_delete",
        lambda key: invalidated.append(key) or True,
    )
    result = premium_offer_service.claim_offer("student-123", client=client)

    assert client.call == (
        "claim_six_month_premium_offer",
        {"p_user_id": "student-123"},
    )
    assert result == {
        "status": "success",
        "premium_expires_at": "2027-06-11T12:00:00+00:00",
    }
    assert invalidated == ["user:profile:student-123", "user:student-123"]


def test_referral_progress_uses_server_qualified_count_rpc():
    class FakeClient:
        def __init__(self):
            self.call = None

        def rpc(self, name, params):
            self.call = (name, params)
            return self

        def execute(self):
            return SimpleNamespace(data=[{
                "qualified_referrals": 1,
                "total_referrals": 3,
            }])

    client = FakeClient()

    assert premium_offer_service.get_referral_progress(
        "student-123", client=client
    ) == {"qualified_referrals": 1, "total_referrals": 3}
    assert client.call == (
        "get_six_month_premium_offer_referral_progress",
        {"p_user_id": "student-123"},
    )


def test_public_offer_route_renders_sign_in_cta_for_visitor(monkeypatch):
    from app import app

    offer = {
        "id": premium_offer_service.CAMPAIGN_ID,
        "slug": "free-six-month-premium",
        "title": "Six months of Premium, on us",
        "description": "A student appreciation offer.",
        "is_active": True,
        "starts_at": "2026-12-11T00:00:00+00:00",
        "ends_at": None,
        "max_claims": 20,
    }
    monkeypatch.setattr(premium_offer_service, "get_offer", lambda **_kwargs: offer)
    monkeypatch.setattr(premium_offer_service, "get_claim_count", lambda: 3)

    response = app.test_client().get("/premium-offer")

    assert response.status_code == 200
    assert b"Sign in to claim" in response.data
    assert b"December 12, 2026 (IST)" in response.data
    assert b"17 of 20 left" in response.data
    assert b"static/images/logo.png" in response.data


@pytest.mark.parametrize(
    ("qualified_referrals", "claim_enabled"),
    [(0, False), (1, False), (2, True)],
)
def test_public_offer_requires_two_qualified_referrals(
    monkeypatch, qualified_referrals, claim_enabled
):
    from app import app

    offer = {
        "id": premium_offer_service.CAMPAIGN_ID,
        "slug": "free-six-month-premium",
        "title": "Six months of Premium, on us",
        "description": "A student appreciation offer.",
        "is_active": True,
        "starts_at": "2026-12-11T00:00:00+00:00",
        "ends_at": None,
        "max_claims": 20,
    }
    user_id = "00000000-0000-4000-8000-000000000123"
    monkeypatch.setattr(premium_offer_service, "get_offer", lambda **_kwargs: offer)
    monkeypatch.setattr(premium_offer_service, "get_user_claim", lambda _uid: None)
    monkeypatch.setattr(premium_offer_service, "get_claim_count", lambda: 3)
    monkeypatch.setattr(
        premium_offer_service,
        "get_referral_progress",
        lambda _uid: {
            "qualified_referrals": qualified_referrals,
            "total_referrals": qualified_referrals,
        },
    )

    client = app.test_client()
    with client.session_transaction() as session:
        session["user"] = {"uid": user_id, "email": "student@example.test"}

    response = client.get("/premium-offer")

    assert response.status_code == 200
    assert (b"Claim my 6 months of Premium" in response.data) is claim_enabled
    if not claim_enabled:
        assert b"qualified friend" in response.data


def test_public_offer_route_closes_claim_button_when_all_twenty_are_claimed(monkeypatch):
    from app import app

    offer = {
        "id": premium_offer_service.CAMPAIGN_ID,
        "slug": "free-six-month-premium",
        "title": "Six months of Premium, on us",
        "description": "A student appreciation offer.",
        "is_active": True,
        "starts_at": "2026-12-11T00:00:00+00:00",
        "ends_at": None,
        "max_claims": 20,
    }
    monkeypatch.setattr(premium_offer_service, "get_offer", lambda **_kwargs: offer)
    monkeypatch.setattr(premium_offer_service, "get_claim_count", lambda: 20)

    response = app.test_client().get("/premium-offer")

    assert response.status_code == 200
    assert b"All 20 passes have been claimed" in response.data
    assert b"0 of 20 left" in response.data
    assert b"Sign in to claim" not in response.data


def test_claim_route_requires_login(monkeypatch):
    from app import app

    monkeypatch.setitem(app.config, "WTF_CSRF_ENABLED", False)
    response = app.test_client().post("/premium-offer/claim")

    assert response.status_code == 302
    assert "/login?next=" in response.headers["Location"]


def test_claim_route_uses_authenticated_account(monkeypatch):
    from app import app

    user_id = "00000000-0000-4000-8000-000000000123"
    claimed_user_ids = []
    monkeypatch.setitem(app.config, "WTF_CSRF_ENABLED", False)
    monkeypatch.setattr(
        premium_offer_service,
        "claim_offer",
        lambda uid: claimed_user_ids.append(uid)
        or {"status": "success", "premium_expires_at": None},
    )
    client = app.test_client()
    with client.session_transaction() as session:
        session["user"] = {"uid": user_id, "email": "student@example.test"}

    response = client.post("/premium-offer/claim")

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/premium-offer?outcome=success")
    assert claimed_user_ids == [user_id]


def test_admin_offer_page_explains_missing_database_migration(monkeypatch):
    from app import app

    def missing_campaign_table():
        raise RuntimeError(
            "PGRST205: Could not find premium_offer_campaigns in schema cache"
        )

    monkeypatch.setattr(premium_offer_service, "get_offer", missing_campaign_table)
    client = app.test_client()
    with client.session_transaction() as session:
        session["user"] = {
            "uid": "00000000-0000-4000-8000-000000000123",
            "email": "admin@example.test",
            "role": "admin",
        }

    response = client.get("/admin/premium-offer")

    assert response.status_code == 503
    assert b"Database setup needed" in response.data
    assert b"048_six_month_premium_offer.sql" in response.data
