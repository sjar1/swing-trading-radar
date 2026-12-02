# Encrypted archive-derived manifest — implementation review

## Inert candidate update

Commit `0904280ac4428828589352154af62c255e563e00` extends `docs/intraday-encrypted-production-backup.ACTIVATION-CANDIDATE.yml` with a **second AES-256-GCM encrypted artifact file** `manifest.enc` alongside `backup.enc`.

The first job computes the archive SHA-256 digest, four table row counts, two sequence states, and schema inventory (table/sequence/index/constraint counts) from the disposable restoration of the exact archive. It encrypts the manifest before upload. The second job independently downloads, authenticates and decrypts both files; compares archive digest and counts/state/inventory to its own disposable restore. Raw values are not printed.

## Security limitations and release blockers

- **Not run or tested**. Inert candidate remains under `docs/`; no production artifact uploaded or retained.
- Manifest proves consistency between two restorations of the same archive; it does **not** establish a consistent live-source snapshot or prove all production rows are visible under RLS. `pg_dump` is transactionally consistent for table data, but sequence changes may occur concurrently.
- The existing separate live-source sequence equality check can fail during concurrent writes. Review or remove that gate before activation; preserve archive-derived verification.
- Current manifest compares schema inventory counts, not exact definitions or ownership/ACLs; these are omitted by `--no-owner --no-acl`. Test full constraints and indexes separately.
- Pin action SHA dependencies, verify GitHub environment protections, recover encryption key independently from password manager, set RPO/RTO and retention, and obtain explicit production encrypted artifact upload authorization.
- Do not move candidate into `.github/workflows` or enable schedules until all gates are satisfied.
