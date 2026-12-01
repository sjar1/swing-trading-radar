-- REVIEW-ONLY CANDIDATE. NEVER RUN AGAINST PRODUCTION WITHOUT SEPARATE APPROVAL.
-- Requires independent backup/PITR restore proof, owner approval and role review.
-- No destructive operations. Names intentionally differ from disposable objects.
BEGIN;
CREATE SCHEMA IF NOT EXISTS intraday_paper;
CREATE TABLE IF NOT EXISTS intraday_paper.broker_fills (
 account_id text NOT NULL CHECK(length(trim(account_id))>0),
 fill_id text NOT NULL CHECK(length(trim(fill_id))>0),
 order_id text NOT NULL CHECK(length(trim(order_id))>0),
 symbol text NOT NULL CHECK(length(trim(symbol))>0),
 side text NOT NULL CHECK(side IN ('buy','sell')),
 quantity numeric(24,8) NOT NULL CHECK(quantity>0),
 price numeric(24,8) NOT NULL CHECK(price>0),
 filled_at timestamptz NOT NULL,
 recorded_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(account_id,fill_id)
);
CREATE INDEX IF NOT EXISTS broker_fills_order_idx ON intraday_paper.broker_fills(account_id,order_id);
CREATE TABLE IF NOT EXISTS intraday_paper.fill_checkpoint (
 account_id text PRIMARY KEY CHECK(length(trim(account_id))>0),
 sequence bigint NOT NULL CHECK(sequence>=0),
 fill_count bigint NOT NULL CHECK(fill_count>=0),
 updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS intraday_paper.fill_checkpoint_receipts (
 account_id text NOT NULL CHECK(length(trim(account_id))>0),
 sequence bigint NOT NULL CHECK(sequence>=1),
 batch_digest text NOT NULL CHECK(batch_digest ~ '^[0-9a-f]{64}$'),
 PRIMARY KEY(account_id,sequence)
);
CREATE TABLE IF NOT EXISTS intraday_paper.heartbeat_replay_watermarks (
 producer_id text PRIMARY KEY CHECK(length(trim(producer_id))>0),
 last_sequence bigint NOT NULL CHECK(last_sequence>=0),
 updated_at timestamptz NOT NULL DEFAULT now()
);
-- No role grants here. Dedicated scoped roles must be separately designed,
-- verified for RLS/ownership, and approved before any production execution.
COMMIT;
