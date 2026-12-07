# Step 93 — migration preflight design (NOT AUTHORIZED)

The earlier CREATE IF NOT EXISTS migration candidate is **not safe to deploy as-is**. It does not validate existing objects, account-bound identity, RLS policy coverage, role inheritance, or backup recovery.

## Required before a production migration
- Independently prove backup/PITR restoration into an isolated instance; record timestamp, RPO/RTO, owner, and reconciliation evidence.
- Capture a read-only production schema fingerprint and privileges snapshot; inspect table ownership, default ACLs, inherited roles, SECURITY DEFINER routines, RLS and service-role bypass.
- Use a single versioned migration transaction with advisory lock, explicit preconditions, schema fingerprint validation and explicit abort on collisions; never rely on CREATE IF NOT EXISTS for existing objects.
- Define dedicated NOLOGIN roles and tightly scoped login identities, verify role inheritance and enforce account identity from authenticated provenance (not caller-supplied account_id).
- Ensure table owners, superusers, BYPASSRLS roles and Supabase service_role are not used for ordinary account-scoped operations. Test RLS with the exact eventual runtime identity.
- Test real nonempty broker fill reconciliation and protective exits separately. No orders authorized.

## Read-only review limitations
Catalog aggregate counts can reveal risky patterns but cannot certify permissions or prove which credentials the live producer actually uses. A missing forced-RLS flag is not automatically a vulnerability when table owners are not runtime identities. Supabase backup/PITR status cannot be established from SQL and remains unverified.

**Gate state: BLOCKED.** No production DDL, DML, role grants, migration, or trading activation.
