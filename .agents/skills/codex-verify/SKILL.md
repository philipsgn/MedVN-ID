---
name: codex-verify
description: Independent read-only code, test, and architecture cross-verification using local codex-cli (0.174.0+) before committing or releasing MedDeID-VN changes.
---

# Codex CLI Cross-Verification (`codex-verify`)

Use this skill as an **independent second-opinion gate** alongside `pytest` and `dciodvfy` to catch missed edge cases, fail-open bugs, VR overflows, PHI leaks, or spec drift before committing or releasing. It reduces defect risk; it does not replace automated tests or claim perfection.

## Pre-Flight & Sandbox Rule

- **Trigger Policy (Balanced):** Mandatory for core logic/tests (Stages 1–6, crypto, OCR, quarantine, API/listener) and `High`/`Critical` bug fixes; **skip** for minor doc edits, typos, or trivial config tweaks to save tokens.
- Verify local CLI availability if unsure: `codex --version` (verified against `codex-cli 0.174.0`).
- **Sandbox note (Antigravity):** `codex` requires network access and local `~/.codex` authentication. Invoke `codex` commands with `BypassSandbox: true` (and split them from file-prep or test commands).
- **Zero-PHI rule:** Never pass real patient PHI, secrets (`K_project`, `.env`), or raw hospital `.dcm` contents in Codex prompts.
- **Compact Handoff:** Include a 4-field brief in the prompt: (1) what changed, (2) target files, (3) tests run, (4) what to verify first.

## Verified Commands (`codex-cli 0.174.0`)

1. **Review uncommitted changes (default pre-commit gate):**
   ```powershell
   codex review --uncommitted "Review strictly against AGENTS.md and relevant docs/*.md. Check: fail-closed quarantine triggers, DICOM VR/length bounds (LO<=64, SH<=16, UI<=64), zero-PHI logging, negative/edge-case test coverage, and doc-sync completeness. List only concrete findings with file:line and severity."
   ```
2. **Review a specific commit or branch diff:**
   ```powershell
   codex review --commit <SHA>
   codex review --base main
   ```
3. **Read-only deep architecture / spec / release audit:**
   ```powershell
   codex exec -s read-only --ephemeral -C . "Audit <target paths> against AGENTS.md, docs/ARCHITECTURE_AND_PIPELINE.md, docs/DICOM_PROFILE_AND_CRYPTO.md, and docs/DATA_AND_COMPLIANCE.md. Report defects, spec mismatches, hype claims, or missing fail-closed checks with file:line."
   ```

## Mandatory Review Checklist (Include in Prompt)

- **Fail-closed safety:** Do low OCR confidence, residual 2nd-pass OCR text, unknown tags needing review, decode/validation errors, or audit write failures route to quarantine instead of silent emit?
- **DICOM & crypto invariants:** Whitelist-only tags, `PatientID` (`LO` ≤ 64), `AccessionNumber` (`SH` ≤ 16), UID `2.25.<dec>` (`UI` ≤ 64), deterministic date shift `k` from `HMAC-SHA256(K_project, PatientID)`, transfer syntax/photometric preservation.
- **Zero-PHI & anti-hype:** No raw PHI/secrets in logs, fixtures, or PostgreSQL audit rows; no banned claims ("guaranteed", "0% leak", "100% safe", "HIPAA compliant", unrun RSNA CTP).
- **Test quality:** Happy path + fail-closed negative tests + VR/pixel boundary tests using synthetic data only.
- **Doc-sync:** Did `docs/CHECKLIST.md`, `CHANGELOG.md`, affected specs, and `docs/BUG_LOG.md` (for bugs) stay in sync and `< 8,192` bytes?

## Triage & Feedback Loop

1. Treat Codex output as **technical review input** — verify every claim against actual code, specs, and tests before acting (do not apply blind fixes).
2. Classify each finding: `Confirmed Defect` | `False Positive` (note why) | `Out-of-Scope Follow-up`.
3. For every **Confirmed Defect**, branch into `.agents/workflows/03-fix-bug-and-sync-docs.md`: failing regression test → root-cause fix → verify (`pytest` + re-check) → log in `docs/BUG_LOG.md` + `CHANGELOG.md` + synced specs.
4. **Max-2-Loops Cap:** Allow at most 2 fix-and-reverify rounds on the same issue. If still failing after round 2, **stop and escalate** to the user with the concrete remaining defects.
5. Keep review notes concise and PHI-free. Never leave unresolved `Critical` or `High` defects unaddressed before committing.
