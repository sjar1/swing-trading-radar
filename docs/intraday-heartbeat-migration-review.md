# Heartbeat ledger migration: review-only plan

**Status:** NOT AUTHORIZED for production. Do not run the disposable SQL file against Supabase.

## Preconditions
- Confirm the target is Alpaca PAPER infrastructure and the intended Supabase project.
- Confirm the existing `intraday_paper` schema and absence of `reconciliation_heartbeats`.
- Capture a verified database backup and restore plan. Confirm schema owner, grants, and row-level-security expectations.
- Require a separate explicit production migration authorization. Do not use the intraday order-execution workflow.

## Migration
- In a separately reviewed, manually approved deployment, create only `intraday_paper.reconciliation_heartbeats` and its timestamp index.
- Preserve all existing `intraday_paper` tables. No account history or trade records should be altered.
- Enforce least-privilege writer permissions and appropriate read access. The current prototype has not validated production RLS, privileges, or producer authenticity.
- Initially keep the heartbeat producer OFF; no automatic health certification or entry authorization.

## Verification
- Confirm table structure, constraints, index, and read-only inspection.
- Test unhealthy heartbeat persistence, missing/stale status, and deliberate rejection of unsupported healthy rows.
- Independently verify reconciliation producer provenance and account history before treating any healthy heartbeat as evidence.
- Keep `execution_enabled=false` and `entry_permitted=false` throughout.

## Rollback
- Stop any heartbeat producer first. Export/retain heartbeat evidence as needed.
- Only with separate approval, drop the newly created table (and its dependent index), **not** the shared schema.
- Dropping the table destroys heartbeat records: require a retention decision and backup before production rollback.
- Re-run read-only preflight and confirm pre-existing tables remain intact.

## Limitations
- Disposable migration rehearsal is not a production migration or restore test.
- No production DDL, data writes, or broker writes are authorized by this plan.
