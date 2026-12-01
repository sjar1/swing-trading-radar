# Feature bootstrap SQL / disposable schema compatibility blocker

Source comparison on 2026-12-01:
- `feature/intraday-momentum-paper-engine:intraday_session_bootstrap.py` inserts a blocked session **without** `revision`.
- `integration/intraday-safe-port-20261201:sql/second_paper_disposable_schema.sql` declares `sessions.revision bigint NOT NULL CHECK(revision>=0)` with **no default**.
- Thus the exact bootstrap INSERT will fail with NOT NULL violation on the disposable schema. Whether production schema has the same missing default must be verified read-only. Do not patch production blindly.
- The corrected *test-only* insert explicitly includes `revision=0`; this is not a change to the feature branch or production.
- Disposable role checks cover SELECT on sessions/intents, advisory locks, INSERT on sessions/equity_samples, negative cross-schema and DELETE/CREATE tests.
- Foreign-key checks or RLS may require additional grants when implementing complete execution; these tests cover only two inspected feature paths.
- No orders, Supabase production connections or production DDL.

**Blocker:** resolve source/DDL revision compatibility and independently restored shared Supabase clone before approving any migration or blocked session bootstrap.
