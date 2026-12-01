-- OFFLINE REVIEW ONLY. Execute solely on disposable PostgreSQL.
-- Production role and policy design is NOT approved.
BEGIN;
CREATE ROLE intraday_fill_writer NOLOGIN;
CREATE ROLE intraday_checkpoint_writer NOLOGIN;
CREATE ROLE intraday_auditor NOLOGIN;
REVOKE ALL ON SCHEMA intraday_paper FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA intraday_paper FROM PUBLIC;
GRANT USAGE ON SCHEMA intraday_paper TO intraday_fill_writer,intraday_checkpoint_writer,intraday_auditor;
GRANT INSERT ON intraday_paper.broker_fills TO intraday_fill_writer;
GRANT SELECT,INSERT,UPDATE ON intraday_paper.fill_checkpoint TO intraday_checkpoint_writer;
GRANT SELECT,INSERT ON intraday_paper.fill_checkpoint_receipts TO intraday_checkpoint_writer;
GRANT SELECT,INSERT,UPDATE ON intraday_paper.heartbeat_replay_watermarks TO intraday_checkpoint_writer;
GRANT SELECT ON ALL TABLES IN SCHEMA intraday_paper TO intraday_auditor;
-- RLS requires independently verified account-scoped identity/policy design.
-- Roles are NOLOGIN and receive no membership. Do not deploy to production.
COMMIT;
