# Integration PR #4 conflict resolution plan

As of 2026-12-01, GitHub reports PR #4 `mergeable_state=dirty`. Branch comparison: integration is 62 commits ahead and 6 behind main (before the latest authenticated GET commits).

## Known conflict
Both `main` and the integration branch contain independently edited `.github/workflows/intraday-safe-port-ci.yml`. Main has the minimal early workflow; integration has the expanded disposable PostgreSQL and offline safety tests. Do **not** replace the integration workflow with the older main version.

## Safe resolution procedure (not executed)
1. Inspect the current `main` diff and changed-file list again, since both branches may advance.
2. In an isolated checkout of `integration/intraday-safe-port-20261201`, merge current `main` **into the integration branch**, never the reverse. Resolve only verified conflicts.
3. For `.github/workflows/intraday-safe-port-ci.yml`, preserve integration's expanded tests, `INTRADAY_PAPER_ORDERS: '0'`, no broker credentials, and disposable PostgreSQL service. Reconcile any newer main-side security changes individually.
4. Run the complete integration workflow and main regression workflows. Confirm PR becomes mergeable and inspect the final diff.
5. Keep PR #4 draft; request explicit human approval before merging into main.

No automated PR merge, production migration, credential configuration, or broker call is authorized by this document.

## Authenticated transport limitations
`intraday_alpaca_paper_authenticated_get.py` is an opt-in GET-only adapter. Its offline CI tests use a fake opener and **no secrets**. Alpaca credentials may have write privileges even though this module exposes only GET. Live connection and secrets must be separately approved; broker fills, full lifetime history, protective exits and backups remain unverified.
