# Production encrypted backup candidate — independent restore review

Commit `7b926f17e0b9994d1c130c2bf2782848e71a81c3` extends the **inert** `docs/intraday-encrypted-production-backup.ACTIVATION-CANDIDATE.yml` with a second runner/job that downloads the proposed encrypted artifact, authenticates and decrypts it, and restores to a fresh disposable PostgreSQL 18 service. It verifies the expected four tables, two sequences and a minimum index inventory. No production artifact was uploaded, and this candidate has not been executed.

The user reported success for the revised synthetic cross-runner workflow including tamper rejection and sequence checks, but did not provide a run URL for independent confirmation.

**Still NO-GO:** before moving this candidate to active `.github/workflows`, (1) pin and review third-party action SHAs; (2) independently verify encrypted manifest parity of exact row counts, sequence states, schema, constraints, and indexes from one consistent source snapshot; (3) verify key recovery from password manager; (4) inspect environment permissions and artifact access; (5) agree retention, RPO and RTO; (6) obtain explicit production encrypted artifact upload/retention authorization; (7) test fail-closed paths. No schedules, production migrations, or Alpaca orders are authorized.
