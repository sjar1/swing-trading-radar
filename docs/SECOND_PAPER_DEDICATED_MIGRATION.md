# Dedicated SECOND PAPER database migration — proposed, NOT applied

User confirmed `INTRADAY_DATABASE_URL` points to a database dedicated exclusively to the second intraday PAPER account. This is an **operational assertion**, not an independent verification of network/database isolation.

## Files
- `sql/second_paper_dedicated_runtime_review.sql`: proposed role, grants, and RLS policies; **review only**.
- The migration intentionally preserves the actual session-date and client-order foreign keys, constraints, and existing administrator role.

## Important limitations
- The dedicated-database RLS policies use `USING (true)` and `WITH CHECK (true)` **only for the dedicated runtime role**. They are *not tenant-scoped* and are unsafe if the database is shared with another trading account. Database-level separation is therefore a required prerequisite.
- The role is created without a password. Set a strong credential via the approved secret manager, outside GitHub logs and migrations, before use.
- The migration deliberately does not change existing BYPASSRLS administrator credentials or `INTRADAY_DATABASE_URL`. It does not remove unrelated PUBLIC table grants; those must be separately audited before runtime deployment.
- Existing tables have no verified backup/restore. Do not execute migration until a tested restorable backup exists.
- Runtime privileges may need narrowing further after checking application queries and sequences; no automatic production writes are authorized.
- `INTRADAY_PAPER_ORDERS=0` must remain set.

## Safe next actions
1. Run migration SQL **only in a disposable clone** of the actual schema; validate role, SELECT/INSERT/UPDATE restrictions, no DELETE/DDL, RLS visibility and broker account isolation.
2. Verify backup/restore, PUBLIC grants, sequences, role membership, runtime query compatibility and full migration rollback.
3. Request explicit approval for applying reviewed SQL to persistent database and rotating runtime secret.
4. After production migration, rerun read-only audit using new runtime connection, reconcile broker ledger, and test execution safeguards. No broker orders before independent approval.
