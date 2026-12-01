# Intraday PAPER durable state — production migration REVIEW ONLY

**State: BLOCKED.** This package is a candidate, not deployment authorization. No production Supabase connection, writes, broker orders, or production role grants are permitted in this milestone.

## Candidate scope
The SQL defines new `intraday_paper` tables for broker fill ledger (including exact execution price), checkpoint, batch receipts, and producer replay watermark. It does not migrate existing data, establish account ownership, certify broker activity, or deploy a heartbeat producer. Existing production schema conflicts must be independently inventoried. The SQL uses CREATE IF NOT EXISTS, which does **not** verify an existing table has the required columns, constraints, ownership, RLS, or grants.

## Required approvals and gates before any production write
1. Explicit approval for a named production migration, separate from this review-only work.
2. Independently verified Supabase backup/PITR capability and a successful restore drill to an isolated target, with recorded recovery point, recovery time, and retention.
3. Read-only production inventory: existing schema, ownership, role privileges, policies, extensions, row counts, and dependent objects.
4. Reviewed versioned migration with schema fingerprint assertions, a migration lock, and fail-closed behavior on conflicts.
5. Least-privilege identities with separate migration owner, insert-only fill writer, append-only receipt writer, checkpoint/watermark updater, and read-only auditor. Validate RLS and column/table permissions; never grant to anon/authenticated/public.
6. Authenticated heartbeat producer with protected HMAC secret, durable monotonic replay watermark, and bounded staleness; self-reported health is insufficient.
7. Alpaca PAPER account ownership and full fill-history completeness; validate nonempty real fill mapping and independently reconcile broker fills, orders, and positions.
8. Verified protective-exit behavior and explicit separately scoped paper-only pilot authorization. Live-money trading remains prohibited.

## Rollback / recovery
Do **not** automatically DROP schema/tables in production: data may exist. If migration fails before COMMIT, PostgreSQL transaction rollback should undo transactional DDL. After COMMIT, halt writers, capture evidence and dependency inventory, restore from a verified backup/PITR into an isolated environment, compare ledger/checkpoint receipts and obtain a separate change approval for any compensating DDL or data restore. Never reset checkpoints or replay watermarks merely to make health green.

## Offline acceptance
Run the dedicated workflow against disposable PostgreSQL. Confirm schema constraints, reapplication behavior, absence of destructive SQL, and no production credentials or Alpaca connectivity. Passing offline tests does not authorize production writes or trading.
