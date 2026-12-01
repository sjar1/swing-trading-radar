# Safe PR #4 integration reconciliation checklist

Observed main-only differences on 2026-12-01: `.github/workflows/intraday-safe-port-ci.yml` and generated `docs/data/alpaca_paper.json`, `docs/data/intraday.json`, `docs/data/intraday_signals.json`, `docs/data/trading_activity.json`.

Resolve on the **integration branch**, not main. Merge current main into the integration branch using a normal two-parent merge. For the conflicting workflow preserve the expanded integration CI while inspecting main's latest security changes. For the four generated data JSON files retain main's current values (do not replace with stale integration data). Run offline and PostgreSQL CI after merge; leave PR draft until reviewed.

The staged `.github/workflows/alpaca-paper-identity-probe.yml` is not a green light to run. It requires a GitHub environment named `alpaca-paper-identity-probe` with required reviewers and restricted branch access. Store PAPER-only `APCA_API_KEY_ID`, `APCA_API_SECRET_KEY`, and `ALPACA_PAPER_EXPECTED_ACCOUNT_ID` as environment secrets, and manually approve the one-GET identity check only after reviewing permissions. No broker secrets should be passed to general integration CI.

If this workflow is not visible under Actions, GitHub may require the workflow file to exist on the default branch before manual dispatch is offered. Do not copy or merge it to main solely to make it runnable without review.

Never force push, auto-merge PR #4, migrate Supabase, or enable paper orders as part of this process.
