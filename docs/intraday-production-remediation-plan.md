# Intraday PAPER production remediation plan

**Status: BLOCKED — review and evidence collection only.** No authorization to change production Supabase or place Alpaca orders.

## Verified observations (2026-12-01)

- Read-only inventory: [run 46700267415](https://github.com/sjar1/swing-trading-radar/actions/runs/46700267415) — expected schema incompatible, four missing tables, four existing tables with RLS enabled and none with FORCE RLS.
- Read-only detailed diagnostics: [run 46700419888](https://github.com/sjar1/swing-trading-radar/actions/runs/46700419888) — missing `broker_fills`, `fill_checkpoint`, `fill_checkpoint_receipts`, `heartbeat_replay_watermarks`; existing `equity_samples`, `order_events`, `order_intents`, `sessions` have RLS enabled but FORCE RLS disabled; all four have privileged owners; broad PUBLIC/anon/authenticated table grants counted as zero.
- Disposable migration rehearsal: [run 46700614835](https://github.com/sjar1/swing-trading-radar/actions/runs/46700614835) — existing migration test suites passed on disposable PostgreSQL. This is not proof of production rollback or compatibility with live data.

## Ordered remediation gates

| Gate | Work package | Required proof before proceeding |
| --- | --- | --- |
| 1 | Recovery prerequisite | Verify Supabase backup/PITR capabilities, obtain approved recovery point, and perform a successful **isolated restore** with documented RPO/RTO. Do not treat a plan or a green CI run as restore proof. |
| 2 | Principal and access inventory | Independently attest authenticated producer principal, role membership, schema/table owners, effective grants, service-role access, RLS policy behavior and account binding. Verify no bypass path; review privileged ownership explicitly. |
| 3 | Schema migration proposal | Review exact SQL and dependencies for four missing tables; test idempotency, constraints, account scoping, existing-data compatibility and rollback on an isolated restored clone. Do not infer that disposable PostgreSQL matches production. |
| 4 | RLS and ownership remediation | Propose FORCE RLS, policy changes and least-privilege ownership changes. Test read/write behavior for every runtime principal on isolated clone, including negative cross-account tests and SECURITY DEFINER paths. |
| 5 | Broker and safety reconciliation | Read-only lifetime Alpaca paper fills/orders/positions reconciliation, existing-position treatment, exclusive account use, protective exits, heartbeat/replay and duplicate prevention tests. |
| 6 | Independent review and explicit pilot approval | Review evidence from gates 1–5; authorize a separately bounded PAPER-only pilot with risk caps and stop conditions. No implicit approval from this plan or workflow success. |

## Acceptance criteria

- All expected tables exist with reviewed schema, constraints and migrations on an isolated restore; no unapproved production changes.
- RLS, FORCE RLS, role ownership and grants are verified for each table, with negative account-isolation tests.
- Backup recovery is demonstrated and independently reviewed.
- Broker ledger matches lifetime paper activity, including preexisting orders/positions, with no duplicate submissions.
- Durable heartbeat, stale-input fail-close, protective exits and restart behavior pass isolated tests.
- A separate explicit authorization names the PAPER-only scope, limits, and rollback/stop procedure.

## Hard stops

If backup/restore evidence, principal identity, account binding, broker reconciliation, safety controls, or pilot approval is missing, remain **BLOCKED**. Do not apply production migrations, alter RLS/ownership, enable INTRADAY_PAPER_ORDERS, or place Alpaca orders.

## Next evidence collection

Start with Supabase control-plane backup/PITR and isolated-restore proof, then independent principal/role inventory. Existing read-only workflows can supplement evidence but cannot establish those facts alone. Redact secrets, connection strings, account IDs, and sensitive broker records from logs and artifacts.
