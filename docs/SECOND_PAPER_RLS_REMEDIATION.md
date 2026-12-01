# Second PAPER intraday ledger: least-privilege RLS remediation

## Findings (GitHub Actions run 46728583030)

The database connection in the current `INTRADAY_DATABASE_URL` secret authenticates as a role with `BYPASSRLS=true` and owns both `intraday_paper.order_intents` and `intraday_paper.order_events`. Both tables have RLS enabled but **zero policies**, and `relforcerowsecurity=false`. The earlier zero-row inventory was therefore **not proof of tenant isolation**.

Do not remove `BYPASSRLS` from an existing shared/admin role, change existing ownership, enable order submission, or apply production SQL blindly. The original connection may be used elsewhere and modifications could break unrelated services.

## Required implementation

1. Use a dedicated, **non-superuser, NO BYPASSRLS, non-owner** database login for the second PAPER account. Keep the current admin/migration connection entirely separate. Do not reuse the original swing-trading database secret.
2. Inventory existing table constraints, foreign keys, indexes, ownership, and any existing account/session context before writing migrations. Determine whether both `order_intents` and `order_events` have an enforceable account identifier and how their rows are related. Never use a permissive `USING (true)` / `WITH CHECK (true)` blanket policy as a substitute for tenant isolation.
3. Design narrow SELECT, INSERT, UPDATE (and only if necessary DELETE) grants and RLS policies tied to the verified second PAPER account. For order events, ensure writes can only reference an intent in that account and that changing an account ID cannot move rows between tenants. Restrict schema creation, table alteration, and policy alteration to the migration/admin role.
4. Validate in a **disposable** PostgreSQL instance that the runtime role can read/write its own records, cannot read/write another account's records, cannot bypass RLS, cannot change ownership or policies, and that retry/idempotency and transaction recovery still work. Verify server-side account binding rather than trusting arbitrary user-controlled session variables.
5. Apply reviewed migration using separate administrator credentials during a controlled maintenance operation. Use the least-privilege connection only for runtime. Update `INTRADAY_DATABASE_URL` to this dedicated runtime connection only after testing. Never print credentials in logs or PRs.
6. Re-run the RLS policy audit and build a behavioral cross-tenant isolation test. Passing metadata inspection alone is insufficient. Verify durable backups and restore procedures, broker/ledger reconciliation, market calendar, end-of-day flattening, and risk controls independently before any order execution.

## Current operating state

All development workflows remain read-only with `INTRADAY_PAPER_ORDERS=0`. No broker orders, production migrations, role grants, or account secrets have been changed by this review.
