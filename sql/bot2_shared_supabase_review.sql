-- Review draft for the shared Supabase project. No broker calls or credentials.
-- After approval, a database owner must seed the verified PAPER account ID and
-- provision the dedicated login separately. The role starts with NOLOGIN.
BEGIN;

CREATE ROLE bot2_paper_runtime NOLOGIN NOSUPERUSER NOBYPASSRLS
    NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION;
CREATE SCHEMA bot2_paper;
REVOKE ALL ON SCHEMA bot2_paper FROM PUBLIC, anon, authenticated, service_role;

CREATE TABLE bot2_paper.account_binding (
    singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
    account_id text NOT NULL UNIQUE CHECK (btrim(account_id) <> '')
);

CREATE TABLE bot2_paper.sessions (
    account_id text NOT NULL REFERENCES bot2_paper.account_binding (account_id),
    session_date date NOT NULL,
    prior_close_equity numeric(18,4) NOT NULL CHECK (prior_close_equity > 0),
    peak_equity numeric(18,4) NOT NULL CHECK (peak_equity > 0),
    last_equity numeric(18,4) NOT NULL CHECK (last_equity > 0),
    drawdown numeric(18,4) NOT NULL DEFAULT 0 CHECK (drawdown >= 0),
    trading_blocked boolean NOT NULL DEFAULT true,
    revision bigint NOT NULL DEFAULT 0 CHECK (revision >= 0),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (account_id, session_date)
);

CREATE TABLE bot2_paper.order_intents (
    account_id text NOT NULL,
    client_order_id text NOT NULL CHECK (client_order_id ~ '^intraday-[A-Za-z0-9-]+$'),
    session_date date NOT NULL,
    symbol text NOT NULL CHECK (symbol ~ '^[A-Z]{1,8}$'),
    strategy text NOT NULL CHECK (strategy IN ('opening_range_breakout', 'vwap_reclaim')),
    reserved_risk numeric(18,4) NOT NULL CHECK (reserved_risk > 0 AND reserved_risk <= 25),
    state text NOT NULL DEFAULT 'reserved' CHECK (state IN (
        'reserved', 'submitted', 'accepted', 'partially_filled', 'filled',
        'canceled', 'rejected', 'expired', 'closed', 'unknown'
    )),
    broker_order_id text,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    version bigint NOT NULL DEFAULT 0 CHECK (version >= 0),
    PRIMARY KEY (account_id, client_order_id),
    UNIQUE (account_id, broker_order_id),
    FOREIGN KEY (account_id, session_date)
        REFERENCES bot2_paper.sessions (account_id, session_date)
);

CREATE INDEX bot2_order_intents_session_idx
    ON bot2_paper.order_intents (account_id, session_date);

CREATE TABLE bot2_paper.order_events (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    account_id text NOT NULL,
    client_order_id text NOT NULL,
    broker_order_id text,
    broker_status text NOT NULL,
    event_at timestamptz NOT NULL,
    observed_at timestamptz NOT NULL DEFAULT now(),
    payload jsonb NOT NULL DEFAULT '{}'::jsonb,
    UNIQUE NULLS NOT DISTINCT (account_id, client_order_id, broker_order_id, broker_status, event_at),
    FOREIGN KEY (account_id, client_order_id)
        REFERENCES bot2_paper.order_intents (account_id, client_order_id)
);

CREATE TABLE bot2_paper.equity_samples (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    account_id text NOT NULL,
    session_date date NOT NULL,
    sampled_at timestamptz NOT NULL,
    equity numeric(18,4) NOT NULL CHECK (equity > 0),
    UNIQUE (account_id, session_date, sampled_at),
    FOREIGN KEY (account_id, session_date)
        REFERENCES bot2_paper.sessions (account_id, session_date)
);

REVOKE ALL ON ALL TABLES IN SCHEMA bot2_paper FROM PUBLIC, anon, authenticated, service_role;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA bot2_paper FROM PUBLIC, anon, authenticated, service_role;
GRANT USAGE ON SCHEMA bot2_paper TO bot2_paper_runtime;

DO $$
DECLARE
    ledger_table text;
BEGIN
    FOREACH ledger_table IN ARRAY ARRAY[
        'account_binding', 'sessions', 'order_intents', 'order_events', 'equity_samples'
    ] LOOP
        EXECUTE format('ALTER TABLE bot2_paper.%I ENABLE ROW LEVEL SECURITY', ledger_table);
        EXECUTE format('GRANT SELECT ON bot2_paper.%I TO bot2_paper_runtime', ledger_table);
        EXECUTE format(
            'CREATE POLICY bot2_runtime_read ON bot2_paper.%I FOR SELECT TO bot2_paper_runtime USING (true)',
            ledger_table
        );
    END LOOP;
END $$;

COMMIT;
