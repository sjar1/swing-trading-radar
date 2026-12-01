# Shared Supabase least-privilege runtime proposal — REVIEW ONLY

## Evidence (2026-12-01)
- Read-only effective-privilege audit [run 46738421145](https://github.com/sjar1/swing-trading-radar/actions/runs/46738421145): `postgres` has full effective access to all four `intraday_paper` tables and two sequences and `BYPASSRLS=true`.
- `anon`, `authenticated`, and `service_role` have no effective `USAGE` on `intraday_paper` and no table or sequence privileges there.
- No `intraday_paper_runtime` role exists. The `postgres` role has a membership in `intraday_audit_reader` with inheritance and SET ROLE disabled; this is not proof that role can access intraday data.
- No custom default ACL entries were returned. Four intraday tables are owned by `postgres`, RLS enabled, FORCE RLS disabled, and no policies exist.

## Proposed runtime boundaries (not approved)
1. A new, non-owner `LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOINHERIT` runtime role, with a distinct secret, and no memberships in privileged roles.
2. Only `USAGE` on `intraday_paper`; never `CREATE`. No access to `auth`, `storage`, `vault`, or any original swing objects.
3. Explicit `SELECT` and minimal write grants on each intraday table, and `USAGE` on only the two intraday ID sequences. No `DELETE`, `TRUNCATE`, `REFERENCES`, `TRIGGER`, or schema DDL.
4. RLS policies restricted to the new runtime role and intraday tables; `USING(true)` by itself is not tenant isolation, so negative access tests and broker identity enforcement remain essential.
5. Inventory exact SQL statements used by each intraday code path before finalizing INSERT/UPDATE permissions. A read-only report role should be separate from a write-capable execution role if needed.
6. Avoid modifying existing `postgres`, `service_role`, `anon`, `authenticated`, and `intraday_audit_reader` grants/ownership; no global or PUBLIC revokes that could disrupt the original account.

## Mandatory gates
- Prove an independently restored copy of the **shared** Supabase database, including any original-account state.
- On the clone, test actual role boundaries, required runtime SQL, sequences, migration rollback and no changes to original workflows.
- Verify second Alpaca PAPER account identity and ledger reconciliation.
- Obtain separate, exact approvals for production database migration and for any second-account PAPER order activation.

**Production DDL: NOT AUTHORIZED. Second-account PAPER orders: DISABLED.**
