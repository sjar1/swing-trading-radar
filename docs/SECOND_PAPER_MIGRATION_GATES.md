# Second PAPER ledger: implementation decision and migration gates

Status: **PROPOSED ONLY — NO PRODUCTION CHANGES**. Based on GitHub Actions runs 46729489275 and 46729856376.

## Current dependency graph

`sessions(session_date)` is referenced by `order_intents(session_date)` and `equity_samples(session_date)`. `order_intents(client_order_id)` is referenced by `order_events(client_order_id)`. The current database role owns the tables, can CREATE in the schema, and has BYPASSRLS. No verified account identity columns exist on these inspected ledger tables.

## Preferred architecture

**Use a dedicated database for the second PAPER account** if its isolation can be established. It avoids retrofitting tenant IDs into session dates, equity samples, and existing foreign keys. In a genuinely dedicated database, a narrow non-owner, non-BYPASSRLS runtime role can have only the necessary grants. RLS policies must still be designed and tested; a policy allowing all rows for that sole role is safe only if the entire database is independently verified exclusive to this account and no other tenant can ever connect. Prefer explicit deny-by-default until account ownership is confirmed.

**If the database is shared**, require an immutable account key on sessions, equity samples, order intents and order events; change keys/foreign keys to include account identity, revisit unique indexes and client order ID generation, and test all account-scoped queries. Do not deploy a single-table RLS patch into a shared schema.

## Production migration staging checklist

1. Verify the database and schema are exclusive to the second PAPER account; inspect role membership, schema ownership, connection uses and current backup policy without exposing secrets.
2. Inventory all four tables including equity_samples constraints, triggers, indexes, sequences and functions, plus any downstream SQL queries.
3. Prepare a **disposable clone of the real DDL**. Test least-privilege role, RLS policies, foreign keys, transactions, retry idempotency, and migration rollback there.
4. Verify a restorable backup. Do not claim a snapshot is a backup until a restore test succeeds.
5. Draft a migration that creates a new runtime role without altering existing shared admin roles. Define least-privilege grants and audited policies, and document the rollback.
6. Request explicit user approval for the production migration and secret change. Do not print credentials, change `INTRADAY_DATABASE_URL`, merge trading code, or enable orders without that approval.
7. After migration, independently verify runtime identity, account isolation, ledger writes, broker reconciliation, risk controls, and paper-only execution safeguards.

## Current outcome

No production migration, role modification, backup, broker write or order submission has occurred. `INTRADAY_PAPER_ORDERS=0` remains mandatory.
