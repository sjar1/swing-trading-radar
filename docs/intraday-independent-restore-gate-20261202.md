# Independent encrypted restore gate — 2026-12-02

## Implemented

Added manual-only `.github/workflows/intraday-synthetic-cross-runner-encrypted-pg-restore.yml` in commit `b65a9015f684b926415783d905a5e622d8931168`.

The workflow uses two distinct GitHub-hosted jobs/runners: the first generates a synthetic PostgreSQL 18 schema containing four tables, two identity sequences and sample rows; creates a custom-format `pg_dump`; encrypts using the existing AES-256-GCM envelope and `intraday-backup` environment key; uploads **synthetic-only** encrypted bytes with one-day retention. The second downloads the artifact, decrypts/authenticates using the environment key, restores to a separate disposable PostgreSQL 18 service, and checks the four table counts and four expected indexes.

This workflow does not contact production, upload production records, enable a schedule, change database permissions, or place Alpaca orders. **New workflow has not been executed or verified yet.**

## Next operator action

Run manually: https://github.com/sjar1/swing-trading-radar/actions/workflows/intraday-synthetic-cross-runner-encrypted-pg-restore.yml

If it fails, inspect the GitHub Actions run logs and fix without weakening security controls. If it passes, review the activation candidate's production data retention gate separately. A synthetic success is not production disaster-recovery certification.

## Still outstanding before production activation

- Explicit permission to upload and retain encrypted **production** data in GitHub artifacts.
- Reviewed immutable SHA pins for actions and dependency integrity.
- Independent recovery of the encryption key from the password manager; avoid key disclosure in logs or chat.
- A production-artifact independent restore, after separately authorized retention, with table/sequence/constraint/index verification.
- Backup size guard, snapshot consistency, GitHub artifact permissions/retention, and agreed RPO/RTO.
- No changes to trading or production migrations.
