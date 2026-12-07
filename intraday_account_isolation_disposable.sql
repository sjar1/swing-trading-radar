-- DISPOSABLE ONLY. Two fixed test accounts; not a production RLS design.
-- Never run against production Supabase.
BEGIN;
CREATE ROLE intraday_test_account_a NOLOGIN;
CREATE ROLE intraday_test_account_b NOLOGIN;
REVOKE ALL ON SCHEMA intraday_paper FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA intraday_paper FROM PUBLIC;
GRANT USAGE ON SCHEMA intraday_paper TO intraday_test_account_a,intraday_test_account_b;
GRANT SELECT,INSERT,UPDATE,DELETE ON intraday_paper.broker_fills TO intraday_test_account_a,intraday_test_account_b;
GRANT SELECT,INSERT,UPDATE,DELETE ON intraday_paper.fill_checkpoint TO intraday_test_account_a,intraday_test_account_b;
ALTER TABLE intraday_paper.broker_fills ENABLE ROW LEVEL SECURITY;
ALTER TABLE intraday_paper.broker_fills FORCE ROW LEVEL SECURITY;
ALTER TABLE intraday_paper.fill_checkpoint ENABLE ROW LEVEL SECURITY;
ALTER TABLE intraday_paper.fill_checkpoint FORCE ROW LEVEL SECURITY;
CREATE POLICY fills_a ON intraday_paper.broker_fills TO intraday_test_account_a
 USING (account_id='account_a') WITH CHECK (account_id='account_a');
CREATE POLICY fills_b ON intraday_paper.broker_fills TO intraday_test_account_b
 USING (account_id='account_b') WITH CHECK (account_id='account_b');
CREATE POLICY checkpoints_a ON intraday_paper.fill_checkpoint TO intraday_test_account_a
 USING (account_id='account_a') WITH CHECK (account_id='account_a');
CREATE POLICY checkpoints_b ON intraday_paper.fill_checkpoint TO intraday_test_account_b
 USING (account_id='account_b') WITH CHECK (account_id='account_b');
COMMIT;
