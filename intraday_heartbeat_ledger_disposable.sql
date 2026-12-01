-- DISPOSABLE TEST ONLY. Do not run against production Supabase.
-- This migration creates storage, not an independently verified heartbeat producer.
CREATE SCHEMA IF NOT EXISTS intraday_paper;
CREATE TABLE IF NOT EXISTS intraday_paper.reconciliation_heartbeats (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    observed_at timestamptz NOT NULL DEFAULT now(),
    source text NOT NULL CHECK (source IN ('independent_reconciliation')),
    healthy boolean NOT NULL,
    account_identity_verified boolean NOT NULL DEFAULT false,
    broker_snapshot_complete boolean NOT NULL DEFAULT false,
    durable_intents_verified boolean NOT NULL DEFAULT false,
    account_history_complete boolean NOT NULL DEFAULT false,
    position_attribution_certified boolean NOT NULL DEFAULT false,
    unmatched_fills integer NOT NULL CHECK (unmatched_fills >= 0),
    unattributed_positions integer NOT NULL CHECK (unattributed_positions >= 0),
    details text NOT NULL DEFAULT '' CHECK (length(details) <= 256),
    CONSTRAINT healthy_requires_full_evidence CHECK (
        NOT healthy OR (
            account_identity_verified AND broker_snapshot_complete
            AND durable_intents_verified AND account_history_complete
            AND position_attribution_certified AND unmatched_fills = 0
            AND unattributed_positions = 0
        )
    )
);
CREATE INDEX IF NOT EXISTS reconciliation_heartbeats_observed_idx
    ON intraday_paper.reconciliation_heartbeats (observed_at DESC);
