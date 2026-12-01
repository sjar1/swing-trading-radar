# Intraday production evidence checklist

**Default decision: BLOCKED.** This checklist is a collection plan, not proof of readiness or approval to trade. No production database writes or Alpaca orders are authorized by this document.

| Evidence requirement | Required independently verifiable evidence | Current status |
| --- | --- | --- |
| Independent producer authentication | Account-bound principal verified outside caller-controlled session settings; role membership and privilege boundaries reviewed | NOT VERIFIED |
| Production role/RLS inventory | Read-only, timestamped Supabase role, grants, ownership, FORCE RLS and policy inventory reviewed for least privilege | NOT VERIFIED |
| Backup/PITR and isolated restore | Supabase backup/PITR entitlement and restore point verified; isolated restore performed and checked; RPO/RTO recorded | NOT VERIFIED |
| Alpaca lifetime fill and position reconciliation | Read-only broker orders/fills/positions reconciled to account-bound ledger, including existing positions and exclusive account use | NOT VERIFIED |
| Protective exits and durable heartbeat | Paper-only protective stop/exit behavior, stale-data fail-close, durable heartbeat and restart recovery demonstrated in isolated tests | NOT VERIFIED |
| Explicit pilot authorization | Separate approval for a tightly bounded paper-only pilot after all preceding evidence passes | NOT GRANTED |

## Collection sequence

1. Capture read-only production privilege inventory without exposing secrets in artifacts or logs.
2. Confirm backup/PITR from Supabase's control plane and document a successful isolated restore.
3. Independently attest the authenticated producer identity and account isolation.
4. Reconcile Alpaca paper account lifetime activity and existing positions with the ledger; do not place orders.
5. Demonstrate exit, heartbeat, restart, duplicate-order and stale-data safeguards in disposable tests.
6. Review evidence and request separate, explicit authorization for a narrowly scoped paper-only pilot.

## Evidence hygiene

Record collection timestamp (UTC), source system, reviewer, commit/run identifier, scope, result and redacted evidence location. Never publish API keys, connection strings, account identifiers, sensitive positions, raw broker records or Supabase credentials. A green GitHub Actions run does not certify any production item above.

**Hard stop:** Until every item is independently verified and a separate pilot approval is recorded, keep deployment and automated order submission disabled.
