-- DISPOSABLE POSTGRES ONLY. Never apply to production.
CREATE SCHEMA IF NOT EXISTS intraday_paper;
CREATE TABLE IF NOT EXISTS intraday_paper.heartbeat_replay_watermarks (
 producer_id text PRIMARY KEY,
 last_sequence bigint NOT NULL CHECK(last_sequence >= 0),
 updated_at timestamptz NOT NULL DEFAULT now()
);
