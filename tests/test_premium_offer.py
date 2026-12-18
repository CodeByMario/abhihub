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


def test_claim_offer_grants_six_days_once_per_user(monkeypatch):
    class FakeTable:
        def __init__(self, client, name):
            self.client = client
            self.name = name
            self.op = None
            self.payload = None

        def select(self, *_args, **_kwargs):
            self.op = "select"
            return self

        def insert(self, payload):
            self.op = "insert"
            self.payload = payload
            self.client.inserts.append((self.name, payload))
            return self

        def update(self, payload):
            self.op = "update"
            self.payload = payload
            self.client.updates.append((self.name, payload))
            return self

        def eq(self, *_args, **_kwargs):
            return self

        def limit(self, *_args, **_kwargs):
            return self

        def rpc(self, name, params):
            return self

        def execute(self):
            if self.name == "premium_offer_campaigns":
                return SimpleNamespace(data=[{
                    "id": premium_offer_service.CAMPAIGN_ID,
                    "is_active": True,
                    "starts_at": "2026-12-11T00:00:00+00:00",
                    "ends_at": None,
                    "max_claims": 20,
                }])
            if self.name == "profiles" and self.op == "select":
                return SimpleNamespace(data=[{
                    "id": "student-123",
                    "subscription_tier": "free",
                    "subscription_expires_at": None,
                    "created_at": "2026-12-01T00:00:00+00:00",
                }])
            if self.name == "premium_offer_claims" and self.op == "select":
                if self.client.claim_count_mode:
                    return SimpleNamespace(data=[], count=self.client.claim_count)
                return SimpleNamespace(data=self.client.existing_claims)
            return SimpleNamespace(data=[{"id": "ok"}])

    class FakeClient:
        def __init__(self, existing_claims=None, qualified_referrals=1, claim_count=1):
            self.existing_claims = existing_claims or []
            self.qualified_referrals = qualified_referrals
            self.claim_count = claim_count
            self.claim_count_mode = False
            self.inserts = []
            self.updates = []

        def table(self, name):
            return FakeTable(self, name)

        def rpc(self, _name, _params):
            return SimpleNamespace(
                execute=lambda: SimpleNamespace(data=[{
                    "qualified_referrals": self.qualified_referrals,
                    "total_referrals": self.qualified_referrals,
                }])
            )

    monkeypatch.setattr(
        premium_offer_service,
        "get_claim_count",
        lambda db=None: db.claim_count if db else 1,
    )

    no_ref_client = FakeClient(qualified_referrals=0)
    assert premium_offer_service.claim_offer("student-123", client=no_ref_client) == {
        "status": "referrals_required",
        "premium_expires_at": None,
    }

    client = FakeClient(qualified_referrals=1)
    invalidated = []
    monkeypatch.setattr(
        "methods.redis_client.cache_delete",
        lambda key: invalidated.append(key) or True,
    )
    result = premium_offer_service.claim_offer("student-123", client=client)

    assert result["status"] == "success"
    expires_at = datetime.fromisoformat(result["premium_expires_at"])
    delta = expires_at - datetime.now(timezone.utc)
    assert 5 <= delta.days <= 6
    assert len(client.inserts) == 1
    assert client.inserts[0][0] == "premium_offer_claims"
    assert client.updates[0][1]["subscription_tier"] == "premium"
    assert invalidated == ["user:profile:student-123", "user:student-123"]

    repeat_client = FakeClient(existing_claims=[{"id": "claim-1"}])
    repeat = premium_offer_service.claim_offer("student-123", client=repeat_client)
    assert repeat == {"status": "already_claimed", "premium_expires_at": None}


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


def test_public_offer_route_renders_sign_in_cta_and_six_month_sold_out(monkeypatch):
    from app import app

    offer = {
        "id": premium_offer_service.CAMPAIGN_ID,
        "slug": "free-six-month-premium",
        "title": "6 days of Premium, free",
        "description": "A student appreciation offer.",
        "is_active": True,
        "starts_at": "2026-12-11T00:00:00+00:00",
        "ends_at": None,
        "max_claims": 20,
    }
    monkeypatch.setattr(premium_offer_service, "get_offer", lambda **_kwargs: offer)
    monkeypatch.setattr(premium_offer_service, "get_claim_count", lambda: 1)

    response = app.test_client().get("/premium-offer")

    assert response.status_code == 200
    assert b"Sign in to claim" in response.data
    assert b"6 days of Premium" in response.data
    assert b"Full (20/20 claimed" in response.data
    assert b"19 of 20 left" in response.data


@pytest.mark.parametrize(
    ("qualified_referrals", "already_claimed", "claim_enabled"),
    [(0, False, False), (1, False, True), (1, True, False)],
)
def test_public_offer_allows_once_per_user_six_day_claim(
    monkeypatch, qualified_referrals, already_claimed, claim_enabled
):
    from app import app

    offer = {
        "id": premium_offer_service.CAMPAIGN_ID,
        "slug": "free-six-month-premium",
        "title": "6 days of Premium, free",
        "description": "A student appreciation offer.",
        "is_active": True,
        "starts_at": "2026-12-11T00:00:00+00:00",
        "ends_at": None,
        "max_claims": 20,
    }
    user_id = "00000000-0000-4000-8000-000000000123"
    monkeypatch.setattr(premium_offer_service, "get_offer", lambda **_kwargs: offer)
    monkeypatch.setattr(premium_offer_service, "get_claim_count", lambda: 1)
    monkeypatch.setattr(
        premium_offer_service,
        "get_referral_progress",
        lambda _uid: {
            "qualified_referrals": qualified_referrals,
            "total_referrals": qualified_referrals,
        },
    )
    monkeypatch.setattr(
        premium_offer_service,
        "get_user_claim",
        lambda _uid: {"id": "c1"} if already_claimed else None,
    )

    client = app.test_client()
    with client.session_transaction() as session:
        session["user"] = {"uid": user_id, "email": "student@example.test"}

    response = client.get("/premium-offer")

    assert response.status_code == 200
    assert (
        b'type="submit" class="po-claim-btn is-active">Claim 6 days of Premium</button>'
        in response.data
    ) is claim_enabled
    if already_claimed:
        assert b"Premium activated" in response.data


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
