# Intraday production backup: operations and recovery

## Scope and current operation

- Workflow: `.github/workflows/intraday-encrypted-production-backup-and-restore.yml`.
- Trigger: scheduled 09:15 UTC daily, plus manual dispatch. GitHub scheduled starts can be delayed.
- Source: read-only export of the `intraday_paper` schema using the restricted audit-reader credential. This is **not** a complete Supabase project backup.
- Output: GitHub Actions encrypted artifacts (`*.enc`) with seven-day retention, authenticated AES-256-GCM encryption.
- Verification: a second GitHub Actions job downloads the encrypted artifact, decrypts and restores it to disposable PostgreSQL, and checks the encrypted manifest's archive hash, schema inventory, row counts and sequence states.
- Safety: backup workflow does not run migrations or place Alpaca orders. `INTRADAY_PAPER_ORDERS=0`.

## Daily operational check

1. Open https://github.com/sjar1/swing-trading-radar/actions/workflows/intraday-encrypted-production-backup-and-restore.yml.
2. Find the latest **schedule** event (not a manually dispatched run); allow for GitHub queue delays.
3. Confirm both `reader-disposable-restore` and `independent-downloaded-restore` succeeded. A green workflow conclusion alone should be corroborated by both job conclusions.
4. Confirm the encrypted artifact exists in the run's Artifacts section and that its expiration is consistent with seven-day retention. Do **not** share or download it to an unmanaged device.
5. On failure, preserve the run URL and inspect the failed job's redacted diagnostics. Do not paste database URLs, encryption keys or plaintext records into tickets or chats.

## Recovery boundaries and procedure

**This workflow tests recovery; it does not automatically restore production.** For an incident, stop or isolate writers before choosing a recovery point; determine the intended target and get explicit approval for any production restore. A restore of only `intraday_paper` may be incomplete if dependent schemas, roles, extensions, authentication, storage, or trading runtime tables are needed.

1. Identify the most recent successful scheduled run and matching encrypted artifact. Confirm that the artifact has not expired.
2. Retrieve the AES-256-GCM encryption key from the approved password manager via an authorized operator; never send the key through chat, logs, or issue comments. The key must match the artifact's encryption epoch. Rotating the key does not re-encrypt older artifacts.
3. Use an isolated, access-controlled recovery environment and a disposable PostgreSQL database. Obtain the encrypted archive and manifest through GitHub's authenticated artifact access. Do not extract decrypted contents onto shared machines.
4. Use the repository's `scripts/intraday_backup_envelope.py` and the workflow's independently downloaded restore procedure as the canonical decryption and restore implementation. Verify authenticated decryption, archive SHA-256, manifest, row counts, sequences and schema inventory before considering any promotion.
5. If a production restore is requested, separately plan permissions, role dependencies, migration compatibility, write freeze, rollback, data reconciliation and post-restore trading safeguards. Do not apply a production migration or execute trading orders as part of the backup workflow.
6. Destroy temporary plaintext and disposable restore databases after verification. Record the run URL, selected backup timestamp, restore result and operator approvals without exposing sensitive data.

## Outstanding hardening / decisions

- Confirm first **scheduled** run and artifact retention before declaring unattended operation verified.
- GitHub Actions dependencies were pinned to immutable commit SHAs in commit `5b894694390444ccb57f59ccff05296f66f0382e`; verify their execution on the next scheduled run. Review and update pinned versions intentionally rather than relying on floating tags.
- Review GitHub environment protection rules, repository access and artifact download permissions; do not change secrets or protection rules without review.
- Test a password-manager-sourced key against a retained artifact in an isolated recovery environment. The key is known to be stored, but independent recovery from password-manager custody has **not** been verified.
- Define recovery point objective (RPO), recovery time objective (RTO) and whether full Supabase project recovery is required. A daily backup normally leaves up to about 24 hours between scheduled recovery points, plus queue delays and any failed runs.
- **Repository visibility: public (verified).** Do not assume GitHub Actions artifacts are private simply because the payload is encrypted. Treat encrypted artifacts as potentially accessible to others who can access artifacts for this repository. Keep the decryption key exclusively in approved secrets/password-manager custody and never commit it. Review repository and artifact permissions before relying on this for sensitive data.
- GitHub artifact expiration is seven days; this is short-term operational retention, not a long-term archival or disaster recovery policy.
