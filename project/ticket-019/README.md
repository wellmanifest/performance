# Ticket 019: Add read-only DockURI v1 catalog and live conformance tests for Performance standard

- **ID**: ticket-019
- **Owner**: unresolved:human
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-29

## Goal and scope

Add a closed, read-only DockURI v1 catalog at `src/dockuri.json` describing 6 existing
pure/read `wellmanifest/performance` operations and zero-skip live-invocation conformance
tests at `tests/test_dockuri_manifest.py`.

Non-goals: modifying `src/*.py`, `docs/*`, or legacy worktrees `ticket-014`/`016`/`017`,
or granting `execution_authority` / `acceptance_granted`.

## Acceptance criteria

- [x] AC-01: `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v` passes with zero skips and live-invokes all 6 registered DockURI operations.
- [x] AC-02: `PYTHONDONTWRITEBYTECODE=1 ./project/governance-check.sh` reports `GOV-PASS` with zero errors.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.

<!-- ticket-radar:start -->
## Ticket Radar

Initial planned-scope estimate; advisory only, not execution or merge approval.

| Measure | Initial assessment |
| --- | --- |
| Impact score | 52/100 |
| Complexity | M |
| Estimated effort | 51 min |
| Planning budget | 30 min |
| Split recommended | yes |

Diagnostics: RADAR-ACCEPTANCE-MISSING, RADAR-BUDGET-EXCEEDED.
<!-- ticket-radar:end -->
