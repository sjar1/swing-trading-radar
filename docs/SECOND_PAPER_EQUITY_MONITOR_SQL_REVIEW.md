# Additional runtime SQL audit — equity monitor and read-only execution gates

Source inspected: `feature/intraday-momentum-paper-engine`, 2026-12-01.

## Equity monitor (`intraday_equity_monitor.py`)
`record()` runs in a database transaction:
1. `SELECT prior_close_equity,peak_equity,last_equity,drawdown,trading_blocked,revision FROM intraday_paper.sessions WHERE session_date=%s FOR UPDATE`: SELECT + UPDATE permission on sessions.
2. `SELECT max(sampled_at) FROM intraday_paper.equity_samples WHERE session_date=%s`: SELECT on equity_samples.
3. `INSERT INTO intraday_paper.equity_samples (session_date,sampled_at,equity)`: INSERT on equity_samples + USAGE on identity sequence.
4. `UPDATE intraday_paper.sessions SET peak_equity=...,last_equity=...,drawdown=...,trading_blocked=...,revision=...,updated_at=now()`: UPDATE on sessions.

The equity monitor is **write-capable** to the shared Supabase database despite not submitting broker orders. Its `transition()` maintains a sticky blocked state once triggered, but this review is not a full risk-model certification.

## Execution adapter (`intraday_execution_adapter.py`)
The inspected DB access uses `SET TRANSACTION READ ONLY`, SELECT of session state and client order IDs. Broker calls at these inspected sites request account, calendar, clock, positions, and order history. It is not evidence that every imported dependency is harmless.

## Durable fill reconciliation (`intraday_durable_fill_reconciliation.py`)
Uses a read-only transaction and selects `client_order_id,symbol,broker_order_id` from `intraday_paper.order_intents`.

## Gate
The previously passed **17 disposable tests** do not exercise the equity-monitor transaction. Extend the disposable suite with positive equity state update, monotonic revision, stale sample rejection, and denied cross-schema/DELETE operations. Do not use production secrets for these tests.

Shared Supabase migration, restore verification, original swing workflow review, and any second-account order activation remain separately gated.
