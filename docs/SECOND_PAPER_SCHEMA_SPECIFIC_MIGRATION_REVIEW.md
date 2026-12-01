# Second PAPER persistent ledger — schema-specific migration review

**Status: DESIGN ONLY — NOT APPROVED FOR EXECUTION.**

Source: GitHub Actions consolidated preflight run 46729489275. The persistent database was inspected read-only. No production SQL was executed.

## Verified current structure

- `intraday_paper.order_intents` has primary key `client_order_id`, unique nullable `broker_order_id`, and FK `session_date -> intraday_paper.sessions(session_date)`. Columns: client_order_id, session_date, symbol, strategy, reserved_risk, state, broker_order_id, created_at, updated_at, version.
- `intraday_paper.order_events` has primary key `id`, FK `client_order_id -> order_intents(client_order_id)`, unique `(client_order_id,broker_order_id,broker_status,event_at)`. Columns: id, client_order_id, broker_order_id, broker_status, event_at, observed_at, payload.
- Neither table has an `account_id` or tenant key. The `sessions` table has not been inventoried.
- Both tables have RLS enabled but not FORCE RLS; zero policies. The configured connection owns both and has BYPASSRLS.
- Both inspected tables had zero rows visible through the existing privileged connection at the time of the preceding checks. This is not a guarantee of future emptiness.

## Safe architecture choice (proposed)

Prefer a **dedicated second-PAPER database** with a separate runtime connection, rather than modifying any original swing-trading schema. If the current `intraday_paper` schema is proven dedicated to the second PAPER account, a **single-account, least-privilege role** may be sufficient without adding `account_id` to every row; this relies on strict database/schema isolation, not on row-level tenant policies. Otherwise add an immutable, server-validated account identity across sessions, intents and events, enforce account-aware foreign keys, and test cross-tenant isolation before deployment.

The disposable two-role demo is not a production migration: it uses account_id columns absent from the real tables and intentionally simplified constraints.

## Pre-migration evidence still required

1. Read-only inventory of `intraday_paper.sessions`, all foreign keys referencing or referenced by the three ledger tables, all role grants, ownership, schema-level privileges and RLS policies. Verify which database and schema belong exclusively to the second PAPER account, without logging hostnames, connection strings or account identifiers.
2. Confirm dedicated runtime role creation is possible with the intended administrator, separate from the existing BYPASSRLS role. Avoid changing existing shared roles.
3. Obtain a restorable backup and verify restore in a disposable database. An empty table is not a backup.
4. Draft exact migration and rollback after choosing dedicated single-account versus tenant-key design. Migration must preserve existing constraints and unique keys and handle concurrency/idempotency.
5. Test proposed migration against a disposable **clone of the actual schema** and verify role grants, policy behavior, inserts, foreign keys, updates, retries and recovery.
6. Obtain explicit approval before applying persistent DDL, rotating secrets, or enabling any PAPER orders.

## Execution safety

`INTRADAY_PAPER_ORDERS=0` remains required. This document authorizes no production changes, migrations, broker orders or original swing-account modifications.
