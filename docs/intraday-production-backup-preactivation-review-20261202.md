# Production backup preactivation review — 2026-12-02

## Work completed this iteration

- Updated inert candidate `docs/intraday-encrypted-production-backup.ACTIVATION-CANDIDATE.yml` to recognize that source counts and `pg_dump` use different snapshots; count parity across concurrent source writes cannot be a hard recovery invariant. Commit `00bf1a9944b15165ccc0cc2e45b9e09f1ec9f7bb`.
- Added fail-closed archive-size guard at 64 MiB, and encrypted staging cleanup on step failure. Commit `e620701ba5776848fa60bfe95268542e179e42c2`.
- No production data uploaded or retained; no schedule, migration or Alpaca order enabled.

## Release blockers — still NO-GO

1. Implement a manifest **generated from the exact dump snapshot**, encrypted with the artifact and verified on a separate runner. Source counts sampled separately do not prove backup parity; sequence state can change concurrently too. Avoid logging private counts or sequence values.
2. Pin `actions/checkout`, `actions/setup-python`, `actions/upload-artifact`, `actions/download-artifact` to reviewed immutable SHAs and review dependency integrity.
3. Review GitHub environment `intraday-backup` protection rules, branch restrictions and Actions artifact access. This connector currently does not expose environment protection/secret metadata.
4. Test key recovery independently from the password manager without revealing the key in chat or logs.
5. Decide retention duration, backup cadence, RPO/RTO and whether off-GitHub backup is needed.
6. Explicitly approve retention of encrypted **production** rows in GitHub artifacts. This has NOT been authorized.
7. Run a production encrypted artifact download-and-disposable-restore rehearsal only after separate approval for production retention.
8. The candidate is inert under `docs/`; do not move it to `.github/workflows/` yet.

## Test status

User reported success for the synthetic independent cross-runner test after tamper rejection and sequence verification were added. The run URL was not provided, so it is user-reported rather than independently log-confirmed. Candidate changes this iteration have not been executed.
