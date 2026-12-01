# Step 91: read-only production security inventory

This workflow is **not** a migration and has no Alpaca connectivity. It opens a PostgreSQL connection with default_transaction_read_only=on, enforces SET TRANSACTION READ ONLY, and uses only bounded catalog SELECT queries. It prints aggregate counts, not identifiers, credentials, role names, table names or account records.

The report is a partial security signal, **not certification**: it does not inspect role inheritance, service-role bypass, object ownership, all policy semantics, default privileges, all SECURITY DEFINER paths, authenticated producer provenance, or live broker reconciliation. Existing candidate schema may be missing; that is an expected blocker, not a reason to create it automatically.

Backup/PITR entitlement, retention and restoration cannot be verified using ordinary SQL; these remain explicitly UNVERIFIED until an authorized operator supplies control-plane evidence and demonstrates an isolated restore. Do not run any production write or enable paper orders as part of this milestone.

Run manually from main with the existing INTRADAY_DATABASE_URL GitHub Actions secret. If the secret points to an unexpected environment, cancel the run; do not print it. Production writes are not authorized.
