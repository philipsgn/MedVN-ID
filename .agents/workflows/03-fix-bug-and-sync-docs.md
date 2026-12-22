---
description: Diagnose and fix a bug with a regression test, root-cause entry in BUG_LOG.md, and full doc-sync.
---

# Workflow 03: Fix Bug and Sync Docs

**Rule:** A bug fix without a regression test **and** documentation updates is incomplete and must not be closed.

## Steps

1. **Read-First Gate:**
   - Read `AGENTS.md`, `docs/BUG_LOG.md` (check for related or recurring issues), and the spec doc owning the failing pipeline stage (see `.agents/rules/01-read-first-gate.md`).
2. **Reproduce with a Failing Regression Test:**
   - Build the smallest synthetic (zero-PHI) DICOM or fixture reproducing the failure.
   - Write a failing `pytest` regression test capturing the exact broken behavior.
   - Run `pytest <regression_test> -v` and confirm it fails as reported.
3. **Root-Cause Analysis (Do Not Patch Symptoms):**
   - Identify the exact pipeline stage (Ingest, Stage 1 Whitelist, Stage 2 Crypto, Stage 3 Pixel OCR/Redaction, Stage 4 Re-encode/Validate, Stage 5 Quarantine Gate, Stage 6 Audit/Output, API/UI, Infra).
   - Trace *why* existing checks or fail-closed logic missed it (e.g. missing VR guard, nested sequence skipped, transfer syntax altered, OCR threshold mis-calibrated, exception swallowed instead of quarantining).
   - Decide whether a leak/safety bug requires tightening quarantine defaults.
4. **Implement Minimal Fix:**
   - Fix the root cause cleanly while obeying all invariants in `.agents/rules/02-meddeid-safety-and-claims.md`.
   - Never bypass fail-closed quarantine just to make a test pass.
5. **Verify:**
   - Run the regression test and confirm PASS.
   - Run the full relevant test suite (plus DICOM validity check if output bytes/tags changed).
   - Check that no new PHI leaks into logs or audit outputs.
   - For **High/Critical**, safety, or PHI-related fixes, run a read-only **Codex Cross-Verify** pass via `.agents/skills/codex-verify/SKILL.md` (`codex review --uncommitted`) and resolve confirmed findings before Doc-Sync.
   - **Max-2-Loops Cap:** After 2 failed fix/re-verify rounds on the same issue, **stop immediately** and escalate to the user with the root-cause hypothesis and failing output.
6. **Mandatory Doc-Sync (Do Not Skip):**
   - Append a new entry to `docs/BUG_LOG.md` with: `BUG-NNN`, date, severity, stage, symptom, root cause, fix summary, regression test path, and docs updated.
   - Add a bullet under `[Unreleased] -> Fixed` in `CHANGELOG.md` referencing `BUG-NNN`.
   - Update every affected spec in `docs/` (`ARCHITECTURE_AND_PIPELINE.md`, `DICOM_PROFILE_AND_CRYPTO.md`, `BENCHMARK_PROTOCOL.md`, or `DATA_AND_COMPLIANCE.md`) so the doc reflects the corrected behavior and prevents recurrence.
   - Add an ADR in `docs/DECISIONS.md` if the fix changed an architectural trade-off or threshold rule.
   - Verify all edited `.md` files remain `< 8,192` bytes.
7. **Atomic Commit:**
   - Commit fix + regression test + `docs/BUG_LOG.md` + `CHANGELOG.md` + synced specs together (e.g., `fix(pixel): quarantine frame on 2nd-pass OCR error (BUG-001)`).
8. **5-Line Report & Loop Back to Next Cycle:**
   - Close with a **5-Line Task Completion Report**: (1) What changed, (2) Test / Codex verdict, (3) Docs synced, (4) Action/approval needed, (5) Next step.
   - Re-read updated `docs/CHECKLIST.md` and `docs/BUG_LOG.md`, then return to `.agents/workflows/01-read-and-plan.md` to plan the next task (or hand off to `.agents/workflows/04-verify-and-release.md` when a milestone is complete).
