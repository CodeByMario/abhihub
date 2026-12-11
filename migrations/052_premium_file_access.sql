-- Let admins include selected paid documents with an active Premium subscription.
-- Non-Premium access and the document's listed purchase price remain unchanged.

ALTER TABLE abhihub.documents
    ADD COLUMN IF NOT EXISTS premium_free_access boolean NOT NULL DEFAULT false;

COMMENT ON COLUMN abhihub.documents.premium_free_access IS
    'When true, active Premium subscribers can access this paid document without purchasing it.';

CREATE OR REPLACE FUNCTION abhihub.guard_premium_free_access_update()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = abhihub, public, pg_temp
AS $$
BEGIN
    IF NEW.premium_free_access IS DISTINCT FROM OLD.premium_free_access
       AND current_user NOT IN ('postgres', 'service_role')
       AND COALESCE(auth.role(), '') <> 'service_role' THEN
        RAISE EXCEPTION 'premium_free_access can only be changed by an administrator'
            USING ERRCODE = '42501';
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS guard_premium_free_access_update ON abhihub.documents;
CREATE TRIGGER guard_premium_free_access_update
    BEFORE UPDATE OF premium_free_access ON abhihub.documents
    FOR EACH ROW
    EXECUTE FUNCTION abhihub.guard_premium_free_access_update();
