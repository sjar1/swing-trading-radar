# Heartbeat production authorization gate

**Not authorized.** This document does not approve database DDL or PAPER orders.

## Backup gate (external evidence required)
- Identify the exact Supabase project and its current backup/PITR availability in the Supabase dashboard.
- Confirm a successful recent backup and a tested restore to a separate disposable project; capture recovery point and restore verification.
- Obtain operator approval for retention and recovery procedures. SQL catalog access alone cannot prove backups or restore readiness.
- Until verified, mark `backup_verified=false` and block migration.

## Access design
- Use separate reader and writer credentials, never the schema owner or service superuser.
- The disposable rehearsal uses NOLOGIN roles and RLS policies; it does **not** provision production credentials.
- Writer may only insert unhealthy provisional evidence. A future independently audited reconciler must establish a separate, authenticated path before any healthy status is accepted.
- Reader may SELECT only. Neither role can UPDATE or DELETE. Production policies and inherited grants require a separate review.
- Existing Supabase privileges, ownership, and schema access may differ from disposable PostgreSQL.

## Production authorization gate
- Backup restore evidence reviewed and signed off.
- Role and RLS design independently reviewed, including owner bypass, inherited privileges, and connection-pool behavior.
- Authenticated heartbeat producer and evidence provenance reviewed.
- Migration SQL, deployment credentials, rollback and retention approved explicitly.
- PAPER execution remains disabled regardless of migration status.
