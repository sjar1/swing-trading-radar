# Shared Supabase / dual Alpaca PAPER workflow audit

## Source inspection (2026-12-01)
Reviewed `.github/workflows/intraday-watch.yml`, `alpaca_paper.py`, and `paper_trade.py` on integration branch.

### Confirmed
- `intraday-watch.yml` schedules a market scan and runs `intraday_execute.py`, then invokes `alpaca_paper.py` under `RADAR_INTRADAY=1` if `docs/data/intraday_signals.json` exists.
- It uses **original** `ALPACA_API_KEY` and `ALPACA_API_SECRET` secret names for all three stages, not `ALPACA_INTRADAY_API_KEY` and `ALPACA_INTRADAY_API_SECRET`. This workflow is NOT the second-account deployment.
- `alpaca_paper.py` targets `https://paper-api.alpaca.markets` and has trade-risk controls (10 max positions, 1% trade risk, 4% open risk), but can send PAPER orders when invoked.
- `paper_trade.py` is a local JSON-only simulated ledger, not a Supabase or broker connector.
- Read-only shared Supabase inventory run 46737074068 showed the `intraday_paper` schema, four tables, and privileged `postgres` connection. Disposable cross-schema tests run 46737422333 passed 7/7.

### Important limits
- Presence of an order-submission step is not evidence an order actually ran or filled.
- We have NOT established whether original swing trading uses the same Supabase database for its own persisted state; source paths inspected so far show JSON-based state and broker access. Do not invent swing database tables.
- Second-account orders remain disabled, but that flag does NOT necessarily disable the existing original `intraday-watch.yml` workflow. Do not represent the original workflow as disabled.
- No original swing workflow or broker credentials have been changed.

## Next read-only / offline gates
1. Enumerate all repository workflow and Python references to `DATABASE_URL`, `INTRADAY_DATABASE_URL`, `ALPACA_API_KEY`, `ALPACA_INTRADAY_API_KEY`, and write-capable broker calls. Publish file paths and secret **names only**.
2. Check which workflows are scheduled and which are manual. Flag original `intraday-watch.yml` as an independent original-account order path.
3. Inspect the second-account engine's DB operations and map SELECT/INSERT/UPDATE/sequence privileges for a future least-privilege runtime role.
4. Audit role grants, memberships and default privileges using read-only SQL. Do not apply dedicated-database migration SQL.
5. Verify shared Supabase backup and isolated restore before persistent DDL. Obtain explicit approval for exact migration; separately approve any second-account order activation.
