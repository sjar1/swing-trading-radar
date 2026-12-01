# Intraday durable reservation and broker-ack SQL review

Inspected source on `feature/intraday-momentum-paper-engine` on 2026-12-01.

## `intraday_durable_intent_reservation.reserve`
- `SELECT trading_blocked FROM intraday_paper.sessions WHERE session_date=%s FOR UPDATE`: needs **SELECT and UPDATE** on `sessions` (row lock permission).
- `SELECT COUNT(*) FROM intraday_paper.order_intents WHERE session_date=%s`: needs **SELECT** on `order_intents`.
- `INSERT INTO intraday_paper.order_intents (client_order_id,session_date,symbol,strategy,reserved_risk,state)`: needs **INSERT** on `order_intents`.
- Refuses reservation if session is absent or unblocked, or if any intent exists; returns `submission_allowed=False`. **Database-write-capable**, not broker-order-capable.

## `intraday_durable_broker_ack.persist`
- `SELECT broker_order_id,state FROM intraday_paper.order_intents ... FOR UPDATE`: needs **SELECT and UPDATE** on `order_intents`.
- `SELECT broker_order_id,broker_status FROM intraday_paper.order_events ... FOR UPDATE`: needs **SELECT and UPDATE** on `order_events` (even though this function never updates event rows).
- `UPDATE intraday_paper.order_intents SET broker_order_id=...,updated_at=now()`: needs **UPDATE** on `order_intents`.
- `INSERT INTO intraday_paper.order_events (...)`: needs **INSERT** on `order_events` and **USAGE** on `order_events_id_seq`.
- No broker submission is performed by this module; an observed acknowledgment is persisted.

## Important permission-design correction
Earlier review-only draft grants `SELECT,INSERT` on `order_events` but this module's `SELECT ... FOR UPDATE` also requires **UPDATE**. A separate ack writer role may be preferable to granting this capability to the read-only preflight role. Do **not** apply the earlier illustrative SQL to production.

## Remaining work
Check all other write-capable execution/recovery modules, foreign-key/RLS requirements, and run disposable positive/negative tests. Production schema and original swing account must remain untouched. Second-account broker orders remain disabled.
