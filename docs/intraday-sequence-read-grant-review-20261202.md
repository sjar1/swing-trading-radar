# Sequence-state backup completion — approval plan (2026-12-02)

## Evidence and status
- User reports successful run of manual restricted-reader disposable restore after commit `5504a19ad08d27283683052d3cd73849bac1c2d7`. Run ID not supplied; treat as user-reported until logs are inspected.
- The test explicitly excludes sequence data, so its PASS is **four-table row-count parity only**.
- Read-only Supabase metadata inspection confirms exactly two `intraday_paper` sequences, both owned by `postgres`: `equity_samples_id_seq` owned by `equity_samples` and `order_events_id_seq` owned by `order_events`.
- `intraday_audit_reader` currently has neither SELECT nor USAGE on either sequence.
- Existing table SELECT policies remain scoped to `intraday_audit_reader`; the reader has no table INSERT/UPDATE/DELETE privileges.

## Proposed minimal production grant — NOT EXECUTED
To let `pg_dump` capture the current sequence state without enabling `nextval()` or sequence modification, grant **SELECT only** on these two sequences:

```sql
GRANT SELECT ON SEQUENCE
  intraday_paper.equity_samples_id_seq,
  intraday_paper.order_events_id_seq
TO intraday_audit_reader;
```

Do **not** grant USAGE or UPDATE, alter sequence ownership, disable RLS, or expand grants to PUBLIC. PostgreSQL sequence SELECT permits reading sequence state (including `currval` when session initialized and `last_value`), while `nextval` requires USAGE or UPDATE.

## After separate authorization
1. Apply only the two sequence SELECT grants; verify both SELECT=true and USAGE/UPDATE=false for the reader.
2. Remove the two `--exclude-table-data` options from the **manual-only** disposable restore workflow.
3. Rerun a verified-TLS, read-only `pg_dump --enable-row-security` and isolated disposable restore; verify table counts and sequence objects/state without leaking values in logs.
4. Confirm sequence state restored and inspect RLS, constraints, and schema fidelity; sequence state and row counts alone do not prove full platform recovery.
5. Keep production encrypted artifact upload, retention/scheduling, recovery-project writes, schema migrations, and Alpaca orders blocked pending separate authorizations.

## Security notes
- A sequence SELECT grant is a production privilege change, even if it is read-only.
- This does not permit the audit reader to insert rows or advance sequences.
- Backup data and sequence state are sensitive; never publish plaintext or unencrypted artifacts.
