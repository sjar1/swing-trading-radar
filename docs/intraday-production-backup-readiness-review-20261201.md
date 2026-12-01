# Intraday production backup readiness review — 2026-12-01

**Decision: NO-GO for production encrypted artifact uploads or scheduled backups.** This is a read-only planning review; it neither provisions credentials nor authorizes any production export or change. Synthetic recovery is validated, but durability, source credentials, and independent key recovery remain unproven.

## Verified evidence
| Control | Evidence | Status |
| --- | --- | --- |
| Scoped real-source logical export and disposable restore, no artifact retention | Actions run [46747341159](https://github.com/sjar1/swing-trading-radar/actions/runs/46747341159), as documented in existing backup design | Earlier rehearsal reported PASS; not re-run in this review |
| Encrypted synthetic PostgreSQL upload/download/restore | Actions run [46749291395](https://github.com/sjar1/swing-trading-radar/actions/runs/46749291395) | PASS |
| Environment secret usable across independent jobs | Actions run [46751105870](https://github.com/sjar1/swing-trading-radar/actions/runs/46751105870) | PASS |
| Separate-runner synthetic PostgreSQL encrypted restore | Actions run [46751383239](https://github.com/sjar1/swing-trading-radar/actions/runs/46751383239) | PASS |
| Password-manager recovery independent of GitHub | No demonstrated test | NOT VERIFIED |
| Production read-only dedicated role, verified TLS and privilege audit | No demonstrated evidence | NOT VERIFIED |
| Retained production encrypted backup, retention and independent offsite copy | Not authorized or enabled | BLOCKED |
| Full Supabase platform recovery (roles, Auth, Storage, PITR) | Outside schema-only dump scope | NOT COVERED |

## Scope and source gaps
- Intended source is **only** `intraday_paper` in production Supabase. `pg_dump --schema=intraday_paper --no-owner --no-acl` omits database roles, ownership and grants, and does not capture Auth, Storage, other schemas, or point-in-time recovery.
- The existing production-source rehearsal uses `secrets.INTRADAY_DATABASE_URL` and read-only transaction settings. Those settings do **not** prove the connected role itself lacks write privileges. Do not repurpose this credential as a backup-reader account without auditing its effective privileges.
- Existing production/recovery drift remains documented in `docs/intraday-schema-gap-review-20261201.md`: missing runtime tables in production and differences in FORCE RLS, defaults and audit-reader grants. Restoring a scoped dump will not resolve these automatically.
- A dedicated `INTRADAY_BACKUP_READONLY_DATABASE_URL` **environment secret** is proposed but not established here. Creating a database role or grants requires a separately reviewed, authorized production write.

## Pre-activation gates (all required)
1. **Access isolation:** review GitHub environment `intraday-backup` permissions, main-branch restriction, reviewers if supported, Actions artifact access and deletion permissions. Confirm key secret scope; do not print or expose secret values.
2. **Source identity and least privilege:** explicitly approve a read-only backup-reader role creation plan, if needed; verify `CONNECT`, `USAGE` and required table `SELECT` only, no write, ownership, BYPASSRLS, replication or administrative privileges. Review RLS policy impact on backup completeness: a role with `SELECT` but subject to RLS may export only visible rows. Do not grant `BYPASSRLS` casually; a backup role that can bypass RLS needs heightened isolation and explicit risk acceptance. Validate against a read-only inventory before activation.
3. **TLS:** use a connection URL and trusted CA chain with hostname validation (`sslmode=verify-full` and appropriate root certificate) on the runner; test without logging URLs, certificate secrets or database contents.
4. **Key recovery:** independently retrieve the key from the password manager in a controlled exercise without copying it to chat or logs; verify format, protected recovery copy, MFA, access succession and rotation procedure. GitHub-only secret retrieval is not independent key custody.
5. **Data protection:** review encryption envelope version, authenticated metadata, input-size limit, error sanitization, package and Actions pinning, artifact visibility, 7-day proposed retention versus agreed RPO/RTO, artifact expiration/deletion and backup freshness alerts.
6. **Isolated restore:** use an authorized production-source **read-only** export, encrypt and restore on a disposable database, validate expected tables, counts, indexes, constraints, RLS and relevant privileges separately; ensure no plaintext or sensitive rows in logs or unencrypted artifacts. This requires explicit approval to retain/upload any production snapshot.
7. **Durability:** agree backup cadence, RPO/RTO, seven-day initial retention, independent encrypted off-GitHub copy, storage access boundaries, restore runbook, and periodic recovery drill. GitHub Actions artifacts alone are not an immutable/off-platform backup.
8. **Authorization:** separately approve any workflow that uploads or retains production data. Production schema migrations and Alpaca PAPER orders require their own specific authorization and are excluded.

## Next safe work
- Prepare a review-only SQL privilege inspection checklist and a backup-reader role/grant proposal **as inert documentation**, not executable migrations.
- Prepare a disaster recovery operator runbook including the password-manager retrieval drill and artifact-expiration handling.
- Obtain owner decisions on backup frequency, recovery objectives and retention **before** proposing production upload activation.
- Leave `docs/intraday-encrypted-backup-workflow.DRAFT.yml` outside `.github/workflows/`; no cron, production artifact upload, production database writes or trading orders.

## References
- `docs/intraday-encrypted-artifact-backup-design.md`
- `docs/intraday-password-manager-key-setup.md`
- `.github/workflows/intraday-free-logical-backup-restore-rehearsal.yml`
- `.github/workflows/intraday-environment-key-postgres-restore.yml`
