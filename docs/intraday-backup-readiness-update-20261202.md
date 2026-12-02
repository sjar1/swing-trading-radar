# Backup readiness update — 2026-12-02

## Verified vs reported evidence
- User reports **SUCCESS** on manual restricted-reader disposable restore after sequence-state comparison was added in commit `34a99c3d5321c800e13108e5bb6665ea3fd97a4c`. Exact run URL/log was not supplied in this exchange; do not claim independently verified CI PASS.
- Production sequence SELECT-only grants were applied and catalog-verified: both `equity_samples_id_seq` and `order_events_id_seq` are SELECT=true, USAGE=false, UPDATE=false for `intraday_audit_reader`.
- Earlier reader visibility and table RLS access were established; four SELECT-only table policies are in production.
- Workflow compares all four table counts and two sequence states after restoring a scoped `pg_dump` into a disposable PostgreSQL instance. No retained production backup artifact was produced.

## Current decision
**NO-GO for production encrypted artifact upload/retention or scheduled backup.**
This is now a promising scoped logical recovery rehearsal, not evidence of a durable recovery point, independent key recovery, full Supabase restoration, or production/recovery project parity.

## Prepared next stage
- Updated **inert** `docs/intraday-encrypted-backup-workflow.DRAFT.yml` to reference the established `INTRADAY_AUDIT_READER_DATABASE_URL` and `INTRADAY_SUPABASE_CA_PEM` secrets and `--enable-row-security`, with no sequence exclusions.
- **The inert draft is not runnable safely as-is.** Its `pg_dump` still needs the verified PG18 container, explicit CA mounting, endpoint allowlist and TLS validation, audited SHA-pinned actions, independent encrypted-artifact download/restore test, and strict fail-closed protections before deployment.
- Existing `scripts/intraday_backup_envelope.py` uses authenticated AES-256-GCM and a 64 MiB plaintext limit; validate capacity and retention requirements before activation.

## Outstanding approval/controls
1. Explicit authorization before any workflow uploads or retains encrypted **production** rows in GitHub artifacts.
2. Verify password-manager key can be independently recovered without exposing it in chat or logs; GitHub secret alone is insufficient.
3. Approve initial backup cadence, retention, and recovery objectives (RPO/RTO).
4. Review GitHub environment access controls and secret/branch restrictions.
5. Validate restore from an independently downloaded encrypted artifact on a separate disposable runner, including table rows, sequence states, constraints and indexes; this does not cover Auth/Storage/PITR.
6. Establish an off-GitHub encrypted copy if durable disaster recovery is required.
7. Production schema migrations, recovery-project writes, and Alpaca orders remain separately blocked.
