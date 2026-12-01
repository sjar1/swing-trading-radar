-- DISPOSABLE ONLY: demonstrate why owner and BYPASSRLS identities are unsafe.
BEGIN;
CREATE ROLE intraday_test_bypass NOLOGIN BYPASSRLS;
CREATE ROLE intraday_test_unprivileged NOLOGIN;
GRANT USAGE ON SCHEMA intraday_paper TO intraday_test_bypass,intraday_test_unprivileged;
GRANT SELECT ON intraday_paper.broker_fills TO intraday_test_bypass,intraday_test_unprivileged;
COMMIT;
