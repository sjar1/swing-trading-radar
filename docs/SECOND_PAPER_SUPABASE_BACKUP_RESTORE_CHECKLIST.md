# Second PAPER Supabase backup and restore verification

**Gate: BLOCKED until a restore has been demonstrated.** This checklist does not create a backup or change production data.

## 1. Identify the correct Supabase project
In the Supabase dashboard, open the project that hosts `INTRADAY_DATABASE_URL` for the **second** Alpaca PAPER account. Verify its project identity through the dashboard and your private deployment records. Never paste connection strings, database passwords or service-role keys into GitHub issues, workflow logs or chat.

## 2. Check backup capability
Open **Database → Backups** (dashboard navigation may vary). Record privately whether scheduled backups, point-in-time recovery or another supported backup mechanism is available and the latest successful restore point. A backup list does **not** prove that restoration works.

## 3. Verify restoration outside production
Use Supabase's supported restore/clone process to create a **separate, disposable destination**. Do not select the live second PAPER database as the restore target. Have an authorized operator verify the restored schema, foreign keys, row counts and sequences for `intraday_paper.sessions`, `order_intents`, `order_events`, and `equity_samples`. Validate that any sensitive data in the clone has appropriate access controls and delete it after testing.

## 4. Rehearse migration and rollback
Apply the review-only migration on the restored destination **only after** confirming it is not production. Run least-privilege role checks, app query compatibility, generated-ID inserts, FK enforcement, and rollback checks. Capture test results without secrets or private account identifiers.

## 5. Record evidence
A reviewer should attest to: Supabase project identity; restore destination identity; backup/restore point; restore test completion time; migration SQL revision; rollback rehearsal; role permission results; and approver. Store evidence in an access-controlled location. A GitHub checkbox alone is not proof.

## 6. Deployment remains prohibited
Do not execute `sql/second_paper_dedicated_runtime_review.sql` against persistent Supabase until steps 1–5 have passed, database isolation and app compatibility have been reviewed, and the user has explicitly approved the identified production migration. `INTRADAY_PAPER_ORDERS=0` remains required.

## If backups are not available
Stop before production migration. Select a supported backup and isolated restore method first; do not rely on the disposable PostgreSQL CI fixture as a production recovery plan.
