# Password-manager key custody: operator checklist (not activated)

This document is a preparation guide, not authorization to retain production data. **Never paste the key into ChatGPT, an issue, a commit, a log, or a screenshot.**

## Owner-only actions when ready
1. In a trusted local terminal, generate a new random 32-byte key, encoded in base64. On macOS/Linux: `openssl rand -base64 32`. On Windows PowerShell: `[Convert]::ToBase64String([Security.Cryptography.RandomNumberGenerator]::GetBytes(32))`. Do not use a web-based key generator.
2. Save the exact base64 value in a secure password-manager entry named **Intraday Paper Backup — AES-256-GCM — key v1**. Protect the password manager with MFA, ensure recovery access and a separate secured recovery copy, and note that loss of this key makes encrypted artifacts unrecoverable.
3. Create a GitHub Actions environment named `intraday-backup` in repository settings. Restrict deployment branches to `main`, use required reviewers where the plan supports them, and limit access to authorized maintainers.
4. Add an **environment secret** named `INTRADAY_BACKUP_ENCRYPTION_KEY_B64` to that environment, using the saved base64 value. Do not use repository variables, workflow YAML, or GitHub Actions output for the key.
5. Separately provision a dedicated **read-only** database role and a connection URL with verified TLS. This requires a reviewed SQL grant plan and explicit authorization for any database writes needed to create the role. When authorized, save it as an environment secret `INTRADAY_BACKUP_READONLY_DATABASE_URL`. Do not reuse admin credentials or an Alpaca secret.
6. Do not move `docs/intraday-encrypted-backup-workflow.DRAFT.yml` into `.github/workflows/` until security review, real-data retention approval, and end-to-end restore verification are complete.

## Key format and safe verification
- Exactly 32 random bytes, base64 encoded (usually 44 characters including padding). Encoding does not encrypt the key.
- The AES-256-GCM implementation uses a fresh random 12-byte nonce for every backup and authenticates ciphertext and scope metadata.
- The operator should confirm that the key is retrievable from the password manager **without sharing its contents**. Test wrong-key and tamper failures before any production backup.
- Rotation: create a new versioned key and keep old keys until their artifacts expire; do not overwrite the only copy of a key still needed for recovery.

## Limitations and activation gates
- GitHub artifact storage is not immutable or independent offsite backup. Seven-day initial retention is a proposal only.
- GitHub environment reviewers and branch restrictions may depend on repository visibility and subscription. Confirm what the UI actually supports.
- The synthetic encrypted PostgreSQL restore passed in run 46749291395, but it used an ephemeral key on one runner, not independently held password-manager custody.
- Creating a database backup-reader role, activating a workflow that uploads production data, migrating production tables, and enabling PAPER orders are **separate** changes and remain blocked pending explicit authorization.
