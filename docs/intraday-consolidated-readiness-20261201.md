# Intraday paper trading — consolidated readiness report

Updated: 2026-12-01. Evidence-only review. **NO-GO for autonomous paper orders or production migrations.**

## Verified integration evidence
- Safe Port CI success: https://github.com/sjar1/swing-trading-radar/actions/runs/46711886680
- Integration commit: `406eeea7f6e87250c998ffaf7e5a618219aa3040`.
- Offline tests cover fill parsing, account identity, recovery, protective exit decision logic, ledger, crash and exit recovery.
- Disposable PostgreSQL tests cover atomic fill/checkpoint transactions, duplicate and conflicting replays, simulated crash/restart, concurrent workers, and checkpoint history integrity.
- Evidence-only recovery gate always returns `execution_enabled: false`, even when all simulated prerequisites are supplied.
- These are isolated tests. They do not verify actual Alpaca account state or production database correctness.

## Unresolved blockers and concrete acceptance evidence

| Priority | Gate | Current status | Required evidence before approval |
|---|---|---|---|
| P0 | Durable backup and isolated restore | BLOCKED | User-configured private AWS S3 destination, least-privilege identity, client-side encryption and managed key custody; independently retrieved, decrypted and restored backup; tested recovery point/time. Existing GitHub ephemeral restore rehearsal is not durable. |
| P0 | Producer identity and least privilege | BLOCKED | Authenticated writer identity; explicit scoped grants; FORCE RLS with policy tests; independently reviewed privilege inventory. No production changes authorized. |
| P0 | Production schema | BLOCKED | Review and explicitly authorize migration of missing `broker_fills`, `fill_checkpoint`, `fill_checkpoint_receipts`, `heartbeat_replay_watermarks`; disposable migration and rollback rehearsal. |
| P0 | Broker read-only reconciliation | BLOCKED | Authenticated Alpaca PAPER-only GET transport, paginated lifetime orders/fills/positions, account identity match, duplicate/order lineage and checkpoint coverage, evidence of agreement. Current isolated recovery transport deliberately fails closed. |
| P0 | Protective exits and restart | BLOCKED | Reconcile broker open orders, stop/exit coverage, partial fills and cancel/replaces; heartbeat, restart and failure-injection evidence. No live orders. |
| P0 | PR integration | BLOCKED | Draft PR #4 reviewed, conflicts resolved, main regression and security review, merge explicitly approved. GitHub reports `mergeable: false`; investigate before attempting any merge. |
| P0 | Bounded PAPER-only pilot | NOT AUTHORIZED | Separate explicit approval specifying account, max orders, max notional, max positions, loss limit, stop coverage, kill switch, monitoring, expiry and rollback. Do not change `INTRADAY_PAPER_ORDERS=0` without this. |

## Recommended execution sequence
1. Keep integration branch and draft PR #4 unmerged while verifying source and dependencies.
2. Finish backup destination/key design with the user; create and test a durable encrypted off-platform backup before any production writes.
3. In parallel, build authenticated **read-only** Alpaca PAPER reconciliation and isolated tests; do not grant order permissions to CI.
4. Rehearse schema and security changes in disposable PostgreSQL; request separate explicit production approval.
5. Validate exits, broker reconciliation and restart behavior end-to-end.
6. Review integration PR and pilot controls separately. Green CI alone never grants trading permission.

## Safety invariants
- `INTRADAY_PAPER_ORDERS=0`; no order placement.
- No production Supabase writes, migrations, role changes or secret changes.
- No backup data in GitHub repository, Pages or artifacts.
- The recovery readiness gate is diagnostic only; it never certifies or enables execution.
