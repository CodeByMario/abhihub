-- Limit the six-month Premium offer to the first 20 eligible claimants.
-- Apply after 048_six_month_premium_offer.sql.

ALTER TABLE abhihub.premium_offer_campaigns
    ADD COLUMN IF NOT EXISTS max_claims smallint NOT NULL DEFAULT 20;

UPDATE abhihub.premium_offer_campaigns
   SET max_claims = 20
 WHERE id = 'free-six-month-premium';

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
          FROM pg_constraint
         WHERE conname = 'premium_offer_campaigns_max_claims_fixed'
           AND conrelid = 'abhihub.premium_offer_campaigns'::regclass
    ) THEN
        ALTER TABLE abhihub.premium_offer_campaigns
            ADD CONSTRAINT premium_offer_campaigns_max_claims_fixed
            CHECK (max_claims = 20);
    END IF;
END
$$;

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
    v_claim_count integer;
BEGIN
    IF p_user_id IS NULL THEN
        RETURN QUERY SELECT 'account_not_found'::text, NULL::timestamptz;
        RETURN;
    END IF;

    -- Serializes claims against this campaign so concurrent requests cannot exceed the cap.
    SELECT *
      INTO v_offer
      FROM abhihub.premium_offer_campaigns
     WHERE id = 'free-six-month-premium'
     FOR UPDATE;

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

    IF EXISTS (
        SELECT 1
          FROM abhihub.premium_offer_claims
         WHERE campaign_id = v_offer.id
           AND user_id = p_user_id
    ) THEN
        RETURN QUERY SELECT 'already_claimed'::text, NULL::timestamptz;
        RETURN;
    END IF;

    SELECT count(*)
      INTO v_claim_count
      FROM abhihub.premium_offer_claims
     WHERE campaign_id = v_offer.id;

    IF v_claim_count >= v_offer.max_claims THEN
        RETURN QUERY SELECT 'sold_out'::text, NULL::timestamptz;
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
