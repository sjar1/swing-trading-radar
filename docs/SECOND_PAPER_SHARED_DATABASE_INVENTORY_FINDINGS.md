# Shared Supabase database: observed isolation inventory and next gates

**Read-only inventory:** GitHub Actions run 46737074068 (2026-12-01) succeeded. **Production migration remains on hold.**

## Verified observations
- Connection database: `postgres`; runtime connection role: `postgres`, with `BYPASSRLS=true`.
- Application intraday schema: `intraday_paper`.
- Tables: `sessions`, `order_intents`, `order_events`, `equity_samples`. Each has RLS enabled, not FORCE RLS, and is owned by `postgres`.
- No `pg_policies` rows in `intraday_paper`.
- No direct PUBLIC privileges for the four intraday tables or for the intraday schema.
- ID sequences: `order_events_id_seq` and `equity_samples_id_seq`, owned by `postgres`.
- No `intraday_paper_runtime` role observed.
- The schema inventory contained no user-owned swing tables in the enumerated schemas; this **does not establish** how swing uses Supabase or that no other account data exists.

## Critical design implications
- A new intraday runtime role must not own tables, have BYPASSRLS, or inherit powerful roles.
- Policies with `USING (true)` are not tenant isolation on their own. They may be acceptable only for a narrowly granted intraday-only role on strictly intraday tables, after negative access tests against swing schemas and objects.
- Audit all role grants, default privileges, schema usage, sequences and existing workflows before any role migration.
- Existing review-only SQL written for a dedicated database is **not approved** for this shared database.
- A Supabase project-level backup/restore must protect both workloads; prove a restore on a separate destination before production DDL.
- Keep `INTRADAY_PAPER_ORDERS=0`; do not change existing swing workflows or secrets.

## Next safe steps
1. Read-only audit of GitHub workflow and application SQL usage to identify original swing and second intraday DB connections; report secret **names** only, never values.
2. Compare actual table and sequence privileges for `anon`, `authenticated`, `service_role`, `postgres` and any future runtime role.
3. Create a shared-database **disposable** clone containing representative swing objects; add tests that intraday role cannot read/write swing objects and swing role cannot read/write intraday objects.
4. Verify Supabase backups and restoration, including rollback preserving both systems.
5. Prepare shared-project-specific migration and ask for explicit, scoped approval. Never place broker orders as part of schema work.
