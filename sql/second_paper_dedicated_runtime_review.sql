-- REVIEW ONLY: dedicated SECOND PAPER database. Do not execute without approval.
-- Run as existing database owner/migration role after verified restorable backup.
-- Runtime role password must be configured separately via secret manager; never here.
BEGIN;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='intraday_paper_runtime') THEN
    CREATE ROLE intraday_paper_runtime LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOINHERIT;
  END IF;
END $$;
ALTER ROLE intraday_paper_runtime NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOINHERIT;
REVOKE ALL ON SCHEMA intraday_paper FROM PUBLIC;
GRANT USAGE ON SCHEMA intraday_paper TO intraday_paper_runtime;
REVOKE ALL ON ALL TABLES IN SCHEMA intraday_paper FROM intraday_paper_runtime;
GRANT SELECT,INSERT,UPDATE ON intraday_paper.sessions, intraday_paper.order_intents TO intraday_paper_runtime;
GRANT SELECT,INSERT ON intraday_paper.order_events,intraday_paper.equity_samples TO intraday_paper_runtime;
-- No DELETE or DDL privileges. Existing admin ownership is unchanged.
-- Dedicated DB only: the sole runtime role may see the dedicated ledger rows.
-- Never use this policy on a database shared with other trading accounts.
ALTER TABLE intraday_paper.sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE intraday_paper.order_intents ENABLE ROW LEVEL SECURITY;
ALTER TABLE intraday_paper.order_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE intraday_paper.equity_samples ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS second_paper_runtime ON intraday_paper.sessions;
DROP POLICY IF EXISTS second_paper_runtime ON intraday_paper.order_intents;
DROP POLICY IF EXISTS second_paper_runtime ON intraday_paper.order_events;
DROP POLICY IF EXISTS second_paper_runtime ON intraday_paper.equity_samples;
CREATE POLICY second_paper_runtime ON intraday_paper.sessions TO intraday_paper_runtime
  USING (true) WITH CHECK (true);
CREATE POLICY second_paper_runtime ON intraday_paper.order_intents TO intraday_paper_runtime
  USING (true) WITH CHECK (true);
CREATE POLICY second_paper_runtime ON intraday_paper.order_events TO intraday_paper_runtime
  USING (true) WITH CHECK (true);
CREATE POLICY second_paper_runtime ON intraday_paper.equity_samples TO intraday_paper_runtime
  USING (true) WITH CHECK (true);
COMMIT;
