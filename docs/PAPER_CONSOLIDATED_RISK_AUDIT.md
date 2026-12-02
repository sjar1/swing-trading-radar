# Swing PAPER consolidated risk evidence

This workflow is a **read-only, offline testing and reporting workflow**. A green
GitHub Actions check means the regression suite and artifact generation passed.
It **does not** mean existing Alpaca PAPER positions or protective stops were
verified against the broker.

## What the consolidated run checks

- Position and active-order quantity accounting
- Linked and nested order integrity, lifecycle and exit-risk invariants
- Stock stop coverage, including canceled or partially filled orders
- Portfolio exposure and evidence completeness
- Guardrails that keep all execution flags disabled

The workflow uploads `paper-risk-evidence` (two JSON files: `risk-evidence.json` and `paper-scenario-evidence.json`) and prints a short summary
in the Actions run. The report's `BLOCKED` status is **expected** when no broker
snapshot is supplied; this does not make the workflow a failed code test. It
reports `no_broker_snapshot_provided`, with `live_broker_verified=false`,
`risk_certified=false`, and `orders_enabled=false`.

## Running locally with a broker-derived snapshot

```bash
python swing_paper_consolidated_evidence.py --snapshot local-snapshot.json --output risk-evidence.json
```

Do **not** commit account snapshots, credentials, or personal identifiers into
this public repository or CI artifacts. The JSON output intentionally contains
only aggregate counts and blocker codes, not broker credentials or positions
by symbol.

Snapshot keys: `account`, `positions`, `orders`, and `evidence`. Evidence
flags must be explicitly true to count as verified by the caller. Even when
all flags are true, an offline report never permits broker execution.

## Release criteria

An eventual live read-only risk certification requires a dedicated verified
PAPER account identity, complete paginated inventory, confirmed nested-order
relationships, reliable stop linkage and current pricing/units. These steps
have **not** been certified by this offline CI workflow. Automated order
creation and migrations remain outside the scope of this batch.

## Evidence artifact contract

The independent validator `swing_paper_evidence_validator.py` checks the
artifact after generation, not just the unit-test code. It requires disabled
execution and certification flags, a recognized evidence source, consistent
blocker counts, and source-specific blockers for missing or invalid snapshots.
A successful offline audit is never represented as live broker verification.

```bash
python swing_paper_evidence_validator.py risk-evidence.json --require-no-snapshot
```

`EVIDENCE_COMPLETE_NOT_AUTHORIZED` only means the caller supplied an offline
snapshot with its declared evidence flags; it is not a statement that broker
orders or protective stops were verified live. The test workflow deliberately
uses **no snapshot** and requires `BLOCKED`, while still succeeding if all
tests and reporting checks pass.

## Scenario evidence artifact

The companion `paper-scenario-evidence.json` records the outcome of ten
synthetic, credential-free audit scenarios, including an uncovered stock
position, invalid equity, missing inventory flags, and the expected missing
snapshot blocker. It contains scenario names, statuses, blocker counts, and
pass flags and aggregate pass counts only. Additional cases cover short options,
options allocation above the configured ten-percent cap, pending replacements,
and unpriced buy orders. It is not a copy of account data and is never a permission to
place orders. The consolidated workflow generates both artifacts automatically
on integration-branch changes.

The GitHub Actions **Summary** tab also displays an aggregate-only table of
synthetic scenarios, statuses, and blocker counts. It does not show symbols,
order IDs, broker snapshots, or account data. The summary explicitly states
that live broker verification and order execution remain disabled.

## Independent scenario artifact gate

The workflow runs `swing_paper_scenario_evidence_validator.py` against the
**generated** `paper-scenario-evidence.json` before artifact upload. This
checks all ten expected scenarios, unique names, accurate pass and blocker
counts, blocked risk cases, disabled execution and broker verification, and
an allowlisted aggregate-only row schema. A malformed or overclaiming artifact
fails CI rather than being published as a successful audit.

```bash
python swing_paper_scenario_evidence_validator.py paper-scenario-evidence.json
```

The validator also rejects any unexpected top-level fields (including account
or snapshot payloads) and enforces a deterministic missing-snapshot-first
scenario order. Regression tests cover both constraints.
