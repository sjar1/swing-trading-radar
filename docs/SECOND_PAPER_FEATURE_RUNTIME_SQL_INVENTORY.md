# Verified feature-branch runtime SQL inventory (2026-12-01)

Inspected **actual source files** on `feature/intraday-momentum-paper-engine` (not present on integration branch): `intraday_guarded_blocked_bootstrap.py`, `intraday_manual_preflight.py`, `intraday_session_bootstrap.py`, `intraday_pilot_preflight.py`.

## Direct SQL evidence
| Code path | SQL operation | Object | Minimal privileges |
|---|---|---|---|
| `intraday_session_bootstrap.insert_session` | `SELECT pg_advisory_xact_lock(461919, date)` | advisory lock | no intraday table privilege |
| same | `SELECT 1 ... WHERE session_date=%s` | `intraday_paper.sessions` | SELECT |
| same | `INSERT ... (session_date,prior_close_equity,peak_equity,last_equity,drawdown,trading_blocked)` | `intraday_paper.sessions` | INSERT |
| same | `INSERT ... (session_date,sampled_at,equity)` | `intraday_paper.equity_samples` | INSERT and USAGE on `equity_samples_id_seq` |
| `intraday_pilot_preflight.main` | `SET TRANSACTION READ ONLY`; `SELECT prior_close_equity,peak_equity,last_equity,drawdown,trading_blocked,revision ...` | `intraday_paper.sessions` | SELECT |
| same | `SELECT client_order_id ... WHERE session_date=%s` | `intraday_paper.order_intents` | SELECT |

Both wrappers verify separate original and intraday PAPER identities using broker GET requests. `intraday_manual_preflight` calls the read-only `intraday_pilot_preflight.main`; `intraday_guarded_blocked_bootstrap` calls the **write-capable** `intraday_session_bootstrap.main`.

## Findings
- The bootstrap is intentionally **database write-capable** despite `INTRADAY_PAPER_ORDERS=0`. Do not execute it on shared production without explicit scoped approval.
- These two paths need `SELECT/INSERT` on sessions, `INSERT` on equity_samples, `SELECT` on order_intents; **neither needs DELETE, TRUNCATE, schema CREATE or sequence UPDATE**.
- These paths do not establish the complete permissions needed by the execution adapter, order-event ingestion, heartbeat or recovery modules. **Do not use this partial inventory to finalize production grants.**
- Production still uses `postgres` with BYPASSRLS and no `intraday_paper_runtime` role. A dedicated runtime connection is not yet installed.
- Static source review does not prove that the second-account broker API wrapper is GET-only for all imported modules, though the inspected call sites use GET paths.
- Backups and independently restored shared database remain unverified.

## Next safe gate
Create a disposable PostgreSQL permission matrix for the **inspected bootstrap and preflight SQL**, then separately inventory all write-capable engine modules before proposing production RLS/role migration. Preserve original swing workflows, keep second-account orders disabled, and require explicit approval for any production DDL or session writes.
