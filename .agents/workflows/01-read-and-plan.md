---
description: Read-First Gate, scope verification, and implementation plan drafting for any new MedDeID-VN task.
---

# Workflow 01: Read and Plan

Use this workflow before starting any new feature, refactor, benchmark run, or infrastructure change.

## Steps

1. **Execute the Read-First Gate** (per `.agents/rules/01-read-first-gate.md`):
   - Read `AGENTS.md`.
   - Read `docs/CHECKLIST.md`.
   - Read all task-relevant specs in `docs/` (`ARCHITECTURE_AND_PIPELINE.md`, `DICOM_PROFILE_AND_CRYPTO.md`, `BENCHMARK_PROTOCOL.md`, `DATA_AND_COMPLIANCE.md`).
   - Read `docs/DECISIONS.md` and `docs/BUG_LOG.md`.
2. **Check Scope & Non-Negotiables:**
   - Confirm the task belongs to **MedDeID-VN** (2D DICOM scope, standalone tool).
   - Check the cut-priority list in `docs/CHECKLIST.md` so core gates (fail-closed, CI, leak tests, limitations, one-command run) are never displaced.
   - Verify whether an existing ADR constrains the design.
3. **Inspect Existing Code & Tests:**
   - Locate exact target modules, profiles, and test files. Do not guess filenames or signatures.
   - Note any discrepancy between existing code and `docs/*.md`.
4. **Draft a Bite-Sized Plan:**
   - Save the plan to `docs/plans/YYYY-MM-DD-<topic>.md` (keep `< 8 KB`).
   - Include: Goal, Specs consulted, Files to create/modify, Exact interfaces/signatures, Test cases (happy path + fail-closed + boundary VR/pixel cases), Doc-Sync list, and Verification commands.
5. **Safety & Claims Review:**
   - Check plan against `.agents/rules/02-meddeid-safety-and-claims.md`:
     - Fail-closed quarantine path explicitly tested?
     - Zero real PHI in fixtures/logs/demos?
     - No banned hype wording or unrun RSNA CTP claims?
6. **Confirm & Hand Off:**
   - Present the plan summary for user approval if architectural decisions or trade-offs are open.
   - Once approved, transition to `.agents/workflows/02-implement-feature-tdd.md`.
