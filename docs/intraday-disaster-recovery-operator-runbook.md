# Intraday encrypted logical backup: disaster recovery operator runbook

**Status: PREPARED / NOT PRODUCTION-ACTIVE.** Do not treat synthetic rehearsals as a production recovery point. No production export, production restore, schema migration or Alpaca order is authorized here.

## Scope and evidence
- Scope is only `intraday_paper` logical PostgreSQL schema and rows, not full Supabase Auth, Storage, global roles, grants, other schemas, or PITR.
- Verified synthetic end-to-end cross-runner restore: [GitHub Actions 46751383239](https://github.com/sjar1/swing-trading-radar/actions/runs/46751383239).
- Prior read-only real-source disposable restore: [GitHub Actions 46747341159](https://github.com/sjar1/swing-trading-radar/actions/runs/46747341159). No artifact was retained.
- Current production and reconstructed recovery are not fully equivalent; see `docs/intraday-schema-gap-review-20261201.md`.

## Pre-incident preparation
1. Keep the encryption key version and recovery instructions in the owner's password manager, protected by MFA and independently accessible recovery procedures. Do not store key or password-manager recovery codes in GitHub, chat or screenshots.
2. Confirm GitHub environment `intraday-backup` has correct secret and access restrictions. Confirm an independent password-manager retrieval drill has been performed; the current cross-runner test did **not** prove that.
3. Approve RPO/RTO, backup frequency, retention, and a second encrypted off-GitHub copy. GitHub Actions artifacts can expire or be deleted and are not immutable.
4. Validate a dedicated source reader and TLS hostname verification; resolve RLS visibility and privilege questions before real backup.
5. Establish owner and alternate operator, escalation channel, artifact manifest (non-sensitive), and recurring independent recovery test schedule.

## Incident response: do not restore to production automatically
1. **Freeze writes and trading** using separately approved operational controls. Do not enable PAPER orders or run migrations.
2. Determine incident scope, earliest trustworthy backup, last known-good timestamp, affected schema and required recovery point. Record run ID, artifact name, encryption key version, creation time and expiration. Avoid printing sensitive metadata.
3. Check whether the artifact still exists and has not expired. If missing, do not substitute a synthetic fixture; locate a separately retained encrypted copy or escalate to manual recovery.
4. Retrieve the correct versioned key from the password manager through an approved operator process. Never send it in chat, terminal history, logs or workflow inputs. If the key is missing or compromised, halt and escalate; ciphertext cannot be decrypted without the correct key.
5. Provision a **new disposable PostgreSQL** restore environment isolated from production and existing recovery. Confirm compatible `pg_restore` version, access restrictions, disk capacity, secure deletion, and restricted logs.
6. Download **only** the intended encrypted artifact into private storage. Authenticate/decrypt locally with `scripts/intraday_backup_envelope.py` using a safely supplied environment variable, with `umask 077`; reject tampered, truncated, wrong-key or unsupported envelopes. Never publish decrypted files or data.
7. Validate archive inventory with `pg_restore --list` and restore with `pg_restore --exit-on-error --no-owner --no-acl` to the disposable database only. These flags mean grants/ownership must be separately reviewed; do not claim full parity.
8. Validate expected table names, row counts (without publishing sensitive data), column definitions, indexes, constraints, defaults, RLS/FORCE RLS, policies and relevant role/grant requirements against an approved source inventory. Verify no unexpected extra schema objects.
9. Compare recovery timestamp with approved RPO and elapsed recovery duration with RTO. Mark **FAILED / PARTIAL** if artifact stale, data incomplete, schema drift unresolved, or privileged access unverified.
10. Destroy plaintext files and disposable environment; retain only non-sensitive evidence, restore status, and incident timeline. Do not promote the disposable database or write to production without separate explicit authorization.

## Failure paths
- **Expired/missing artifact:** no valid recovery point from GitHub; seek independent encrypted copy, escalate.
- **Wrong key / authentication failure:** stop, verify version and custody, never weaken encryption.
- **RLS-limited or incomplete dump:** do not declare successful backup even if `pg_restore` exits zero.
- **Schema mismatch or missing grants:** document gaps; do not auto-apply production changes.
- **Suspected key compromise:** halt backup process, preserve old keys needed for valid historical backups in controlled custody, rotate after approved incident response.
- **GitHub unavailable:** recover from separately maintained encrypted storage; if none exists, declare recovery unavailable.

## Go/no-go decision
**NO-GO** until least-privilege source access and complete export are proven, password-manager key retrieval is exercised, owner approves retention and RPO/RTO, production-data uploads are explicitly authorized, and independent recovery is verified. Production migrations and Alpaca orders remain separately blocked.
