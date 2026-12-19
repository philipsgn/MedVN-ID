---
trigger: always_on
description: Enforces reading AGENTS.md, checklist, and task-specific docs before planning, editing, or fixing bugs.
---

# Rule 01: Mandatory Read-First Gate

Never propose a plan, write code, modify configuration, or fix a bug from memory. Read the governing docs first, in order:

1. `AGENTS.md` — hard invariants, AI pipeline, doc-sync contract.
2. `docs/CHECKLIST.md` — current deliverables, status, cut priorities.
3. Task-specific docs from the routing table below.
4. `docs/DECISIONS.md` and `docs/BUG_LOG.md` — avoid reversing settled ADRs or reintroducing fixed bugs.

## Task-to-Doc Routing Table

| Task Type | Required Docs to Read Before Acting |
| --- | --- |
| Metadata, whitelist, SR, Private/Overlay/Curve tags | `docs/DICOM_PROFILE_AND_CRYPTO.md`, `docs/DATA_AND_COMPLIANCE.md` |
| Crypto linkage, HMAC, date-shift, UID, key rotation | `docs/DICOM_PROFILE_AND_CRYPTO.md`, `docs/DECISIONS.md` |
| Pixel OCR, Vietnamese regex, redaction, 2nd-pass check | `docs/ARCHITECTURE_AND_PIPELINE.md`, `docs/BENCHMARK_PROTOCOL.md` |
| Pipeline stages, quarantine, C-STORE, API, UI, Docker | `docs/ARCHITECTURE_AND_PIPELINE.md`, `docs/CHECKLIST.md` |
| Benchmarks, baselines, ablations, metrics, 95% CI | `docs/BENCHMARK_PROTOCOL.md`, `docs/DATA_AND_COMPLIANCE.md` |
| Legal wording, disclaimer banner, data licensing | `docs/DATA_AND_COMPLIANCE.md`, `README.md` |
| Bug fix / regression | `docs/BUG_LOG.md` + the spec doc owning the failing stage |
| Verification / release | `docs/CHECKLIST.md`, `docs/BENCHMARK_PROTOCOL.md`, `CHANGELOG.md` |

## Conflict Resolution

- If code disagrees with a spec doc, **do not silently pick one**: determine whether the code has a bug or the spec is outdated, fix the mismatch, and sync the docs via `.agents/rules/03-doc-sync-after-changes.md`.
- If a requirement is ambiguous across docs, stop and ask before inventing behavior.
