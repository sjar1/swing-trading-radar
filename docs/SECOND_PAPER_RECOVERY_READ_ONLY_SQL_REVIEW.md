# Read-only recovery SQL and test boundary — 2026-12-01

Inspected source on `feature/intraday-momentum-paper-engine`.

- `intraday_atomic_recovery_snapshot.load_atomic_snapshot` uses `SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY` and a bounded LEFT JOIN of `intraday_paper.order_intents` to `intraday_paper.order_events`, ordered by client ID and event time/id. Requires SELECT on both tables, no database write grants.
- `intraday_durable_event_audit.load_order_event_rows` uses `SET TRANSACTION READ ONLY` and the same two-table LEFT JOIN, without row limit. Requires SELECT on both tables.
- Both readers are explicitly non-authorizing: their return values cannot clear restart, authorize trading, or prove broker history exhaustive.
- Previous 23 passing disposable tests cover bootstrap, durable reservation, broker acknowledgment, and equity-monitor SQL. They do **not** yet exercise these recovery JOIN queries.
- Next test: execute the exact recovery SELECT patterns under a read-only role in disposable PostgreSQL, including empty-event intent and multiple-event cases; verify denial of INSERT/UPDATE/DELETE and cross-schema reads. Keep separate from writer role.
- A full restore drill, production role separation, and source-to-workflow trace remain outstanding. No production changes or broker orders authorized.
