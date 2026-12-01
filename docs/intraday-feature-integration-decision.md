# Intraday feature integration decision — 2026-12-01

**NO-GO: Do not directly merge the old feature branch into main.**

## Verified divergence
GitHub compare of `main...feature/paper-readonly-evidence-report-20261201` reports:
- **628 commits ahead** on the feature branch
- **1,569 commits behind** main
- **300 file entries returned** in the comparison (API results may be capped)
- Status: **diverged**

The green offline major readiness run [46703236693](https://github.com/sjar1/swing-trading-radar/actions/runs/46703236693) tested the feature branch, not current main. The drift run [46703427792](https://github.com/sjar1/swing-trading-radar/actions/runs/46703427792) completed but did not merge anything.

## Safe integration plan
1. Freeze direct merging of the long-lived feature branch. Preserve main and feature SHAs and their provenance.
2. Inventory individual runtime modules, migrations, tests, workflow files, and entry points. Identify feature-only files and main-side replacements; avoid overwriting main's newer trading safeguards.
3. Create a **new integration branch from current main** and cherry-pick or port only reviewed, dependency-complete modules. Do not automatically enable workflows or schedules.
4. Execute offline and disposable PostgreSQL tests on the **integration branch itself**, including broker recovery, duplicate protection, exit/restart, account isolation and schema migration rehearsal.
5. Require a human-reviewed pull request with file-by-file changes and documented conflicts; do not auto-merge.
6. Even after a clean merge, production migration, FORCE RLS, credentials, durable backup setup, and PAPER-only pilot require their separate explicit approvals.

## Recovery and deployment blockers
- No approved private S3 bucket, encryption-key custody, OIDC backup role, or independently restored durable backup.
- Production missing four expected tables; FORCE RLS not enabled on existing four.
- Independently verified producer identity and least privilege outstanding.
- Broker lifetime fills/orders/positions and protective exits need production-account read-only reconciliation.
- Automatic orders remain disabled (`INTRADAY_PAPER_ORDERS=0`).

**Decision:** use selective integration from current main, not direct feature merge.
