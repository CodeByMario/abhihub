CREATE TABLE IF NOT EXISTS abhihub.extension_licenses (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES abhihub.profiles(id) ON DELETE CASCADE,
    plan TEXT NOT NULL CHECK (plan IN ('6mo', '1yr', 'lifetime')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    expires_at TIMESTAMPTZ,
    device_id TEXT,
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'revoked')),
    payment_id TEXT NOT NULL UNIQUE,
    CONSTRAINT extension_licenses_expiry_matches_plan
        CHECK ((plan = 'lifetime' AND expires_at IS NULL) OR
               (plan <> 'lifetime' AND expires_at IS NOT NULL))
);

CREATE INDEX IF NOT EXISTS extension_licenses_user_status_expiry_idx
    ON abhihub.extension_licenses (user_id, status, expires_at);

ALTER TABLE abhihub.extension_licenses ENABLE ROW LEVEL SECURITY;
GRANT ALL ON TABLE abhihub.extension_licenses TO service_role;

NOTIFY pgrst, 'reload schema';
