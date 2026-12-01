-- Disposable PostgreSQL only. No production migrations.
CREATE SCHEMA intraday_paper AUTHORIZATION postgres;
CREATE ROLE intraday_runtime LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOINHERIT PASSWORD 'disposable-test-only';
CREATE ROLE intraday_other LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOINHERIT PASSWORD 'disposable-test-only';
CREATE TABLE intraday_paper.order_intents (
  client_order_id text PRIMARY KEY, account_id text NOT NULL,
  symbol text NOT NULL, state text NOT NULL
);
CREATE TABLE intraday_paper.order_events (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  client_order_id text NOT NULL REFERENCES intraday_paper.order_intents(client_order_id),
  account_id text NOT NULL, broker_status text NOT NULL
);
CREATE INDEX ON intraday_paper.order_intents(account_id);
CREATE INDEX ON intraday_paper.order_events(account_id);
ALTER TABLE intraday_paper.order_intents ENABLE ROW LEVEL SECURITY;
ALTER TABLE intraday_paper.order_intents FORCE ROW LEVEL SECURITY;
ALTER TABLE intraday_paper.order_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE intraday_paper.order_events FORCE ROW LEVEL SECURITY;
REVOKE ALL ON SCHEMA intraday_paper FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA intraday_paper FROM PUBLIC;
GRANT USAGE ON SCHEMA intraday_paper TO intraday_runtime, intraday_other;
GRANT SELECT, INSERT ON intraday_paper.order_intents, intraday_paper.order_events TO intraday_runtime, intraday_other;
GRANT USAGE ON SEQUENCE intraday_paper.order_events_id_seq TO intraday_runtime, intraday_other;
-- Test-only identities are tied to CURRENT_USER, never a client-supplied setting.
CREATE POLICY intents_isolated ON intraday_paper.order_intents
  FOR ALL TO intraday_runtime, intraday_other
  USING (account_id = current_user) WITH CHECK (account_id = current_user);
CREATE POLICY events_isolated ON intraday_paper.order_events
  FOR ALL TO intraday_runtime, intraday_other
  USING (account_id = current_user AND EXISTS (
    SELECT 1 FROM intraday_paper.order_intents i
    WHERE i.client_order_id = order_events.client_order_id
      AND i.account_id = current_user
  )) WITH CHECK (account_id = current_user AND EXISTS (
    SELECT 1 FROM intraday_paper.order_intents i
    WHERE i.client_order_id = order_events.client_order_id
      AND i.account_id = current_user
  ));
