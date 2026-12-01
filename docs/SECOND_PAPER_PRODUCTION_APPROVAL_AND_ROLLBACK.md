# SECOND PAPER production migration: approval gate and recovery plan

**Status: NOT APPROVED, NOT DEPLOYED.** The isolated migration dry run passed in GitHub Actions run 46731628984 (4 tests). The test uses an approximate disposable schema, not a Supabase clone or a tested restoration.

## Verified
- User confirms the database is dedicated to the second PAPER account; independently verifying database-level exclusivity remains pending.
- Catalog inventories identify sessions, order_intents, order_events, equity_samples and ID sequences order_events_id_seq and equity_samples_id_seq.
- Proposed restricted role and policies pass current disposable tests, including inserts, FK checks, role grants, ID defaults and forbidden operations.
- Existing production runtime URL uses privileged postgres role. Orders remain disabled.

## Blocking requirements before any persistent change
1. **Restorable backup:** Confirm Supabase backup/PITR availability for this project, capture a restore point, restore to a *separate* test database, and check schema, rows and constraints. A dashboard backup indicator alone is not a restore test. Record operator and timestamp, but not secrets.
2. **Database exclusivity:** Verify the Supabase project and database are not used by the original swing PAPER account; inventory all connection consumers and environment variables without printing secret values.
3. **Real schema compatibility:** Test migration and rollback against restored DDL/data, including sequences and actual column defaults. Confirm app SQL only needs granted permissions. Verify any existing role and policy name collision.
4. **PUBLIC grants and ownership:** Audit schema/table/sequence grants and role membership, including any indirect access. Current privileged postgres role must not be used by normal intraday runtime.
5. **Role provisioning:** Create separate strong runtime credentials through an approved secret manager. Proposed SQL creates a login role with no password; do not place passwords in SQL, source or CI logs.
6. **Rollback rehearsal:** Prove the rollback in a restored test database. Ensure a rollback cannot strand open broker orders or erase ledger evidence.
7. **Explicit approval:** Request approval specifying database/project, SQL revision, maintenance window, rollback operator and secret rotation. Do not interpret a generic “Proceed” as permission for persistent schema changes or broker orders.

## Rollback design (review only; do not run)
- Keep old administrator connection available only for controlled migration and recovery, not normal trading.
- If the new runtime connection fails, immediately disable all intraday order submission and scheduled trading jobs; preserve ledger and broker evidence.
- Revert the application secret to the previous connection only for read-only diagnosis, not to resume trading.
- In a maintenance transaction, revoke runtime role grants and remove only the `second_paper_runtime` policies created by this migration. Avoid dropping the runtime role until no dependent objects remain.
- Restore from the verified backup if data or constraints were damaged, after preserving forensic evidence and reconciling broker orders. Do not blindly replay orders after restoration.
- Re-run integrity, account identity, permission and ledger reconciliation checks before any execution is re-enabled.

## Post-migration validation
- Use the new runtime connection to prove `current_user` is not postgres, is not owner, has no BYPASSRLS, has no schema CREATE and cannot DELETE or ALTER.
- Test read/write paths on an isolated fixture only; validate ledger idempotency, constraints, generated IDs and error handling.
- Verify second Alpaca PAPER account identity, no original-account exposure, reconciliation and kill switch.
- Broker orders remain disabled until separately approved after all gates pass.
