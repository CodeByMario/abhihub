-- One-time six-month Premium offer, managed from the admin panel.

CREATE TABLE IF NOT EXISTS abhihub.premium_offer_campaigns (
    id text PRIMARY KEY CHECK (id = 'free-six-month-premium'),
    slug text NOT NULL UNIQUE
        CHECK (slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'),
    title text NOT NULL,
    description text NOT NULL,
    is_active boolean NOT NULL DEFAULT true,
    starts_at timestamptz NOT NULL DEFAULT now(),
    ends_at timestamptz,
    eligibility_created_before timestamptz NOT NULL
        DEFAULT '2026-12-13 00:00:00+05:30',
    duration_months smallint NOT NULL DEFAULT 6 CHECK (duration_months = 6),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    updated_by uuid REFERENCES abhihub.profiles(id) ON DELETE SET NULL,
    CHECK (ends_at IS NULL OR ends_at > starts_at)
);

INSERT INTO abhihub.premium_offer_campaigns (
    id,
    slug,
    title,
    description,
    is_active,
    starts_at,
    eligibility_created_before,
    duration_months
)
VALUES (
    'free-six-month-premium',
    'free-six-month-premium',
    'Six months of Premium, on us',
    'Claim six months of uninterrupted AbhiHub Premium access. This one-time offer is for accounts created by December 12, 2026 (IST).',
    true,
    now(),
    '2026-12-13 00:00:00+05:30',
    6
)
ON CONFLICT (id) DO NOTHING;

CREATE TABLE IF NOT EXISTS abhihub.premium_offer_claims (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    campaign_id text NOT NULL
        REFERENCES abhihub.premium_offer_campaigns(id) ON DELETE CASCADE,
    user_id uuid NOT NULL REFERENCES abhihub.profiles(id) ON DELETE CASCADE,
    account_created_at timestamptz NOT NULL,
    claimed_at timestamptz NOT NULL DEFAULT now(),
    premium_expires_at timestamptz NOT NULL,
    CONSTRAINT premium_offer_claims_campaign_user_unique
        UNIQUE (campaign_id, user_id)
);

CREATE INDEX IF NOT EXISTS premium_offer_claims_claimed_at_idx
    ON abhihub.premium_offer_claims (campaign_id, claimed_at DESC);

ALTER TABLE abhihub.premium_offer_campaigns ENABLE ROW LEVEL SECURITY;
ALTER TABLE abhihub.premium_offer_claims ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS premium_offer_campaigns_service_role_all
    ON abhihub.premium_offer_campaigns;
CREATE POLICY premium_offer_campaigns_service_role_all
    ON abhihub.premium_offer_campaigns
    FOR ALL TO service_role
    USING (true)
    WITH CHECK (true);

DROP POLICY IF EXISTS premium_offer_claims_service_role_all
    ON abhihub.premium_offer_claims;
CREATE POLICY premium_offer_claims_service_role_all
    ON abhihub.premium_offer_claims
    FOR ALL TO service_role
    USING (true)
    WITH CHECK (true);

GRANT ALL ON TABLE abhihub.premium_offer_campaigns TO service_role;
GRANT ALL ON TABLE abhihub.premium_offer_claims TO service_role;
GRANT USAGE ON SCHEMA abhihub TO service_role;

-- The backend supplies the signed-in user ID; clients cannot call this RPC directly.
CREATE OR REPLACE FUNCTION abhihub.claim_six_month_premium_offer(p_user_id uuid)
RETURNS TABLE (result_status text, premium_expires_at timestamptz)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = abhihub, pg_temp
AS $$
DECLARE
    v_offer abhihub.premium_offer_campaigns%ROWTYPE;
    v_account_created_at timestamptz;
    v_subscription_tier text;
    v_current_expires_at timestamptz;
    v_expiry_base timestamptz;
    v_premium_expires_at timestamptz;
    v_claim_id uuid;
BEGIN
    IF p_user_id IS NULL THEN
        RETURN QUERY SELECT 'account_not_found'::text, NULL::timestamptz;
        RETURN;
    END IF;

    SELECT *
      INTO v_offer
      FROM abhihub.premium_offer_campaigns
     WHERE id = 'free-six-month-premium'
     FOR SHARE;

    IF NOT FOUND
       OR NOT v_offer.is_active
       OR now() < v_offer.starts_at
       OR (v_offer.ends_at IS NOT NULL AND now() > v_offer.ends_at) THEN
        RETURN QUERY SELECT 'offer_unavailable'::text, NULL::timestamptz;
        RETURN;
    END IF;

    SELECT u.created_at
      INTO v_account_created_at
      FROM auth.users AS u
     WHERE u.id = p_user_id;

    IF NOT FOUND THEN
        RETURN QUERY SELECT 'account_not_found'::text, NULL::timestamptz;
        RETURN;
    END IF;

    IF v_account_created_at >= v_offer.eligibility_created_before THEN
        RETURN QUERY SELECT 'ineligible'::text, NULL::timestamptz;
        RETURN;
    END IF;

    SELECT p.subscription_tier, p.subscription_expires_at
      INTO v_subscription_tier, v_current_expires_at
      FROM abhihub.profiles AS p
     WHERE p.id = p_user_id
     FOR UPDATE;

    IF NOT FOUND THEN
        RETURN QUERY SELECT 'account_not_found'::text, NULL::timestamptz;
        RETURN;
    END IF;

    IF lower(coalesce(v_subscription_tier, '')) = 'premium'
       AND v_current_expires_at IS NULL THEN
        RETURN QUERY SELECT 'already_lifetime_premium'::text, NULL::timestamptz;
        RETURN;
    END IF;

    INSERT INTO abhihub.premium_offer_claims (
        campaign_id,
        user_id,
        account_created_at,
        premium_expires_at
    )
    VALUES (
        v_offer.id,
        p_user_id,
        v_account_created_at,
        now()
    )
    ON CONFLICT (campaign_id, user_id) DO NOTHING
    RETURNING id INTO v_claim_id;

    IF v_claim_id IS NULL THEN
        RETURN QUERY SELECT 'already_claimed'::text, NULL::timestamptz;
        RETURN;
    END IF;

    v_expiry_base := now();
    IF lower(coalesce(v_subscription_tier, '')) = 'premium'
       AND v_current_expires_at > now() THEN
        v_expiry_base := v_current_expires_at;
    END IF;
    v_premium_expires_at := v_expiry_base + make_interval(months => v_offer.duration_months);

    UPDATE abhihub.profiles
       SET subscription_tier = 'premium',
           subscription_expires_at = v_premium_expires_at
     WHERE id = p_user_id;

    UPDATE abhihub.premium_offer_claims
       SET premium_expires_at = v_premium_expires_at
     WHERE id = v_claim_id;

    RETURN QUERY SELECT 'success'::text, v_premium_expires_at;
END;
$$;

REVOKE ALL ON FUNCTION abhihub.claim_six_month_premium_offer(uuid)
    FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION abhihub.claim_six_month_premium_offer(uuid)
    TO service_role;

NOTIFY pgrst, 'reload schema';
