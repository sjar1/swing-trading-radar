# Existing intraday_audit_reader password and GitHub secret setup — REVIEW ONLY

**Status: procedure prepared, not executed.** Do not paste a password, database URL, or certificate private material into ChatGPT, GitHub code, SQL editor history, workflow logs, or issues. Password rotation is a production role change and requires explicit approval before execution.

## Current evidence
- Production role `intraday_audit_reader` exists and can log in; no superuser, role administration, database creation, replication or BYPASSRLS privileges were observed.
- It has USAGE on `intraday_paper` and SELECT on four existing tables. All four tables have RLS enabled and zero policies. **A valid password does not guarantee visible rows or complete backups.**
- Previous `SET LOCAL ROLE` exercise failed with permission denied. Do not treat it as a successful audit-reader query.
- Existing repository secret `INTRADAY_SUPABASE_AUDIT_DATABASE_URL` may contain administrator credentials; **do not reuse or overwrite it** without independently confirming the username.

## Recommended password change — interactive psql (preferred)
1. On a trusted machine with PostgreSQL `psql` installed, obtain a current production connection from the Supabase dashboard's Connect panel. For a session-pooler connection, the username commonly has the form `postgres.<project-ref>`; the audit reader's pooler username may need `intraday_audit_reader.<project-ref>`. Confirm the exact connection syntax in the dashboard and test it without displaying the password.
2. Download the Supabase database CA certificate from the project settings. Connect with hostname verification, e.g. `psql "host=<trusted-host> port=5432 dbname=postgres user=<authorized-admin-user> sslmode=verify-full sslrootcert=<trusted-ca-file>"`. Supply the admin password only through the interactive prompt or a secure credential manager; do not put it in a command-line URL.
3. Verify the intended target exists and inspect privileges with **read-only** SQL:
   ```sql
   SELECT rolname, rolcanlogin, rolsuper, rolcreatedb, rolcreaterole,
          rolreplication, rolbypassrls
   FROM pg_roles WHERE rolname='intraday_audit_reader';
   ```
4. **Only after separate explicit approval to rotate this production role password**, use the interactive `psql` meta-command (NOT SQL and NOT the Supabase SQL editor):
   ```text
   \password intraday_audit_reader
   ```
   `psql` prompts twice without echoing the new password, and sends the role-password update without putting the plaintext in SQL history. Use a unique password generated and stored in your password manager. This rotates any existing password and may interrupt other clients using this role; first inventory existing consumers.
5. If `psql` is unavailable, **do not paste a real password into `ALTER ROLE ... PASSWORD '...'` in the hosted SQL editor**; query history, browser/session telemetry, and audit logs may retain it. Arrange a secure interactive administration method instead.
6. Do not alter RLS, role membership, grants, ownership or other roles as part of password setup.

## Connection and GitHub Actions secret
1. Construct the dedicated audit-reader connection using the correct direct or session-pooler host and username, `dbname=postgres`, TLS `sslmode=verify-full` and verified CA. Encode any special characters in a URL password correctly, or use a secure libpq connection service configuration. Confirm the role via `SELECT current_user;` on a private direct connection before using CI.
2. In GitHub repository `sjar1/swing-trading-radar`, go to **Settings → Environments → intraday-backup → Environment secrets → Add secret**.
3. Name the secret **`INTRADAY_AUDIT_READER_DATABASE_URL`** (the exact name expected by `.github/workflows/intraday-audit-reader-visibility-check.yml`). Supply the audit-reader URL privately. **Do not replace** `INTRADAY_SUPABASE_AUDIT_DATABASE_URL` or `INTRADAY_DATABASE_URL`.
4. The current manual visibility workflow does not yet enforce verified CA/hostname TLS at the workflow level. **Do not dispatch it until its TLS configuration and credential handling have been separately reviewed and hardened.** If a CA is needed, use a restricted environment secret or a verified non-secret certificate source.
5. The test must fail if `current_user` is not `intraday_audit_reader`, and must only query aggregate visibility; no row content, credentials, dumps or artifacts.

## Visibility test and acceptance
- Capture a fresh authorized baseline of aggregate row counts and compare to counts returned by the actual audit-reader login in a controlled read-only connection.
- Because RLS is enabled and no policies exist, expect possible zero visibility for non-bypass readers. A password rotation does **not** fix RLS.
- Never enable BYPASSRLS, broaden policies, or grant table ownership just to make the test pass. A complete, tightly isolated backup design needs separate security review.
- GitHub Actions artifact upload of production data, production schema migrations, and Alpaca PAPER order activation remain separately blocked.

References: https://supabase.com/docs/guides/database/psql and https://supabase.com/docs/guides/database/postgres/row-level-security
