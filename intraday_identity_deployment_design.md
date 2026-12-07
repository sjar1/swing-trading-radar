# Step 95 — account-bound runtime identity design (DISPOSABLE ONLY)

The SQL uses fixed test roles to prove account-bound RLS does not trust a caller-supplied session variable. Production must use an independently authenticated identity-to-account mapping, with credential provisioning and rotation, no BYPASSRLS/SUPERUSER/ownership, and no role switching or inherited privileges. This SQL does **not** provide production authentication or credential management.

The preflight is a pure fail-closed reviewer. It always returns deployment_permitted=false. The observed production inventory (privileged owners, inherited privileged relationships, no forced RLS and no policies) remains blocked. Existing table changes require separately authorized, versioned migrations and a verified isolated backup restore.

Do not run the disposable SQL against Supabase. Do not submit Alpaca orders. Do not merge this branch into a live trading workflow without separate review.
