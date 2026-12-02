# Production encrypted backup activation gate — 2026-12-02

## Prepared
- Inert candidate: `docs/intraday-encrypted-production-backup.ACTIVATION-CANDIDATE.yml` (NOT under `.github/workflows`).
- Source: existing read-only `intraday_audit_reader` URL with verify-full TLS, trusted CA and explicit endpoint allowlist.
- Exports four `intraday_paper` tables plus both sequences using `pg_dump --enable-row-security`.
- Restores to disposable PostgreSQL and compares four table counts and two sequence states.
- Encrypts with AES-256-GCM, authenticates/decrypts locally, verifies archive, proposes 7-day encrypted-artifact retention.
- No production artifact has been uploaded by this preparation; no scheduled backup, database migration, or Alpaca order enabled.

## IMPORTANT: This candidate is not production-ready or authorized to run
Before activation, **must**:
1. Implement a **second independent restore job** that downloads the retained encrypted artifact, authenticates/decrypts it using the password-manager-backed key, restores to disposable PostgreSQL, and verifies table inventory, constraints, indexes, counts and sequence state. Current candidate verifies before upload only.
2. Pin GitHub Actions to reviewed immutable SHAs and review dependencies.
3. Review GitHub environment protections, allowed branches, artifact access, retention cap, and key-custody independent recovery drill.
4. Validate data size against encryption helper's 64 MiB input limit and implement a fail-closed capacity check.
5. Resolve snapshot-consistency concern: source aggregate counts and pg_dump are separate snapshots; concurrent source writes may cause false count-parity failures. Design one consistent source snapshot or explicitly handle mismatches.
6. Run tests for wrong key, corrupt/truncated artifacts, download failure, insufficient permissions, and restore errors without leaking secrets.
7. Agree backup schedule, recovery point and time objectives, retention period, and whether off-GitHub encrypted copies are required.
8. Obtain **separate explicit owner authorization** to upload and retain encrypted production rows before moving this candidate into active Actions workflows.

## Existing milestone
The user reported SUCCESS on the manual restricted-reader disposable restore with both sequence states after commit `34a99c3d5321c800e13108e5bb6665ea3fd97a4c`. Exact run link was not provided in this exchange.

**Decision: NO-GO for production upload or scheduling.**
