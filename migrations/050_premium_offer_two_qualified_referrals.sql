-- Require two verified, profile-complete referrals for the six-month offer.
-- Referral credits are non-cash and awarded once: 5 credits to each side.
-- Apply after migrations 048 and 049.

CREATE TABLE IF NOT EXISTS abhihub.premium_offer_referral_rewards (
    invitee_id uuid PRIMARY KEY REFERENCES abhihub.profiles(id) ON DELETE CASCADE,
    referrer_id uuid NOT NULL REFERENCES abhihub.profiles(id) ON DELETE CASCADE,
    credits_awarded smallint NOT NULL DEFAULT 0
        CHECK (credits_awarded IN (0, 10)),
    reward_eligible boolean NOT NULL DEFAULT false,
    offer_eligible boolean NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL DEFAULT now()
);

ALTER TABLE abhihub.premium_offer_referral_rewards
    ADD COLUMN IF NOT EXISTS reward_eligible boolean NOT NULL DEFAULT false,
    ADD COLUMN IF NOT EXISTS offer_eligible boolean NOT NULL DEFAULT false;

ALTER TABLE abhihub.premium_offer_referral_rewards
    ALTER COLUMN credits_awarded SET DEFAULT 0;

CREATE INDEX IF NOT EXISTS premium_offer_referral_rewards_referrer_idx
    ON abhihub.premium_offer_referral_rewards (referrer_id);

ALTER TABLE abhihub.premium_offer_referral_rewards ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS premium_offer_referral_rewards_service_role_all
    ON abhihub.premium_offer_referral_rewards;
CREATE POLICY premium_offer_referral_rewards_service_role_all
    ON abhihub.premium_offer_referral_rewards
    FOR ALL TO service_role
    USING (true)
    WITH CHECK (true);

GRANT ALL ON TABLE abhihub.premium_offer_referral_rewards TO service_role;
GRANT USAGE ON SCHEMA abhihub TO service_role;

-- Existing referral signups may already have received the old 50/25 credits.
-- Mark them as non-rewardable so the new 5/5 credit policy cannot pay twice.
INSERT INTO abhihub.premium_offer_referral_rewards (
    invitee_id,
    referrer_id,
    credits_awarded,
    reward_eligible,
    offer_eligible
)
SELECT id, referred_by, 0, false, false
  FROM abhihub.profiles
 WHERE referred_by IS NOT NULL
ON CONFLICT (invitee_id) DO NOTHING;

CREATE OR REPLACE FUNCTION abhihub.register_referral_attribution(
    p_new_user_id uuid,
    p_referrer_code text
)
RETURNS TABLE (result_status text, referrer_id uuid)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = abhihub, pg_temp
AS $$
DECLARE
    v_referrer_id uuid;
    v_existing_referrer_id uuid;
    v_account_created_at timestamptz;
    v_offer_starts_at timestamptz;
    v_offer_ends_at timestamptz;
BEGIN
    IF p_new_user_id IS NULL OR nullif(trim(p_referrer_code), '') IS NULL THEN
        RETURN QUERY SELECT 'invalid_referral'::text, NULL::uuid;
        RETURN;
    END IF;

    SELECT p.id
      INTO v_referrer_id
      FROM abhihub.profiles AS p
     WHERE upper(p.referral_code) = upper(trim(p_referrer_code))
     LIMIT 1;

    IF v_referrer_id IS NULL OR v_referrer_id = p_new_user_id THEN
        RETURN QUERY SELECT 'invalid_referral'::text, NULL::uuid;
        RETURN;
    END IF;

    SELECT u.created_at
      INTO v_account_created_at
      FROM auth.users AS u
     WHERE u.id = p_new_user_id;

    IF NOT FOUND THEN
        RETURN QUERY SELECT 'account_not_found'::text, NULL::uuid;
        RETURN;
    END IF;

    SELECT c.starts_at, c.ends_at
      INTO v_offer_starts_at, v_offer_ends_at
      FROM abhihub.premium_offer_campaigns AS c
     WHERE c.id = 'free-six-month-premium';

    SELECT p.referred_by
      INTO v_existing_referrer_id
      FROM abhihub.profiles AS p
     WHERE p.id = p_new_user_id
     FOR UPDATE;

    IF NOT FOUND THEN
        RETURN QUERY SELECT 'account_not_found'::text, NULL::uuid;
        RETURN;
    END IF;

    IF v_existing_referrer_id IS NOT NULL THEN
        IF v_existing_referrer_id = v_referrer_id THEN
            RETURN QUERY SELECT 'already_referred'::text, v_referrer_id;
        ELSE
            RETURN QUERY SELECT 'different_referrer_already_set'::text, v_existing_referrer_id;
        END IF;
        RETURN;
    END IF;

    UPDATE abhihub.profiles
       SET referred_by = v_referrer_id
     WHERE id = p_new_user_id;

    INSERT INTO abhihub.premium_offer_referral_rewards (
        invitee_id,
        referrer_id,
        reward_eligible,
        offer_eligible
    )
    VALUES (
        p_new_user_id,
        v_referrer_id,
        true,
        v_offer_starts_at IS NOT NULL
        AND v_account_created_at >= v_offer_starts_at
        AND (v_offer_ends_at IS NULL OR v_account_created_at <= v_offer_ends_at)
    );

    RETURN QUERY SELECT 'attributed'::text, v_referrer_id;
END;
$$;

CREATE OR REPLACE FUNCTION abhihub.award_qualified_referral_reward(p_invitee_id uuid)
RETURNS TABLE (result_status text, referrer_id uuid)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = abhihub, pg_temp
AS $$
DECLARE
    v_referrer_id uuid;
    v_email_confirmed_at timestamptz;
    v_invitee_balance integer;
    v_referrer_balance integer;
    v_reward_eligible boolean;
    v_credits_awarded smallint;
BEGIN
    IF p_invitee_id IS NULL THEN
        RETURN QUERY SELECT 'account_not_found'::text, NULL::uuid;
        RETURN;
    END IF;

    SELECT u.email_confirmed_at
      INTO v_email_confirmed_at
      FROM auth.users AS u
     WHERE u.id = p_invitee_id;

    IF NOT FOUND THEN
        RETURN QUERY SELECT 'account_not_found'::text, NULL::uuid;
        RETURN;
    END IF;

    IF v_email_confirmed_at IS NULL THEN
        RETURN QUERY SELECT 'email_unverified'::text, NULL::uuid;
        RETURN;
    END IF;

    IF NOT (
        EXISTS (
            SELECT 1 FROM abhihub.students AS s
             WHERE s.profile_id = p_invitee_id
               AND s.profile_completed IS TRUE
        )
        OR EXISTS (
            SELECT 1 FROM abhihub.teachers AS t
             WHERE t.profile_id = p_invitee_id
               AND t.profile_completed IS TRUE
        )
    ) THEN
        RETURN QUERY SELECT 'profile_incomplete'::text, NULL::uuid;
        RETURN;
    END IF;

    SELECT p.referred_by
      INTO v_referrer_id
      FROM abhihub.profiles AS p
     WHERE p.id = p_invitee_id
     FOR UPDATE;

    IF NOT FOUND OR v_referrer_id IS NULL OR v_referrer_id = p_invitee_id THEN
        RETURN QUERY SELECT 'not_referred'::text, NULL::uuid;
        RETURN;
    END IF;

    SELECT r.reward_eligible, r.credits_awarded
      INTO v_reward_eligible, v_credits_awarded
      FROM abhihub.premium_offer_referral_rewards AS r
     WHERE r.invitee_id = p_invitee_id
       AND r.referrer_id = v_referrer_id
     FOR UPDATE;

    IF NOT FOUND OR NOT v_reward_eligible OR v_credits_awarded = 10 THEN
        RETURN QUERY SELECT 'already_rewarded'::text, v_referrer_id;
        RETURN;
    END IF;

    UPDATE abhihub.profiles
       SET referral_credits = coalesce(referral_credits, 0) + 5,
           reputation_score = coalesce(reputation_score, 0) + 5,
           paper_quota_remaining = coalesce(paper_quota_remaining, 0) + 5
     WHERE id = p_invitee_id
     RETURNING paper_quota_remaining INTO v_invitee_balance;

    UPDATE abhihub.profiles
       SET referral_credits = coalesce(referral_credits, 0) + 5,
           referral_count = coalesce(referral_count, 0) + 1,
           reputation_score = coalesce(reputation_score, 0) + 5,
           paper_quota_remaining = coalesce(paper_quota_remaining, 0) + 5
     WHERE id = v_referrer_id
     RETURNING paper_quota_remaining INTO v_referrer_balance;

    INSERT INTO abhihub.user_credit_ledger (
        user_id, delta, balance, reason, source, ref_id
    )
    VALUES
        (p_invitee_id, 5, v_invitee_balance, 'referral_bonus', 'referral', p_invitee_id::text),
        (v_referrer_id, 5, v_referrer_balance, 'referral_bonus', 'referral', p_invitee_id::text);

    UPDATE abhihub.premium_offer_referral_rewards
       SET credits_awarded = 10
     WHERE invitee_id = p_invitee_id;

    RETURN QUERY SELECT 'awarded'::text, v_referrer_id;
END;
$$;

CREATE OR REPLACE FUNCTION abhihub.get_six_month_premium_offer_referral_progress(p_user_id uuid)
RETURNS TABLE (qualified_referrals integer, total_referrals integer)
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = abhihub, pg_temp
AS $$
    SELECT
        count(*) FILTER (
            WHERE u.email_confirmed_at IS NOT NULL
              AND (
                  EXISTS (
                      SELECT 1 FROM abhihub.students AS s
                       WHERE s.profile_id = p.id
                         AND s.profile_completed IS TRUE
                  )
                  OR EXISTS (
                      SELECT 1 FROM abhihub.teachers AS t
                       WHERE t.profile_id = p.id
                         AND t.profile_completed IS TRUE
                  )
              )
        )::integer AS qualified_referrals,
        count(*)::integer AS total_referrals
      FROM abhihub.profiles AS p
      JOIN abhihub.premium_offer_referral_rewards AS r
        ON r.invitee_id = p.id
       AND r.offer_eligible IS TRUE
      LEFT JOIN auth.users AS u ON u.id = p.id
     WHERE p.referred_by = p_user_id;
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
    v_qualified_referrals integer;
    v_referral_user_id uuid;
BEGIN
    IF p_user_id IS NULL THEN
        RETURN QUERY SELECT 'account_not_found'::text, NULL::timestamptz;
        RETURN;
    END IF;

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

    FOR v_referral_user_id IN
        SELECT p.id
          FROM abhihub.profiles AS p
          JOIN abhihub.premium_offer_referral_rewards AS r
            ON r.invitee_id = p.id
           AND r.offer_eligible IS TRUE
         WHERE p.referred_by = p_user_id
    LOOP
        PERFORM 1
          FROM abhihub.award_qualified_referral_reward(v_referral_user_id);
    END LOOP;

    SELECT count(*)::integer
      INTO v_qualified_referrals
      FROM abhihub.profiles AS p
      JOIN abhihub.premium_offer_referral_rewards AS r
        ON r.invitee_id = p.id
       AND r.offer_eligible IS TRUE
      JOIN auth.users AS u ON u.id = p.id
     WHERE p.referred_by = p_user_id
       AND u.email_confirmed_at IS NOT NULL
       AND (
           EXISTS (
               SELECT 1 FROM abhihub.students AS s
                WHERE s.profile_id = p.id
                  AND s.profile_completed IS TRUE
           )
           OR EXISTS (
               SELECT 1 FROM abhihub.teachers AS t
                WHERE t.profile_id = p.id
                  AND t.profile_completed IS TRUE
           )
       );

    IF v_qualified_referrals < 2 THEN
        RETURN QUERY SELECT 'referrals_required'::text, NULL::timestamptz;
        RETURN;
    END IF;

    SELECT count(*)::integer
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

REVOKE ALL ON FUNCTION abhihub.register_referral_attribution(uuid, text)
    FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION abhihub.award_qualified_referral_reward(uuid)
    FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION abhihub.get_six_month_premium_offer_referral_progress(uuid)
    FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION abhihub.claim_six_month_premium_offer(uuid)
    FROM PUBLIC, anon, authenticated;

GRANT EXECUTE ON FUNCTION abhihub.register_referral_attribution(uuid, text)
    TO service_role;
GRANT EXECUTE ON FUNCTION abhihub.award_qualified_referral_reward(uuid)
    TO service_role;
GRANT EXECUTE ON FUNCTION abhihub.get_six_month_premium_offer_referral_progress(uuid)
    TO service_role;
GRANT EXECUTE ON FUNCTION abhihub.claim_six_month_premium_offer(uuid)
    TO service_role;

NOTIFY pgrst, 'reload schema';
