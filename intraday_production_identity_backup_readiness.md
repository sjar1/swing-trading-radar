# Production identity and recovery readiness — BLOCKED

## Disposable negative-test finding
A PostgreSQL BYPASSRLS role can read multiple accounts despite enabled/FORCE RLS; FORCE RLS does not override BYPASSRLS or superuser privileges. A normal role without matching policy sees zero rows. The disposable migration's table owner is a privileged test administrator. **Never use owner, superuser, BYPASSRLS, or Supabase service-role credentials for application-level account isolation.**

## Required production identity review (read-only)
Inventory table owners, inherited role memberships, BYPASSRLS flags, SECURITY DEFINER routines, default privileges, grants to PUBLIC/anon/authenticated/service roles, policy expressions, and session identity provenance. Verify that the actual producer identity is authenticated and immutable, cannot self-assert an account identifier, and cannot switch role. Audit any service-role or administrative access separately. No production query is executed by this package.

## Supabase backup/PITR evidence still missing
An authorized operator must confirm backup/PITR entitlement, retention and last recoverable point through Supabase's control plane; this cannot be established by ordinary read-only SQL. Restore a real backup to a separate nonproduction instance, compare checkpoint/receipt/fill digests, document measured RPO/RTO and retain signed evidence. No production backup or restore has been verified in this milestone.

## Hard stop
No production schema writes, role changes, automatic paper orders, or pilot authorization. Require independent backup restore evidence and separately approved migration plan.
