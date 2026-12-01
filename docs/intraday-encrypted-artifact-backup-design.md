# Encrypted GitHub Actions backup artifacts — design (NOT DEPLOYED)

Status: DESIGN ONLY. No scheduled export, artifact upload, secret creation, database migration, or trading enablement is authorized by this document.

## Scope and threat model
- Source: production Supabase `intraday_paper` schema and table rows only, via dedicated least-privilege **read-only** database credentials with TLS verification; do not use Alpaca credentials.
- Excludes Supabase Auth, Storage, other schemas, role membership, database-wide objects and point-in-time recovery. `pg_dump --no-owner --no-acl` also omits grants and ownership.
- GitHub Actions artifacts are accessible to users and tokens with sufficient repository Actions permissions; **encryption is mandatory before upload**. Encryption does not prevent deletion, denial of service, or leakage through compromised runner/repository secrets.
- GitHub is not an independent offsite immutable backup. Artifact retention is finite and repository administrators can delete artifacts.

## Key management and encryption
1. Generate a 256-bit random symmetric key **outside the repository and outside CI**, and store it securely in a password manager or managed KMS with an independently recoverable copy. Never put key, plaintext dumps, URL, checksums of sensitive rows, or decrypted bytes in git, logs, workflow outputs, or unencrypted artifacts.
2. Store key as a GitHub Actions environment secret `INTRADAY_BACKUP_ENCRYPTION_KEY_B64` in a restricted `intraday-backup` environment. A base64 key is encoding, not encryption; use strict base64 validation and require exactly 32 decoded bytes.
3. Use a pinned and reviewed implementation of AES-256-GCM (authenticated encryption) with a new unpredictable 96-bit nonce per backup. Never reuse a nonce with the same key. Prefer a vetted implementation and pin dependencies/versions; avoid unauthenticated openssl enc CBC. Define a versioned envelope containing format version, nonce, ciphertext, tag, schema scope, UTC timestamp, and a non-secret source identifier; authenticate metadata as AAD. Reject malformed envelopes and failed authentication.
4. Encrypt on the runner immediately after `pg_dump`, before any artifact upload; remove plaintext in a `trap` on success/failure. Use a restrictive umask and private temporary directory. Do not log secret values or raw command errors that might contain connection strings. Do not upload on encryption failure.
5. Key rotation: record non-secret key version in envelope and keep retired keys until all backups under them expire. Lost keys make artifacts unrecoverable. Rotate after suspected compromise and immediately stop affected workflow.

## Proposed workflow (requires review and explicit activation)
- Manual `workflow_dispatch` only initially; no cron. Job `permissions: contents: read`, restricted environment `intraday-backup`, concurrency lock, timeouts and hard-fail guards `INTRADAY_PAPER_ORDERS=0`.
- Verify read-only database connection and `pg_dump` compatibility, TLS chain and hostname; limit dump to `intraday_paper`; use custom-format archive. Database role must not own objects or have writes; `default_transaction_read_only=on` is an additional guard, not a substitute for least privilege.
- Verify dump archive with `pg_restore --list` and validate expected table names; encrypt, locally authenticate/decrypt into temporary files and check `pg_restore --list` again before upload. Never publish plaintext, checksum of plaintext, or secret metadata.
- Upload **encrypted envelope only** using pinned `actions/upload-artifact`, `if-no-files-found: error`, `include-hidden-files: false`, `overwrite: false`, `retention-days: 7` initially. Use a unique run ID and attempt for artifact name. Validate repository/org retention cap. Artifact upload does not certify restore.
- A separate **manual restore verification** workflow downloads a selected artifact, checks envelope version and AEAD tag, decrypts **only into an isolated disposable PostgreSQL** database, validates table inventory, row counts and constraints, and then destroys the environment and plaintext. Never target production or the persistent recovery project from this workflow.
- Add an explicit failure alert and a visible last-success timestamp; success requires both backup and restore rehearsal. Backups older than agreed RPO are stale and must fail readiness checks.

## Proposed policy
- Initial retention: 7 days, one backup per manually triggered run, no scheduled production export until verified and separately authorized. A 7-day limit is a starting point, not a durable DR guarantee.
- Recovery objectives (RPO/RTO), frequency, legal/compliance requirements, GitHub access controls, artifact deletion rights, and off-platform key custody require owner approval.
- At least one periodic independent restore test and eventual off-GitHub encrypted copy are recommended for meaningful disaster recovery.
- Do not claim disaster-recovery readiness from an encrypted upload alone. A source-scoped dump is not a full Supabase backup.

## Deployment gates / owner actions
1. Owner chooses a key-custody location and safely generates/retains the key; never send the key in chat.
2. Owner configures restricted GitHub environment and encryption secret, plus least-privilege database read credentials, and reviews repository access.
3. Review and test crypto and restore code on disposable data, including wrong-key, truncated artifact, tampering, interrupted upload and secret absence.
4. Obtain **separate authorization** to create/activate the backup workflow and to export and retain production rows in GitHub encrypted artifacts.
5. Obtain separate explicit authorization for any production schema migration or Alpaca PAPER order activation. Neither is part of backup approval.

## Evidence
Real-source temporary logical restore succeeded in GitHub run 46747341159, but that workflow deleted the archive and did not upload an artifact. Existing production/recovery FORCE RLS, default and audit-grant mismatches remain documented in `docs/intraday-schema-gap-review-20261201.md`.

## Owner-selected key custody and prepared implementation (2026-12-01)
- Key custody selection: **password manager**, with an independent recovery copy protected by the owner's password-manager recovery procedures. Generate the random 32-byte key locally; never transmit it in chat or store it in git.
- Inert workflow draft: `docs/intraday-encrypted-backup-workflow.DRAFT.yml` (outside `.github/workflows/`; not executable by GitHub Actions).
- Prepared local encryption helper: `scripts/intraday_backup_envelope.py` uses AES-256-GCM with unique random nonce and authenticated scope metadata; 64 MiB maximum and private destination creation. This helper has **not yet been CI-tested**.
- Disposable tests: `test_intraday_backup_envelope.py` for roundtrip, tampering, truncation and wrong-key rejection. No production data required.
- **No secrets or backup artifacts created, no backup workflow activated.** Before activation, audit the draft's TLS verification, dependency/action pinning, privilege restrictions, restore-from-downloaded-artifact testing, and handling of GitHub-hosted runners and retention limits. Production data retention requires separate explicit authorization.

## Encryption test run and correction (2026-12-01)
- GitHub Actions run https://github.com/sjar1/swing-trading-radar/actions/runs/46747919395: FAILED before tests due to Python import path (`ModuleNotFoundError` for `intraday_backup_envelope`). Dependency installation was successful; no backup artifact or production connection attempted.
- Corrected `test_intraday_backup_envelope.py` to import from repository `scripts/` directory, commit `84953be3c4d2503461451ee7d764c5bdea103070`.
- Local synthetic test run passed for round-trip, ciphertext tampering, truncated envelope and wrong key. GitHub-hosted CI **must be rerun on main** to establish CI PASS; original run remains a recorded failure.

## CI evidence: disposable encryption validation PASS (2026-12-01)
- GitHub Actions run https://github.com/sjar1/swing-trading-radar/actions/runs/46748153508, job `crypto-disposable` (143003574638): SUCCESS.
- Log: `test_roundtrip_tamper_wrong_key_and_truncation ... ok`, `Ran 1 test in 0.035s`, `OK`.
- Covers synthetic-data authenticated round-trip and tamper, truncated-envelope and wrong-key rejection. Does **not** test actual production export, GitHub encrypted artifact upload/download, key custody, or fully isolated restore from a retained artifact.
- Production backup workflow remains inert under docs/; no new secret, artifact, database migration, or Alpaca order was created by this test.

## Next isolated gate: encrypted GitHub artifact round trip (2026-12-01)
- Added manual-only `.github/workflows/intraday-synthetic-encrypted-artifact-rehearsal.yml`. It creates a random ephemeral key and synthetic bytes inside one runner; encrypts, uploads a **synthetic encrypted artifact** with 1-day retention, downloads it, authenticates/decrypts, checks byte equality, and deletes runner files. No production secrets or databases accessed. The ephemeral key is never uploaded.
- This is a synthetic storage-transport test, not a PostgreSQL restore, cross-run key recovery, or production backup. Needs an actual successful Actions run to establish PASS.
- Real retained backups remain blocked until owner sets password-manager key custody, reviews GitHub access/environment restrictions, and explicitly approves production data retention. Production migrations and trading remain blocked.

## Synthetic artifact transport rehearsal: upload succeeded, immediate download failed (2026-12-01)
- Run https://github.com/sjar1/swing-trading-radar/actions/runs/46748489413, job 143004798329: **FAIL** at `actions/download-artifact@v4` with `Artifact not found for name` immediately after a successful upload.
- GitHub Actions API independently confirmed the uploaded encrypted **synthetic-only** artifact exists (ID 15541412180, created 2026-12-01 21:24:40 UTC, 1-day retention); no production data or secret used. The test did not reach authenticated decryption of downloaded bytes.
- Updated the synthetic workflow to download with GitHub CLI and bounded retries (six attempts, 5-second gaps), commit `95a3ab9315eecec46510f30178f0d62a14c97b39`. A new workflow dispatch on `main` is needed to confirm this correction. No retained production backup, database migration or Alpaca order activated.

## Synthetic encrypted artifact round-trip PASS (2026-12-01)
- GitHub Actions run https://github.com/sjar1/swing-trading-radar/actions/runs/46748763266, job `synthetic-encrypted-upload` (143005759863): **SUCCESS**.
- Synthetic fixture encrypted using ephemeral in-run AES-256-GCM key; encrypted file uploaded to GitHub Actions (artifact 15542058506, one-day retention), downloaded on the **second** bounded attempt, authenticated/decrypted and compared byte-for-byte to source. Local runner files were cleaned up.
- GitHub logs: `PASS: downloaded encrypted synthetic artifact`; `PASS: encrypted artifact round-tripped through GitHub Actions storage`; `PASS: downloaded artifact authenticated and decrypted using ephemeral in-run key`.
- This is **not** an independently retained key recovery test, a PostgreSQL restore, or an authorized upload of production rows. Existing production migration and order blocks unchanged.

## Synthetic PostgreSQL encrypted restore PASS (2026-12-01)
- GitHub Actions run https://github.com/sjar1/swing-trading-radar/actions/runs/46749291395, job `synthetic-postgres-restore` (143007645597): **SUCCESS**. All steps completed.
- Synthetic-only PostgreSQL 18 service generated `intraday_paper.sessions` with two synthetic rows, enabled RLS and a primary key. An isolated logical dump was encrypted with a unique ephemeral AES-256-GCM key, uploaded to GitHub Actions (artifact ID `15540208622`, 1-day retention), downloaded with bounded retry, authenticated/decrypted, and restored into a separate disposable database. The workflow validated two rows, `trading_blocked` defaults, RLS, and the primary key.
- Job log: `PASS: encrypted synthetic PostgreSQL dump uploaded, downloaded, authenticated, restored and validated`.
- **This is not independent key custody, production backup retention, a full managed Supabase restore, or evidence a production database migration is safe.** No production secrets or live orders used. The production backup upload workflow remains a draft in `docs/`.

## GitHub environment-key cross-job synthetic recovery PASS (2026-12-01)
- GitHub Actions run https://github.com/sjar1/swing-trading-radar/actions/runs/46751105870: both jobs completed successfully (`encrypt-synthetic` 143014161981 and `independent-restore` 143014304774).
- The `intraday-backup` environment supplied `INTRADAY_BACKUP_ENCRYPTION_KEY_B64` independently to both jobs. The first job encrypted a synthetic fixture, uploaded encrypted artifact `intraday-custody-synthetic-46751105870-1` (ID `15540664377`, 227 bytes, one-day retention, expiration 2026-12-02); a separate runner job downloaded, authenticated, decrypted, and verified the synthetic payload. The logs confirm both PASS messages.
- **Scope limit:** This validates GitHub environment secret configuration and cross-job decryption, not external password-manager recovery, key escrow, production database backup/restore, or persistent backup retention. The artifact expires within one day. No production connections, migrations, or Alpaca orders were used.

## Independent GitHub-runner synthetic PostgreSQL encrypted recovery PASS (2026-12-01)
- [GitHub Actions run 46751383239](https://github.com/sjar1/swing-trading-radar/actions/runs/46751383239) verified. Both `synthetic-backup` (job `143015169690`) and `independent-restore` (job `143015435788`) finished **SUCCESS**; all steps passed.
- First runner created only synthetic `intraday_paper.sessions` rows, performed PostgreSQL 18 `pg_dump`, and used the GitHub `intraday-backup` environment secret to encrypt a logical archive. Artifact `intraday-environment-pg-encrypted-46751383239-1`, ID `15543340252`, 2,481 bytes, was uploaded with one-day retention (expires 2026-12-02 21:40:24 UTC).
- Second runner independently fetched the same environment-held secret, downloaded and authenticated/decrypted the encrypted archive, executed `pg_restore` against a fresh disposable PostgreSQL 18 database, and validated two synthetic rows, the `trading_blocked` state, enabled RLS, and primary key. Log: `PASS: independent runner restored encrypted synthetic PostgreSQL backup using environment-held key`.
- **Not yet established:** retrieval of key from external password manager during a disaster; restore of a real production snapshot, full schema/grants/role parity, seven-day or longer retention, independently controlled backup storage, or production recovery RTO/RPO. No production database secrets used, no database migrations, no Alpaca orders. No production backup upload authorized or enabled.
