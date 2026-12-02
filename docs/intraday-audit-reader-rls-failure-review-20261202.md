# Audit-reader visibility failure — 2026-12-02

## Evidence
- GitHub Actions run: https://github.com/sjar1/swing-trading-radar/actions/runs/46891391626
- Credential configuration and URL validation: **passed**.
- Verified-TLS database query completed without authentication/SQL error.
- Audit reader role identity check passed.
- Visibility check failed: `sessions` and/or `equity_samples` returned zero visible rows.
- Production metadata verified read-only on 2026-12-02: all four `intraday_paper` tables have RLS enabled and **zero** policies; role has SELECT grants. Without a policy, a non-bypass reader cannot see rows.
- No production changes made, and no backup artifact or Alpaca orders were created.

## Interpretation
This failure is **an expected security boundary**, not a password or TLS failure. Do not rerun blindly. Do not grant BYPASSRLS, transfer ownership, disable RLS, or add an overly broad policy simply to make the check pass.

## Safest optional remediation (requires separate production-change authorization)
Review a **SELECT-only RLS policy restricted to the dedicated `intraday_audit_reader` PostgreSQL role** on only the four `intraday_paper` tables. Such a policy would intentionally grant that role visibility into all rows of those four tables, which is a material access-policy change and requires review of the role's other grants and its credential custody before execution. Leave write policies unchanged and prohibit unrelated roles from inheriting the audit reader.

Proposed SQL for review **only**; NOT executed:
```sql
CREATE POLICY intraday_audit_reader_select
ON intraday_paper.sessions
FOR SELECT TO intraday_audit_reader USING (true);
CREATE POLICY intraday_audit_reader_select
ON intraday_paper.equity_samples
FOR SELECT TO intraday_audit_reader USING (true);
CREATE POLICY intraday_audit_reader_select
ON intraday_paper.order_intents
FOR SELECT TO intraday_audit_reader USING (true);
CREATE POLICY intraday_audit_reader_select
ON intraday_paper.order_events
FOR SELECT TO intraday_audit_reader USING (true);
```

After explicit approval: verify role inheritance and existing grants, apply narrowly-scoped policies, rerun the manual identity/visibility workflow, compare source and reader counts, and document key rotation/restore requirements before any production encrypted backup is considered.

**Production backup uploads, migrations, and Alpaca orders remain blocked.**
