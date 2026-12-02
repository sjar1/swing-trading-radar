# Private storage migration plan for encrypted intraday backups

Status: **prepared, not activated**. Current scheduled backup remains in the public `sjar1/swing-trading-radar` repository. This plan does not authorize moving credentials or production data, changing visibility, disabling backups, or creating trading orders.

## Security goal

Keep the public trading dashboard/repository intact while relocating encrypted production database artifacts and backup execution to a separate **private** repository, with restricted membership, isolated GitHub Actions secrets and environment, seven-day retention, and the same independent restore verification. Encryption remains mandatory: private-repository access is an additional layer, not a replacement.

## Recommended architecture

- Proposed separate private repository: `sjar1/swing-trading-backups-private` (name is a proposal, not a created resource).
- Copy only the minimum backup runner, envelope script, dependency manifest, and restore verification code. Do not copy trading strategy execution workflows or credentials unrelated to backup.
- Restrict workflow permissions to `contents: read`; protect the backup environment, scope its read-only database credential and AES-256-GCM key to the private repository, and avoid printing any secrets.
- Run daily at 09:15 UTC with `workflow_dispatch` retained for troubleshooting, serialized runs, seven-day encrypted artifact retention, and a second-runner disposable restore.
- Maintain a public-repository link to operational status without publishing artifact names, data, secrets, or sensitive metadata.

## Safe cutover order

1. Confirm a private-repository destination and authorized maintainers; verify access controls and Actions/artifact policies. A private GitHub repository may have billing or retention limits depending on the plan.
2. Create the private repository and audit its default Actions, fork and collaboration settings. Configure environment protections and isolated secrets without displaying their values.
3. Copy minimal reviewed backup code and pin third-party Actions to immutable SHAs; ensure private workflow cannot trade or migrate production.
4. Run one private manual encrypted-backup and independent-restore verification, confirming artifact access and seven-day expiration. This is a *new destination acceptance test*, not a repeat of the synthetic test suite.
5. Enable private daily schedule and verify its first scheduled success. Avoid two concurrent production backups during transition; ensure one working backup remains throughout.
6. Only after verified private scheduled success, disable the public repository's backup schedule and remove its backup credentials from public repository scopes as appropriate. Expire or delete old public-repo encrypted artifacts under an explicit retention decision. Never delete the sole known-good backup.
7. Record rollback plan and operational owner; keep backup recovery independent of the public dashboard.

## Limitations and outstanding decisions

- The current `intraday_paper` backup is **not** a full Supabase disaster-recovery backup.
- GitHub artifacts in the public repository should be treated as exposed to the access model of that repository, even though encrypted.
- Moving to a private repository requires explicit approval of the destination and credentials transfer; no secrets should be pasted into chat or committed to Git.
- Password-manager recovery, RPO/RTO and environment access controls still need validation.
