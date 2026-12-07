-- DISPOSABLE POSTGRES ONLY: security rehearsal. Never run on Supabase.
-- Requires the heartbeat table created by intraday_heartbeat_ledger_disposable.sql.
CREATE ROLE intraday_heartbeat_reader NOLOGIN;
CREATE ROLE intraday_heartbeat_writer NOLOGIN;
REVOKE ALL ON intraday_paper.reconciliation_heartbeats FROM PUBLIC;
REVOKE ALL ON SCHEMA intraday_paper FROM PUBLIC;
GRANT USAGE ON SCHEMA intraday_paper TO intraday_heartbeat_reader, intraday_heartbeat_writer;
GRANT SELECT ON intraday_paper.reconciliation_heartbeats TO intraday_heartbeat_reader;
GRANT INSERT ON intraday_paper.reconciliation_heartbeats TO intraday_heartbeat_writer;
GRANT USAGE ON SEQUENCE intraday_paper.reconciliation_heartbeats_id_seq TO intraday_heartbeat_writer;
ALTER TABLE intraday_paper.reconciliation_heartbeats ENABLE ROW LEVEL SECURITY;
ALTER TABLE intraday_paper.reconciliation_heartbeats FORCE ROW LEVEL SECURITY;
CREATE POLICY heartbeat_reader_select ON intraday_paper.reconciliation_heartbeats
    FOR SELECT TO intraday_heartbeat_reader USING (true);
CREATE POLICY heartbeat_writer_insert ON intraday_paper.reconciliation_heartbeats
    FOR INSERT TO intraday_heartbeat_writer WITH CHECK (
        source='independent_reconciliation' AND healthy=false
    );
