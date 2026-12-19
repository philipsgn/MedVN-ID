---
description: Implement a planned MedDeID-VN feature using TDD, fail-closed checks, and mandatory doc-sync.
---

# Workflow 02: Implement Feature (TDD)

Run this workflow only after completing `.agents/workflows/01-read-and-plan.md`.

## Steps

1. **Re-confirm Target Spec & Invariants:**
   - Verify exact function/profile contracts from the approved plan and relevant `docs/*.md` file.
   - Ensure changes stay scoped to the current task.
2. **RED — Write Failing Tests First:**
   - Add unit tests covering:
     - Happy path behavior (deterministic output with fixed seed / fixed `K_project`).
     - **Fail-closed path** (invalid input, low OCR confidence, residual 2nd-pass text, unknown tag, decode error -> quarantine, never silent emit).
     - **Boundary invariants** (e.g. `AccessionNumber` ≤ 16 chars, `PatientID` ≤ 64 chars, UID `2.25.<dec>` ≤ 64 chars, compressed/multi-frame pixel round-trip, Vietnamese diacritics).
     - Synthetic data only — zero real PHI.
   - Run `pytest <target_test> -v` and confirm it fails for the expected reason.
3. **GREEN — Implement Minimal Code:**
   - Write the smallest clean module/change that satisfies the spec and passes tests.
   - Never log raw PHI tag values, patient names, raw IDs, or `K_project` secrets.
   - Keep functions focused and modular.
4. **REFACTOR & Re-Verify:**
   - Remove duplication without changing behavior.
   - Run relevant checks: `pytest`, linter/formatter (`ruff` / `mypy` when configured), and DICOM validity checks (`pydicom` re-read / `dciodvfy` when pixel or header serialization changes).
   - **If verification reveals a bug outside the current unit scope, branch immediately to `.agents/workflows/03-fix-bug-and-sync-docs.md`.**
5. **Mandatory Doc-Sync** (per `.agents/rules/03-doc-sync-after-changes.md`):
   - Tick completed item(s) in `docs/CHECKLIST.md`.
   - Update impacted spec(s) in `docs/` if behavior, config, or interfaces changed.
   - Add an ADR in `docs/DECISIONS.md` if a notable design decision was made.
   - Add an entry under `[Unreleased] -> Added/Changed` in `CHANGELOG.md`.
   - Confirm every modified `.md` file remains `< 8,192` bytes.
6. **Atomic Commit:**
   - Stage only task-related code, tests, and synced docs.
   - Commit with a conventional message (e.g., `feat(crypto): enforce SH<=16 truncation for AccessionNumber`).
7. **Loop Back to Next Cycle:**
   - Re-read updated `docs/CHECKLIST.md` and `docs/BUG_LOG.md`, then return to `.agents/workflows/01-read-and-plan.md` for the next task (or hand off to `.agents/workflows/04-verify-and-release.md` when a milestone is complete).
