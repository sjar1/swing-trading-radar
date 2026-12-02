# Intraday backup — final operator decision (2026-12-02)

## Current boundary

The production backup candidate is inert in `docs/intraday-encrypted-production-backup.ACTIVATION-CANDIDATE.yml`. It is not a runnable workflow. No production-data artifact retention, scheduled export, schema migration, or Alpaca order is authorized by this document.

## Verified scope and limitations

- User-reported success: synthetic encrypted cross-runner recovery, authentication and manifest negative tests, inert candidate static gates, synthetic key-rotation rehearsal.
- Earlier restricted-reader production export and ephemeral PostgreSQL restore were reported successful; this did not retain production backup artifacts.
- Production encrypted artifact upload and independent recovery from that retained artifact have **not** been exercised.
- A scoped PostgreSQL dump of `intraday_paper` is not a complete Supabase project recovery. It excludes auth, storage, project configuration, other schemas and any absent runtime tables.
- User has confirmed they can locate the encryption key in their password manager, **not** that it has been independently tested against a retained artifact.
- The inert candidate's first-runner manifest is derived from the restored archive, not from a separate concurrent live-source snapshot. It checks internal archive integrity, not completeness of all source writes.

## Proposed low-input first production rehearsal — requires separate approval

1. Review environment protections and artifact access; retain manual trigger only and keep `INTRADAY_PAPER_ORDERS=0`.
2. Pin reviewed third-party GitHub actions to immutable SHAs before activating.
3. On explicit approval, install a **manual-only** production workflow with 7-day GitHub artifact retention. Use only the dedicated SELECT-only reader, verified TLS, `intraday_paper` schema, a 64 MiB archive limit, and AES-256-GCM encryption before upload.
4. Run **one** manual end-to-end workflow: encrypted production artifact upload, download on a separate runner, authenticated decryption, disposable PostgreSQL restore, manifest counts/sequence/schema comparison. Report pass/fail without printing row values, key or database URL.
5. Only after success, decide whether to enable a recurring cadence. No schedule is implied or authorized by approving the one-time rehearsal.

## Proposed operational defaults (not yet approved)

- Artifact retention: 7 days.
- First test: one manual run, no recurrence.
- Scope: `intraday_paper` only; disaster recovery of the entire Supabase project is out of scope.
- RPO/RTO: **undetermined** until an operational backup frequency and restore procedure are approved and measured.
- The password-manager key must remain recoverable for as long as any encrypted artifact is retained. Key rotation does not re-encrypt old artifacts automatically.
- Do not enable any Alpaca orders or apply migrations as part of backup activation.

## Approval question

**Do you authorize enabling one manual-only production backup rehearsal that retains AES-256-GCM-encrypted `intraday_paper` data as a private GitHub Actions artifact for 7 days and tests download and disposable restore?** This is authorization to prepare and run the first test only, not recurring backup schedules, schema changes, or trades.

A yes is required before moving the candidate to an active workflow. The assistant should complete remaining safe code/configuration work before requesting the single manual run.
