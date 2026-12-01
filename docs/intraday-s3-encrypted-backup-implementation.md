# Private S3 encrypted backup implementation — approval checklist

**Design approved in principle; deployment NOT enabled.** Production Supabase and Alpaca must remain unchanged.

## Recommended architecture

Use a **private, dedicated S3 bucket** with Block Public Access (all four settings), versioning, default SSE-KMS using a customer-managed key, and lifecycle retention. This protects stored objects; **client-side encryption must also occur before upload**. Use an authenticated encryption format such as AES-256-GCM with a fresh random nonce per backup. Never reuse a nonce with the same key. Record format version and encryption metadata in a small non-sensitive manifest. Keep the client-side decryption key in a separate protected secret store, not the bucket, repo or logs.

A GitHub Actions workflow should assume a narrowly scoped AWS role via OIDC, **not** store long-lived AWS keys. Restrict role trust to this repository, an approved environment, and the exact backup workflow. The role may only PutObject into the designated backup prefix, with mandatory SSE-KMS, and use the intended KMS key. No public ACL, DeleteObject, wildcard bucket access, or read access unless required for a separately approved restore role. Set a short session duration. Review KMS permissions for the backup role and separate restore role.

## Setup before enabling any production export

1. Confirm AWS account, bucket region, retention (proposed 30 days), backup frequency (proposed daily), maximum permitted backup size and cost alerts.
2. Create dedicated bucket with public access blocked, versioning and SSE-KMS. Define retention/lifecycle and prevent accidental deletion within retention. Verify bucket and key policies.
3. Create an OIDC IAM role restricted to this repository and a protected GitHub environment with required reviewers. Configure the repository environment and the role ARN, bucket name and key ARN as environment-scoped variables. Never put credentials in Git.
4. Choose a client-side encryption key custody/recovery method; record who can decrypt if GitHub is unavailable. Test decryption using a disposable synthetic backup first.
5. Implement and review a gated **manual-only** encrypted export workflow; it must check destination allowlists, limit backup size, prevent plaintext uploads, reject missing config, and fail closed.
6. Verify one encrypted backup is retained after runner deletion and can be independently restored to an isolated database. Record restore date, RPO/RTO and checksum. Only then consider scheduled backups.

## Important boundaries

- Existing successful runs 46702220475, 46702447749, 46702670068 and 46702866737 validate **temporary** scoped PostgreSQL restores, not durable backups.
- The `intraday_paper` schema backup does not include full Supabase Auth, Storage, global roles, all schemas, or point-in-time recovery.
- The main production database is missing four expected tables; existing table owners are privileged and FORCE RLS is not enabled. No schema changes are authorized by this document.
- No Alpaca order placement, paper-trading pilot, or automatic execution may be enabled by a backup test.

## Independent go/no-go evidence

**GO for backup deployment only** after security review of IAM trust, encryption, key recovery, retention, restore isolation and cost. **NO-GO for trading** until production schema and principal remediation, lifetime broker reconciliation, exit/restart/heartbeat controls, and separately authorized PAPER-only pilot pass.
