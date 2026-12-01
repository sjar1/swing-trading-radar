-- DISPOSABLE ONLY: role-bound identity, not caller-supplied account_id.
BEGIN;
CREATE ROLE intraday_identity_a NOLOGIN NOSUPERUSER NOBYPASSRLS NOINHERIT;
CREATE ROLE intraday_identity_b NOLOGIN NOSUPERUSER NOBYPASSRLS NOINHERIT;
REVOKE ALL ON SCHEMA intraday_paper FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA intraday_paper FROM PUBLIC;
GRANT USAGE ON SCHEMA intraday_paper TO intraday_identity_a,intraday_identity_b;
GRANT SELECT,INSERT,UPDATE ON intraday_paper.broker_fills TO intraday_identity_a,intraday_identity_b;
GRANT SELECT,INSERT,UPDATE ON intraday_paper.fill_checkpoint TO intraday_identity_a,intraday_identity_b;
ALTER TABLE intraday_paper.broker_fills ENABLE ROW LEVEL SECURITY;
ALTER TABLE intraday_paper.broker_fills FORCE ROW LEVEL SECURITY;
ALTER TABLE intraday_paper.fill_checkpoint ENABLE ROW LEVEL SECURITY;
ALTER TABLE intraday_paper.fill_checkpoint FORCE ROW LEVEL SECURITY;
CREATE POLICY identity_a_fills ON intraday_paper.broker_fills TO intraday_identity_a
 USING(account_id='account_a') WITH CHECK(account_id='account_a');
CREATE POLICY identity_b_fills ON intraday_paper.broker_fills TO intraday_identity_b
 USING(account_id='account_b') WITH CHECK(account_id='account_b');
CREATE POLICY identity_a_checkpoint ON intraday_paper.fill_checkpoint TO intraday_identity_a
 USING(account_id='account_a') WITH CHECK(account_id='account_a');
CREATE POLICY identity_b_checkpoint ON intraday_paper.fill_checkpoint TO intraday_identity_b
 USING(account_id='account_b') WITH CHECK(account_id='account_b');
COMMIT;
