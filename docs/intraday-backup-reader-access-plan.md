# Intraday backup reader: read-only review and grant proposal

**Status: REVIEW ONLY. Do not execute role creation, grants, policy changes or database writes.** Production backup activation and uploads remain blocked.

## Observed source constraints
- Production schema `intraday_paper` currently has four tables: `sessions`, `equity_samples`, `order_intents`, `order_events`.
- All four tables have RLS enabled, no RLS policies, and owner `postgres`. Production does not FORCE RLS; reconstructed recovery does.
- Production grants `intraday_audit_reader` SELECT on four tables, but that does not establish effective row visibility under RLS or suitability for `pg_dump`.
- Existing read-only production rehearsal uses `INTRADAY_DATABASE_URL`; transaction-level read-only settings are not equivalent to a dedicated no-write role.
- Scoped `pg_dump --schema=intraday_paper --no-owner --no-acl` omits roles, grants, ownership, Auth, Storage, other schemas and PITR.

## Read-only inspection queries (operator review; do not run against production without confirming read-only connection)
The queries below inspect metadata and should not expose passwords or user data. Do not publish raw output that includes sensitive role names or operational metadata.

```sql
SELECT current_user, session_user, current_database();
SELECT rolname, rolcanlogin, rolcreatedb, rolcreaterole, rolsuper, rolreplication, rolbypassrls
FROM pg_roles WHERE rolname IN ('intraday_audit_reader','intraday_backup_reader');
SELECT n.nspname, c.relname, c.relowner::regrole AS owner,
       c.relrowsecurity AS rls_enabled, c.relforcerowsecurity AS force_rls
FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
WHERE n.nspname='intraday_paper' AND c.relkind IN ('r','p')
ORDER BY c.relname;
SELECT schemaname, tablename, policyname, roles, cmd
FROM pg_policies WHERE schemaname='intraday_paper';
SELECT grantee, table_name, privilege_type
FROM information_schema.role_table_grants
WHERE table_schema='intraday_paper'
ORDER BY grantee, table_name, privilege_type;
```

## Proposed role properties — NOT SQL to apply
- Dedicated login `intraday_backup_reader`, non-owner, `NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS`, with credential rotation and no inheritance of privileged roles.
- Scope: database CONNECT, schema USAGE, SELECT only on explicitly reviewed `intraday_paper` tables. Do not grant INSERT, UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER, CREATE, TEMP or elevated membership.
- **Blocking RLS issue:** SELECT grants alone do not grant row visibility when RLS is enabled without policies. Do not solve by adding an unrestricted policy, changing FORCE RLS, making the role owner, or granting BYPASSRLS. First review an appropriately constrained backup approach with explicit security approval and proof that all expected rows are captured. If no least-privilege complete export is possible, retain NO-GO.
- Read-only test should verify inability to write in a disposable clone, complete row visibility against separately approved aggregate source counts, and no privilege escalation. Never run a destructive probe against production.
- Require `sslmode=verify-full` and a trusted CA root with hostname verification; verify in a controlled test without logging connection strings. Store the connection URL as environment secret `INTRADAY_BACKUP_READONLY_DATABASE_URL` only after review and authorization.
- Passwords and connection URLs must never enter Git, chat, workflow output, or artifact metadata.

## Authorization gates
1. Review actual source metadata and RLS visibility, document backup role design.
2. Explicitly approve any CREATE ROLE/GRANT production writes in a separate step.
3. Validate effective no-write privileges and complete export on a disposable or read-only controlled exercise.
4. Separately authorize any encrypted production-data artifact upload/retention. No migrations or Alpaca orders are included.

## Live production metadata inspection — 2026-12-01 (READ ONLY)
- Queried Supabase production project `zcmednujkztbhefzcdyy` via metadata-only SELECT; no schema or data mutations.
- `intraday_audit_reader`: LOGIN true, SUPERUSER false, INHERIT true, CREATEROLE false, CREATEDB false, REPLICATION false, BYPASSRLS false.
- No `intraday_backup_reader` role was returned by the role inventory query; no role was created.
- `intraday_paper.equity_samples`, `order_events`, `order_intents`, `sessions`: owner `postgres`, RLS enabled, FORCE RLS false, **zero policies**, `intraday_audit_reader` has SELECT on each and USAGE on schema.
- **Blocking interpretation:** SELECT grants do not establish actual row visibility. With RLS enabled and no applicable policies, a non-owner/non-bypass reader normally sees no rows. Do not assert backup completeness or attempt to fix with broad RLS policies, owner status or BYPASSRLS. Check effective memberships and actual visibility using an approved scoped connection; avoid printing row content.
- Supabase reference: https://supabase.com/docs/guides/database/postgres/row-level-security
- **Decision remains NO-GO** for dedicated reader provisioning, production backup uploads, and scheduled retention until the owner separately authorizes a reviewed solution. No production writes or Alpaca orders.

## Restricted-role visibility exercise — 2026-12-01 (NOT VERIFIED)
- Read-only production baseline using the connected inspection identity: `sessions=3`, `equity_samples=4`, `order_intents=0`, `order_events=0`. Counts are point-in-time, not a guaranteed ongoing snapshot.
- Attempted a transaction-scoped `SET LOCAL ROLE intraday_audit_reader` and aggregate-only SELECT, followed by ROLLBACK. Supabase SQL interface rejected role switching: `42501 permission denied to set role "intraday_audit_reader"`. **No reader-scoped row counts were obtained.** No permissions or data changed.
- Separate metadata check reported the inspection identity as a member of `intraday_audit_reader` and the reader has CONNECT, but this does not override the observed SET ROLE failure or demonstrate effective row visibility.
- **Next controlled test:** connect directly with an already-authorized `intraday_audit_reader` credential using verified TLS in a protected, non-logging environment; execute only aggregate SELECT counts for the four tables and compare with a fresh privileged baseline from the same point in time. Do not print or store credentials or row content. If credentials are unavailable, stop and request separate authorization for credential provisioning. Do not reuse an admin connection as a substitute.
- **Decision:** NO-GO for production backup upload/retention or new role grants until reader visibility and completeness are proven. No migrations, RLS changes, or Alpaca orders.
