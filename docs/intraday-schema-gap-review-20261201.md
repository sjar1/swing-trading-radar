# Intraday missing-table remediation: isolated review (2026-12-01)

**Status: BLOCKED for production and automated PAPER orders.** No production database changes are authorized.

## Evidence
- GitHub Actions run 46746391354: recovery endpoint reachable; production/recovery base-table inventories match.
- Both Supabase projects currently contain only `intraday_paper.sessions`, `equity_samples`, `order_intents`, and `order_events`.
- The trading-code guard expects four additional tables: `broker_fills`, `fill_checkpoint`, `fill_checkpoint_receipts`, and `heartbeat_replay_watermarks`.
- The existing candidate definitions **are available** on branch `feature/paper-readonly-evidence-report-20261201` at `intraday_production_migration_candidate.sql`; they have not been deployed to either project.
- Offline rehearsal workflow: `.github/workflows/intraday-schema-remediation-rehearsal-batch.yml` (uses disposable PostgreSQL only). Also review `intraday_production_migration_review.md` on that feature branch.

## Safe sequence
1. Review the candidate against actual ledger/heartbeat code and run disposable PostgreSQL migration/constraint tests.
2. Review production and recovery column/constraint/policy/role fingerprints, not only table names. The recovery was reconstructed, not independently restored from a backup.
3. Establish independently verified backup provenance and recovery-point evidence. Free-plan/manual logical backup is not the same as managed PITR.
4. Rehearse candidate migration **on a new disposable database**, not the retained recovery copy, and test scoped roles, RLS, grants, duplicate fills, checkpoint monotonicity and heartbeat replay.
5. Require separate explicit approval before any production migration or enabling Alpaca PAPER orders.

## Current safety behavior
The isolated restore workflow intentionally reports `SCHEMA_INCOMPLETE` when expected tables are absent. Do not change it to pass merely by adding tables to the recovery copy: that would break parity and obscure the actual production gap.

## Disposable rehearsal result — PASS (2026-12-01)
- GitHub Actions run: https://github.com/sjar1/swing-trading-radar/actions/runs/46746637957
- Workflow: `intraday-schema-remediation-rehearsal-batch.yml`, job `disposable-rehearsal` — **success**.
- **7/7 tests passed**: candidate table existence, repeatable DDL, no destructive SQL/grants, no PUBLIC table privileges, positive required fill prices, receipt SHA-256 digest shape, heartbeat migration create/repeat/rollback.
- Expected PostgreSQL constraint errors for intentionally invalid input were caught by tests; these do not indicate failed tests.
- **Still blocked:** independent restore origin/backup provenance, production role and RLS review, complete column/constraint/grant schema fingerprints, scoped migration authorization, and separately authorized PAPER pilot. No Supabase changes or Alpaca orders were made by this rehearsal.

## Read-only production/recovery structural comparison (2026-12-01)
- Both projects: four tables; column counts `equity_samples=4`, `order_events=7`, `order_intents=10`, `sessions=8`.
- Constraint counts match by table: `4, 3, 9, 6` respectively. This is **count parity**, not definition parity.
- Both projects: owner `postgres` for all four tables; RLS enabled on all four.
- **Material difference:** production `FORCE RLS=false` for all four; recovery `FORCE RLS=true` for all four. Recovery was reconstructed with stricter RLS and is not an exact restore.
- No production or recovery schema modifications were performed during this inspection.
- Still required: compare actual column types/defaults, constraint definitions, indexes, policies, grants, and object dependencies; establish backup provenance and separate deployment authorization.

## Detailed read-only schema fingerprint comparison (2026-12-01)
- **MATCH:** all four table column types and nullability; all constraint definitions; all eight index definitions; policy inventories (zero policies in each).
- **DIFFERENCE — column defaults:** production `sessions.drawdown DEFAULT 0` and `sessions.trading_blocked DEFAULT true`; recovery has no defaults for these two columns. All other compared column defaults match.
- **DIFFERENCE — grants:** production grants `intraday_audit_reader` SELECT on each of the four tables; recovery has no corresponding grants. This may also require an isolated role/identity recreation review. No grants to anon/authenticated/public were identified in this comparison.
- **DIFFERENCE — FORCE RLS:** recovery forces RLS on four tables; production does not. Both enable RLS; both have zero policies.
- **SECURITY IMPLICATION:** RLS enabled without policies normally denies access to non-bypass roles. Verify dedicated audit-reader effective privileges before asserting read-only application access. Do not disable RLS or add broad grants merely to obtain a green check.
- **RECOMMENDATION:** create a reviewed *recovery-only* reconciliation plan for these differences, but retain original mismatch evidence and require independently proven backup/restore provenance before certifying disaster recovery. No database writes were made.

## Successful real-source logical backup rehearsal (2026-12-01)
- GitHub Actions workflow `intraday-free-logical-backup-restore-rehearsal.yml`, run https://github.com/sjar1/swing-trading-radar/actions/runs/46747341159, job `disposable-restore`: **SUCCESS**.
- A read-only `pg_dump --format=custom --schema=intraday_paper --no-owner --no-acl` exported production schema and rows; backup archive readability and SHA-256 integrity passed.
- `pg_restore --exit-on-error --no-owner --no-acl` succeeded on a disposable PostgreSQL 18 service; four source tables, RLS enabled and primary-key constraints confirmed.
- Temporary backup was deleted; **no persistent backup**, retention or recovery point was established. Role/grant parity cannot be claimed because dump deliberately omits ownership/ACL. No Supabase Auth/Storage/managed services/PITR covered. Not evidence that separately reconstructed recovery project is an exact restored clone.
- No production writes, recovery database writes, or Alpaca orders.
- Next gates: retention-safe backup storage and periodic verify/restore, separately verify role/RLS parity and broker safety gates; explicit authorization required before production schema migration and PAPER order enablement.
