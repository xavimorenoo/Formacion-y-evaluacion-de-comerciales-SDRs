-- Run as the owner of auth.sessions (supabase_auth_admin), after provisioning Pein roles.
-- This integration grants no access to passwords, refresh tokens or auth.users rows.
BEGIN;
GRANT USAGE ON SCHEMA auth TO pein_runtime, pein_migrator;
SET LOCAL ROLE supabase_auth_admin;
GRANT REFERENCES (id) ON auth.users TO pein_migrator;
GRANT SELECT (id, user_id, not_after) ON auth.sessions TO pein_runtime;
DROP POLICY IF EXISTS pein_current_session ON auth.sessions;
CREATE POLICY pein_current_session ON auth.sessions FOR SELECT TO pein_runtime
USING (
  id = nullif(current_setting('app.session_id', true), '')::uuid
  AND user_id = nullif(current_setting('app.auth_subject', true), '')::uuid
);
COMMIT;
