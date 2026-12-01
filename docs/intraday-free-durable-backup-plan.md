# Intraday PAPER durable backup plan (Supabase Free)

**Status: PLANNING ONLY.** The existing GitHub Actions rehearsal proves an ephemeral, scoped logical export and disposable restore, not durable recovery. No production writes or Alpaca orders are authorized.

## Verified scope

The `intraday_paper` schema has four existing tables: `equity_samples`, `order_events`, `order_intents`, `sessions`. The scoped PostgreSQL 18 logical export and disposable restore passed on [run 46702447749](https://github.com/sjar1/swing-trading-radar/actions/runs/46702447749). The four additional candidate tables are not in production. This rehearsal does **not** cover Supabase Auth, Storage objects, roles, global settings, other schemas, extensions or PITR.

## Durable storage requirements

1. Choose an approved **private** destination outside GitHub Actions and outside the production Supabase project, with restricted access, encryption at rest and in transit, versioning and retention. Do not use public repositories, GitHub Actions artifacts, Pages, or unencrypted personal folders.
2. Establish a backup identity with least-privilege read access. Never put passwords, database URLs or backup contents in logs or commit history.
3. Encrypt the backup before transferring it to durable storage. Store decryption material separately from the backup. Record backup timestamp, PostgreSQL client version, source scope, retention and an integrity checksum without exposing production rows.
4. Schedule backups with monitoring for missed/failed runs and retention expiry. A backup existing is not proof it can be restored.
5. Periodically restore to an **isolated, non-production** environment and verify schema, table data, constraints, RLS/policies and account isolation. Record tested recovery time and recovery-point age.
6. Document the recovery operator, access revocation, restore runbook, and how to disable schedulers, webhooks and outbound effects on the restored clone.

## Decision gate

Before implementing durable storage, obtain the destination/provider, permitted retention, encryption/key-management approach, and authorized backup operator. Until these are confirmed, **do not persist live database exports**. The existing temporary rehearsal deletes all dump files on job exit.

## Remaining production no-go items

- Independently verified durable backup and isolated recovery, including appropriate broader Supabase services
- Reviewed schema migrations for missing tables, FORCE RLS, role ownership and producer identity
- Alpaca lifetime paper reconciliation, protective exits, durable heartbeat and explicit pilot authorization

**Trading status: BLOCKED; INTRADAY_PAPER_ORDERS=0.**
