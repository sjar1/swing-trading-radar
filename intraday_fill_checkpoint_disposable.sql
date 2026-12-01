-- DISPOSABLE TEST ONLY. No production migration authorized.
CREATE SCHEMA IF NOT EXISTS intraday_paper;
CREATE TABLE IF NOT EXISTS intraday_paper.fill_checkpoint_disposable (
 account_id text PRIMARY KEY CHECK(length(trim(account_id))>0),
 sequence bigint NOT NULL CHECK(sequence>=0),
 fill_count bigint NOT NULL CHECK(fill_count>=0),
 updated_at timestamptz NOT NULL DEFAULT now()
);

-- Immutable per-sequence receipts; only disposable databases.
CREATE TABLE IF NOT EXISTS intraday_paper.fill_checkpoint_receipts_disposable (
 account_id text NOT NULL CHECK(length(trim(account_id))>0),
 sequence bigint NOT NULL CHECK(sequence>=1),
 batch_digest text NOT NULL CHECK(batch_digest ~ '^[0-9a-f]{64}$'),
 PRIMARY KEY(account_id,sequence)
);
