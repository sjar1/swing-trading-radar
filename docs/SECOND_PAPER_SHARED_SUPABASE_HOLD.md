# SHARED SUPABASE PROJECT — MIGRATION HOLD

**STOP: production migration NOT APPROVED.** On 2026-12-01, the user clarified that both Alpaca PAPER accounts use **one Supabase project**. Earlier statements about a dedicated second-account database are superseded for planning purposes. Do not infer separate databases, schemas, or roles from the existence of a single project.

## Immediate controls
- Keep `INTRADAY_PAPER_ORDERS=0`.
- Do not execute `sql/second_paper_dedicated_runtime_review.sql` on the shared project. Its `USING (true)` policies assume a dedicated environment and have not been evaluated for shared access.
- Do not rotate `INTRADAY_DATABASE_URL`, alter RLS, grant privileges, apply schema migrations, or enable orders based on prior disposable test success.
- Keep the original swing PAPER workflow and account untouched.

## Read-only inventory before redesign
1. Determine whether original swing and intraday workloads connect to the same PostgreSQL **database**, and which roles they use. Do not log secret URLs or credentials.
2. Inventory schemas, tables, ownership, policies, roles, grants, default privileges, and role memberships across both workloads.
3. Determine whether intraday tables are in `intraday_paper` and whether swing data is in another schema or mixed into the same tables.
4. Trace every application SQL query and workflow's connection secret names, without printing secret values.
5. Audit any broad `PUBLIC`, `anon`, `authenticated`, or `service_role` privileges, including inherited roles.
6. Define an isolation boundary: separate project/database if practical, or dedicated schema plus non-owner NOBYPASSRLS runtime role with narrow grants, carefully scoped RLS policies, and no inherited cross-account access.
7. Test both positive intraday access and **negative swing access** on a restored clone, not only a disposable approximation.
8. Verify a restorable backup of the shared project and rehearse rollback that preserves both accounts.

## Migration review
Existing `sql/second_paper_dedicated_runtime_review.sql` is a **review-only dedicated-environment proposal**, not approved for the shared project. New migration SQL must be separately reviewed and explicitly approved after backup/restore, isolation and compatibility checks.

## Approval gate
Before any persistent database changes, obtain explicit approval identifying the shared Supabase project, proposed SQL, affected roles/tables, verified restore, rollback procedure and isolation tests. Broker orders require separate explicit authorization.
