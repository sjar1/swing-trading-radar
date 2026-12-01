# Shared Supabase isolation: next-stage evidence plan

## Verified CI
Run [46737422333](https://github.com/sjar1/swing-trading-radar/actions/runs/46737422333) passed all seven tests on **disposable** PostgreSQL. Both simulated roles could access their own schema and were denied reads/writes on the other's schema. This is not a test of the original swing account's actual database objects.

## Repository inspection
Additional existing read-only workflows were identified:
- `.github/workflows/intraday-production-privilege-graph-readonly.yml` checks production privileges using the `INTRADAY_DATABASE_URL` secret, but checks out `feature/paper-readonly-evidence-report-20261201` (a separate branch); review the exact script before running.
- `.github/workflows/intraday-production-evidence-batch-readonly.yml` inventories production metadata and reports blockers, but likewise checks out the separate feature branch.
- `.github/workflows/intraday-isolated-restore-verification.yml` requires a distinct `INTRADAY_ISOLATED_RESTORE_DATABASE_URL` secret and only checks a separate endpoint, **not** backup provenance. It should not be interpreted as proof of an actual restore.

## Required next checks
1. Trace the original swing workflows' Supabase usage, connection secret names, and tables. Do not print secret values.
2. Verify actual schema permissions and inherited grants for both workloads. Existing `intraday_paper` schema has no direct PUBLIC grants, but the `postgres` runtime role bypasses RLS.
3. Verify the shared project's backup capability, create an independently restored clone, and prove backup provenance.
4. Test intraday negative access to **actual swing objects** in the clone and vice versa. The simulated `swing_paper.positions` table does not prove real swing isolation.
5. Review role design, runtime query compatibility, sequences, default privileges, and rollback on the clone.
6. Obtain explicit scoped approval before any shared production Supabase migration. Keep `INTRADAY_PAPER_ORDERS=0` until separately authorized.

No production database changes or broker orders are authorized by the CI success.
