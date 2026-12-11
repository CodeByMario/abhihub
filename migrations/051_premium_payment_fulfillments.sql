-- Persist Premium payment idempotency and entitlement changes atomically.
-- Apply after the existing payment and Premium migrations.

CREATE TABLE IF NOT EXISTS abhihub.premium_subscription_fulfillments (
    order_id text PRIMARY KEY,
    payment_id text UNIQUE,
    user_id uuid NOT NULL REFERENCES abhihub.profiles(id) ON DELETE CASCADE,
    plan_id text NOT NULL CHECK (
        plan_id IN ('monthly_pass', 'semester_pro', 'yearly_pro', 'day_pass', 'exam_sprint')
    ),
    premium_expires_at timestamptz NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS premium_subscription_fulfillments_user_idx
    ON abhihub.premium_subscription_fulfillments (user_id, created_at DESC);

ALTER TABLE abhihub.premium_subscription_fulfillments ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS premium_subscription_fulfillments_service_role_all
    ON abhihub.premium_subscription_fulfillments;
CREATE POLICY premium_subscription_fulfillments_service_role_all
    ON abhihub.premium_subscription_fulfillments
    FOR ALL TO service_role
    USING (true)
    WITH CHECK (true);

GRANT ALL ON TABLE abhihub.premium_subscription_fulfillments TO service_role;
GRANT USAGE ON SCHEMA abhihub TO service_role;

-- Backfill completed Premium orders so an old payment replay after deployment
-- cannot grant the same plan again. Order IDs are available even if a legacy
-- record did not persist its Razorpay payment ID.
INSERT INTO abhihub.premium_subscription_fulfillments (
    order_id,
    payment_id,
    user_id,
    plan_id,
    premium_expires_at
)
SELECT
    tx.order_id,
    tx.payment_id,
    tx.user_id,
    split_part(note.value, '=', 2),
    coalesce(p.subscription_expires_at, tx.captured_at, tx.updated_at, tx.created_at, now())
  FROM abhihub.credit_transactions AS tx
  JOIN abhihub.profiles AS p ON p.id = tx.user_id
  CROSS JOIN LATERAL unnest(string_to_array(coalesce(tx.admin_notes, ''), ';')) AS note(value)
 WHERE tx.order_id IS NOT NULL
   AND tx.status IN ('completed', 'verified')
   AND split_part(note.value, '=', 1) = 'plan_id'
   AND split_part(note.value, '=', 2) IN (
       'monthly_pass', 'semester_pro', 'yearly_pro', 'day_pass', 'exam_sprint'
   )
ON CONFLICT DO NOTHING;

CREATE OR REPLACE FUNCTION abhihub.fulfill_premium_subscription(
    p_payment_id text,
    p_order_id text,
    p_user_id uuid,
    p_plan_id text
)
RETURNS TABLE (result_status text, premium_expires_at timestamptz)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = abhihub, pg_temp
AS $$
DECLARE
    v_duration_seconds integer;
    v_subscription_tier text;
    v_current_expires_at timestamptz;
    v_expiry_base timestamptz;
    v_premium_expires_at timestamptz;
    v_inserted_order_id text;
    v_existing_order_id text;
    v_existing_user_id uuid;
    v_existing_plan_id text;
BEGIN
    IF nullif(trim(p_payment_id), '') IS NULL
       OR nullif(trim(p_order_id), '') IS NULL
       OR p_user_id IS NULL THEN
        RETURN QUERY SELECT 'invalid_request'::text, NULL::timestamptz;
        RETURN;
    END IF;

    v_duration_seconds := CASE p_plan_id
        WHEN 'monthly_pass' THEN 2592000
        WHEN 'semester_pro' THEN 15552000
        WHEN 'yearly_pro' THEN 31536000
        WHEN 'day_pass' THEN 86400
        WHEN 'exam_sprint' THEN 604800
        ELSE NULL
    END;

    IF v_duration_seconds IS NULL THEN
        RETURN QUERY SELECT 'invalid_plan'::text, NULL::timestamptz;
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
        RETURN QUERY SELECT 'already_premium'::text, NULL::timestamptz;
        RETURN;
    END IF;

    v_expiry_base := GREATEST(now(), coalesce(v_current_expires_at, now()));
    v_premium_expires_at :=
        v_expiry_base + make_interval(secs => v_duration_seconds);

    INSERT INTO abhihub.premium_subscription_fulfillments (
        order_id,
        payment_id,
        user_id,
        plan_id,
        premium_expires_at
    )
    VALUES (
        p_order_id,
        p_payment_id,
        p_user_id,
        p_plan_id,
        v_premium_expires_at
    )
    ON CONFLICT DO NOTHING
    RETURNING order_id INTO v_inserted_order_id;

    IF v_inserted_order_id IS NULL THEN
        SELECT f.order_id, f.user_id, f.plan_id, f.premium_expires_at
          INTO v_existing_order_id, v_existing_user_id, v_existing_plan_id,
               v_premium_expires_at
          FROM abhihub.premium_subscription_fulfillments AS f
         WHERE f.order_id = p_order_id OR f.payment_id = p_payment_id
         LIMIT 1;

        IF NOT FOUND THEN
            RETURN QUERY SELECT 'fulfillment_state_unavailable'::text, NULL::timestamptz;
            RETURN;
        END IF;

        IF v_existing_order_id <> p_order_id
           OR v_existing_user_id <> p_user_id
           OR v_existing_plan_id <> p_plan_id THEN
            RETURN QUERY SELECT 'payment_conflict'::text, NULL::timestamptz;
            RETURN;
        END IF;

        RETURN QUERY SELECT 'already_fulfilled'::text, v_premium_expires_at;
        RETURN;
    END IF;

    UPDATE abhihub.profiles
       SET subscription_tier = 'premium',
           subscription_expires_at = v_premium_expires_at
     WHERE id = p_user_id;

    RETURN QUERY SELECT 'fulfilled'::text, v_premium_expires_at;
END;
$$;

REVOKE ALL ON FUNCTION abhihub.fulfill_premium_subscription(text, text, uuid, text)
    FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION abhihub.fulfill_premium_subscription(text, text, uuid, text)
    TO service_role;

NOTIFY pgrst, 'reload schema';
