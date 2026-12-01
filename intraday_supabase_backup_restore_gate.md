# Supabase backup / recovery gate — NOT VERIFIED

No production database write, migration, role grant, or paper-order enablement is authorized by this document.

1. Confirm the project's backup/PITR entitlement, retention, actual latest restorable point, and responsible operator in Supabase. Do not assume availability from a dashboard label.
2. Record the recovery objectives (RPO/RTO), outage window, and independent approver; protect all connection strings and customer identifiers.
3. Have the authorized operator restore a production backup to an **isolated, nonproduction** target with restricted network access. Never overwrite production.
4. Validate restored schema fingerprints, row counts, checkpoint sequence, receipt digests, fill prices, and heartbeat watermark monotonicity. Independently verify read-only reconciliation.
5. Capture timestamped restore evidence and elapsed recovery time. Record limitations, retention expiry, and how to repeat the drill.
6. Require a separate explicit production change approval after the drill. Do not automatically reset checkpoints, delete fills, or drop tables as a rollback.

**Current result: BLOCKED / restore drill not performed.**
**RLS note:** the disposable two-account fixed-role policies are a negative-test demonstration, not a deployable multi-account identity model. Supabase service-role and table-owner bypass, role membership, authenticated identity provenance, and policy coverage need independent validation.
