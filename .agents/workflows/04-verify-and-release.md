---
description: End-to-end verification, PHI/anti-hype audit, benchmark check, and release checklist gate.
---

# Workflow 04: Verify and Release

Run this workflow before tagging a milestone, publishing a demo, or sharing portfolio metrics.

## Steps

1. **Automated Test & Lint Gate:**
   - Run full `pytest` suite (including HMAC, date-shift, UID, VR/length bounds, compressed/multi-frame DICOM, and fail-closed quarantine tests).
   - Confirm CI workflow is green and lint/type checks pass.
2. **Benchmark & Metric Evidence Gate:**
   - Confirm reported numbers come from actual repo runs with fixed seeds and independent ground truth (`docs/BENCHMARK_PROTOCOL.md`).
   - Verify **every** number lists: Clopper-Pearson 95% CI, sample size, unit of analysis, dataset, and hardware spec (for CPU latency/throughput).
   - Verify real baseline runs (`dicom-anonymizer`, `deid`) and ablations are present; confirm RSNA CTP is **not** claimed unless actually executed.
   - Confirm failure analysis gallery includes visual error examples (blurry text, rib overlap, unusual font, diacritic OCR errors).
3. **Safety, PHI & Anti-Hype Audit:**
   - Scan repo files, sample fixtures, and logs for accidental real PHI, secrets (`K_project`, `.env`), or `.dcm`/`.parquet` artifacts.
   - Search docs and README for banned phrases: "guaranteed", "0% leak", "100% safe", "HIPAA compliant", "complies with Decree 13".
   - Confirm disclaimer banner text matches `docs/DATA_AND_COMPLIANCE.md`.
4. **Reproducibility Gate:**
   - Test single-command Docker Compose startup (CLI/API/Streamlit/PostgreSQL/MinIO/Redis) on synthetic demo data.
   - Confirm public demo accepts only synthetic/redistributable data and enforces the 15-min in-memory auto-delete TTL.
5. **Codex Architecture & Release Audit:**
   - Run a read-only audit with `.agents/skills/codex-verify/SKILL.md` (`codex exec -s read-only --ephemeral -C .`) against `.agents/skills/meddeid-architecture-review/SKILL.md` checklists (pipeline boundaries, audit-log hygiene, demo TTL, 95% CI reporting, anti-hype wording).
   - Triage every finding; route confirmed defects through `.agents/workflows/03-fix-bug-and-sync-docs.md`.
6. **Documentation Size & Link Audit:**
   - Confirm every `.md` file in the repo is `< 8,192` bytes (`context-mode` safe).
   - Confirm all internal relative links resolve cleanly.
7. **Checklist & Changelog Finalization:**
   - Audit every section of `docs/CHECKLIST.md` — ensure no unverified item is marked `[x]`.
   - Move `[Unreleased]` entries into a versioned release section in `CHANGELOG.md` and note open limitations.
