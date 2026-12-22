# AGENTS.md — MedDeID-VN Single Source of Truth

This file governs **all** AI coding agents working in this repository (Antigravity, OpenAI Codex, Claude Code, and contributors). Keep every `.md` file under **8,192 bytes (8 KB)** so context-limited readers never truncate critical instructions.

> **Safety Notice:** MedDeID-VN handles medical de-identification logic. It is research and operational-support tooling — not a diagnostic device and not a certified legal compliance product. Before any clinical use, legal review under **Nghị định 13/2023/NĐ-CP** and current Vietnamese personal data protection law is required.

---

## 1. Mandatory Read-First Gate

Before drafting a plan, editing any file, writing code, or fixing a bug, **read in this exact order**:

1. `AGENTS.md` (this file)
2. `docs/CHECKLIST.md` (current project status & required deliverables)
3. Task-relevant specification(s) in `docs/`:
   - Pipeline, services, UI, or infra -> `docs/ARCHITECTURE_AND_PIPELINE.md`
   - Tags, whitelist, SR, HMAC, date-shift, UID, keys -> `docs/DICOM_PROFILE_AND_CRYPTO.md`
   - Datasets, baselines, ablations, metrics, CI -> `docs/BENCHMARK_PROTOCOL.md`
   - Datasets, downloads, masks, fonts, splits -> `docs/DATASET_CHECKLIST.md`
   - Licensing, legal wording, banner, limitations -> `docs/DATA_AND_COMPLIANCE.md`
4. `docs/DECISIONS.md` (active ADRs) and `docs/BUG_LOG.md` (known/historical bugs)

If a task touches two domains, read both specs. Never guess a DICOM VR limit, crypto format, quarantine rule, or metric definition.

---

## 2. Hard Project Invariants

1. **Fail-Closed by Default:** When uncertain, quarantine the study for manual review; never emit it. Triggers: low OCR confidence, text remaining on 2nd-pass OCR, unknown non-whitelisted tags needing review, or invalid/corrupt output file.
2. **Whitelist-Only Metadata:** Retain only tags approved in the active profile. All other tags (including private, overlay `60xx`, curve `50xx`, icon `0088,0200`, nested sequences, free text) are stripped unless explicitly allowed.
3. **Zero PHI Anywhere:** Never commit, log, cache in demo outputs, or include real patient PHI in git, unit tests, audit logs (PostgreSQL), screenshots, or public demos. Demo uses synthetic/redistributable data only.
4. **DICOM VR & Length Bounds:**
   - `PatientID` (`LO`): max 64 chars
   - `AccessionNumber` (`SH`): max 16 chars
   - Remapped UIDs (`2.25.<decimal>`): max 64 chars
   - Preserve transfer syntax and photometric interpretation on compressed / multi-frame outputs.
5. **Anti-Hype Claim Discipline:** Never write "guaranteed", "0% leak", "100% safe", or "HIPAA / legally compliant" as claims. Report metrics with **Clopper-Pearson 95% CI**, sample size, and unit of analysis. Never claim comparison with RSNA CTP unless RSNA CTP was actually executed.
6. **2D Scope Boundary:** Scope is X-ray, ultrasound, and 2D images. Do not claim protection against 3D craniofacial re-identification.
7. **One-Command Reproducibility:** Implementation changes must keep fixed seeds, automated tests, and single-command Docker execution working.

---

## 3. AI Engineering Pipeline

Every non-trivial change runs as a continuous closed loop:

`Read-First Gate` -> `Plan` -> `Execute (TDD)` -> `Test & Verify` -> `Codex Cross-Verify (codex-verify)` -> `[Bug? -> Repro Test + Fix]` -> `Doc-Sync` -> `Atomic Commit` -> `Loop back to Read-First & Plan Next Cycle`

Use the repository workflows matching your task:

- **Plan a task:** `.agents/workflows/01-read-and-plan.md`
- **Build a feature:** `.agents/workflows/02-implement-feature-tdd.md`
- **Fix a bug:** `.agents/workflows/03-fix-bug-and-sync-docs.md`
- **Verify / release:** `.agents/workflows/04-verify-and-release.md`

- **Balanced `codex-verify` Trigger (Token-Aware):** Mandatory for core logic/tests (Stages 1–6, crypto, OCR, quarantine, API/listener) and `High`/`Critical` bug fixes; **skip** for minor doc edits, typos, or trivial config tweaks.
- **Max-2-Loops Cap:** If tests or `codex-verify` fail twice in a row on the same issue, **stop immediately** and escalate to the user with the remaining failure details (no blind retry loops).
- **5-Line Task Completion Report:** Close each non-trivial task with 5 concise lines: (1) What changed, (2) Test / Codex verdict, (3) Docs synced, (4) Action/approval needed from user, (5) Next step.

---

## 4. Bug-Fix & Doc-Sync Contract

Fixing code **without** updating documentation is an incomplete task. Every bug fix MUST deliver:

1. A failing regression test that reproduces the bug (passing after the fix).
2. A minimal fix that respects all invariants above.
3. A new structured entry in `docs/BUG_LOG.md` (ID, date, severity, stage, symptom, root cause, fix, regression test, docs updated).
4. An entry under `[Unreleased]` in `CHANGELOG.md`.
5. Updates to every affected spec in `docs/` (`ARCHITECTURE_AND_PIPELINE.md`, `DICOM_PROFILE_AND_CRYPTO.md`, `BENCHMARK_PROTOCOL.md`, `DATA_AND_COMPLIANCE.md`) and a new ADR in `docs/DECISIONS.md` if system behavior or a design trade-off changed.

---

## 5. Rules & Workflows Index

Both Antigravity (auto-loaded) and Codex / other agents (manual read via this index) share the exact same files:

**Always-On Rules (`.agents/rules/`):**
- `.agents/rules/01-read-first-gate.md` — mandatory doc routing before editing
- `.agents/rules/02-meddeid-safety-and-claims.md` — fail-closed, anti-hype, zero-PHI, VR/crypto invariants
- `.agents/rules/03-doc-sync-after-changes.md` — Definition of Done & doc-update enforcement

**Workflows (`.agents/workflows/`):**
- `.agents/workflows/01-read-and-plan.md`
- `.agents/workflows/02-implement-feature-tdd.md`
- `.agents/workflows/03-fix-bug-and-sync-docs.md`
- `.agents/workflows/04-verify-and-release.md`

**Workspace Skills (`.agents/skills/`, shared by Antigravity & Codex):**
- `.agents/skills/codex-verify/SKILL.md` — read-only `codex-cli` cross-verification gate
- `.agents/skills/dicom-deid-guard/SKILL.md` — Stage 1–5 DICOM/crypto/OCR safety checklist
- `.agents/skills/meddeid-architecture-review/SKILL.md` — architecture, audit-log, demo & claims review
*(Reuse globally installed `superpowers` and `gravitas` skills — do not duplicate.)*

---

## 6. Language & Formatting

- Technical docs, rules, workflows, and code comments: **English** (clear, concise, portfolio-ready).
- Vietnamese regulatory terms and PHI patterns: keep exact Vietnamese forms (**Nghị định 13/2023/NĐ-CP**, **CCCD**, **thẻ BHYT**, Vietnamese diacritics in OCR specs).
- Prefer small, single-responsibility docs and code modules; keep every `.md` file under 8,192 bytes.
