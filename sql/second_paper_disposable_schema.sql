-- Disposable approximation of observed second PAPER DDL; no production credentials.
CREATE SCHEMA intraday_paper;
CREATE TABLE intraday_paper.sessions(
 session_date date PRIMARY KEY, prior_close_equity numeric(18,4) NOT NULL CHECK(prior_close_equity>0),
 peak_equity numeric(18,4) NOT NULL CHECK(peak_equity>0),
 last_equity numeric(18,4) NOT NULL CHECK(last_equity>0),
 drawdown numeric(18,4) NOT NULL CHECK(drawdown>=0),
 trading_blocked boolean NOT NULL, revision bigint NOT NULL CHECK(revision>=0),
 updated_at timestamptz NOT NULL DEFAULT now());
CREATE TABLE intraday_paper.order_intents(
 client_order_id text PRIMARY KEY CHECK(client_order_id ~ '^intraday-[A-Za-z0-9-]+$'),
 session_date date NOT NULL REFERENCES intraday_paper.sessions(session_date),
 symbol text NOT NULL CHECK(symbol ~ '^[A-Z]{1,8}$'),
 strategy text NOT NULL CHECK(strategy IN ('opening_range_breakout','vwap_reclaim')),
 reserved_risk numeric(18,4) NOT NULL CHECK(reserved_risk>0 AND reserved_risk<=25),
 state text NOT NULL DEFAULT 'reserved' CHECK(state IN ('reserved','submitted','accepted','partially_filled','filled','canceled','rejected','expired','closed','unknown')),
 broker_order_id text UNIQUE,created_at timestamptz NOT NULL DEFAULT now(),
 updated_at timestamptz NOT NULL DEFAULT now(),version bigint NOT NULL DEFAULT 0 CHECK(version>=0));
CREATE INDEX order_intents_session_idx ON intraday_paper.order_intents(session_date);
CREATE TABLE intraday_paper.order_events(
 id bigint PRIMARY KEY, client_order_id text NOT NULL REFERENCES intraday_paper.order_intents(client_order_id),
 broker_order_id text,broker_status text NOT NULL,event_at timestamptz NOT NULL,
 observed_at timestamptz NOT NULL DEFAULT now(),payload jsonb NOT NULL DEFAULT '{}'::jsonb,
 UNIQUE(client_order_id,broker_order_id,broker_status,event_at));
CREATE TABLE intraday_paper.equity_samples(
 id bigint PRIMARY KEY,session_date date NOT NULL REFERENCES intraday_paper.sessions(session_date),
 sampled_at timestamptz NOT NULL,equity numeric(18,4) NOT NULL CHECK(equity>0),
 UNIQUE(session_date,sampled_at));
ALTER TABLE intraday_paper.sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE intraday_paper.order_intents ENABLE ROW LEVEL SECURITY;
ALTER TABLE intraday_paper.order_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE intraday_paper.equity_samples ENABLE ROW LEVEL SECURITY;
