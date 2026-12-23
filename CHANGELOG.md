# Changelog

All notable changes to **MedDeID-VN** are documented in this file.
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added
- **Repository governance & AI agent rules:**
  - `AGENTS.md` as Single Source of Truth (Read-First Gate, safety invariants, AI pipeline, doc-sync contract).
  - `CLAUDE.md` pointer to `AGENTS.md`.
  - `.agents/rules/01-read-first-gate.md`, `02-meddeid-safety-and-claims.md`, `03-doc-sync-after-changes.md` (always-on rules).
  - `.agents/workflows/01-read-and-plan.md`, `02-implement-feature-tdd.md`, `03-fix-bug-and-sync-docs.md`, `04-verify-and-release.md`.
  - `.agents/skills/codex-verify/SKILL.md`, `dicom-deid-guard/SKILL.md`, and `meddeid-architecture-review/SKILL.md` (zero-bloat workspace skills shared by Antigravity & Codex).
- **Core modular documentation (`< 8 KB` per file):**
  - `README.md` with disclaimer banner, central claim, metrics table, and 6-stage pipeline overview.
  - `docs/CHECKLIST.md` tracking governance, documentation, implementation deliverables, release gates, and cut priority order.
  - `docs/ARCHITECTURE_AND_PIPELINE.md` defining the 6-stage DICOM pipeline, infra, Streamlit views, and AI engineering workflow pipeline.
  - `docs/DICOM_PROFILE_AND_CRYPTO.md` specifying whitelist tags, element-class matrix, HMAC-SHA256 linkage, date shift, UID remapping, and key management.
  - `docs/BENCHMARK_PROTOCOL.md` defining datasets, baselines, ablations, Clopper-Pearson 95% CI metrics, completion criteria, and failure analysis gallery.
  - `docs/DATASET_CHECKLIST.md` listing datasets, lung masks, disjoint Vietnamese font packs, and baseline/OCR tools to download locally.
  - `docs/DATA_AND_COMPLIANCE.md` covering data statement, licensing, Nghị định 13/2023/NĐ-CP wording, banner text, and limitations.
  - `docs/DECISIONS.md` recording `ADR-001` through `ADR-006`.
  - `docs/BUG_LOG.md` initialized with structured bug-fix and doc-sync ledger template.
- **Repository hygiene:**
  - `.gitignore` excluding the local multi-project proposal file, secrets, Python artifacts, and raw/output medical imaging data.
- **Phase 1 scaffold & CI (`Python 3.12` + `uv`):**
  - `.python-version`, `pyproject.toml`, `uv.lock`, and `.env.example` (placeholders only; optional extras for `dev`, `codecs`, `ocr`, `service`, `benchmarks`).
  - `profiles/vn_strict_v1.yaml` versioned whitelist-only de-identification profile (`vn_strict_v1@1.0.0`).
  - Foundation package `src/meddeid_vn/` (`__init__.py`, `config.py`, `models.py`, `cli.py`) enforcing VR length constants, PHI-free `AuditRecord` (`extra="forbid"`), and fail-closed `PipelineResult` validation.
  - `tests/test_foundation.py` (6 synthetic unit tests covering profile, date-shift bounds, VR limits, PHI-free audit schema, fail-closed `PipelineResult`, and CLI).
  - `.github/workflows/ci.yml` running `ruff`, `mypy --strict`, `pytest`, and `< 8 KB` Markdown gate.
  - `docs/plans/2026-12-22-phase1-scaffolding-ci.md`.
- **Stage 1–2 core engines (TDD):**
  - `src/meddeid_vn/metadata.py` (`filter_metadata`, `MetadataReport`) enforcing recursive whitelist filtering, dropping Private/Overlay `60xx`/Curve `50xx`/Icon `0088,0200`/free-text/unlisted tags, scrubbing File Meta, preserving `PixelData` & US ROI geometry tags, setting `(0012,0062)`/`(0012,0063)`, and emitting `UNKNOWN_TAG_REVIEW` for review-required tags.
  - `src/meddeid_vn/crypto.py` (`apply_crypto_linkage`, `CryptoReport`, `load_project_key`, `validate_project_key`, HMAC ID/date-shift/UID helpers) enforcing `LO` ≤ 64, `SH` ≤ 16, `2.25.<dec>` ≤ 64, consistent negative day shifts, and secret-free error messages.
  - `tests/test_metadata.py` (5 tests) and `tests/test_crypto.py` (6 tests), plus `docs/plans/2026-12-22-stage1-2-metadata-crypto.md`.
  - Updated `profiles/vn_strict_v1.yaml` with `SequenceOfUltrasoundRegions` child geometry tags and `ProfileConfig.review_required_tags` in `src/meddeid_vn/config.py`.
- **Stage 3–5 core engines (TDD):**
  - Moved `numpy>=1.26` into core dependencies in `pyproject.toml` and updated `uv.lock`.
  - `src/meddeid_vn/pixel.py` (`OcrEngine`, lazy `RapidOcrAdapter`, `match_vietnamese_phi_patterns`, `compute_active_rois`, `redact_burned_in_text`, `PixelReport`) with US `(0018,6011)` peripheral ROIs, 12% CXR border / strict full-image mode, safe-mode zero-fill redaction, multi-frame support, and mandatory 2nd-pass OCR verification.
  - `src/meddeid_vn/validate.py` (`validate_dicom_output`, `ValidationReport`) verifying in-memory round-trip, transfer syntax, photometric interpretation, pixel shape/dtype, mandatory `(0012,0062)`/`(0012,0063)` markers, and optional `dciodvfy` execution.
  - `src/meddeid_vn/quarantine.py` (`evaluate_quarantine_gate`, `run_deid_pipeline`, `ALLOWED_2D_MODALITIES`) enforcing fail-closed Stage 5 gating and PHI-free `AuditRecord` output.
  - `tests/test_pixel.py` (6 tests), `tests/test_validate.py` (3 tests), `tests/test_quarantine.py` (5 tests), and `docs/plans/2026-12-22-stage3-5-pixel-validate-quarantine.md`.
- **Stage 6 & real `RapidOCR` check (TDD):**
  - `src/meddeid_vn/audit.py` (`AuditSink`, `JsonlAuditSink`, `BatchSummary`, `export_batch_report`, fail-closed `process_dicom_file` auditing before emit and hashing filenames).
  - `src/meddeid_vn/cli.py` (`run` batch subcommand with `--ocr {rapidocr,noop}`, `--strict-full-image`, `--run-dciodvfy`).
  - `_to_uint8_ocr_frame` in `src/meddeid_vn/pixel.py` + `tests/test_audit_cli.py` (5 tests) + `tests/test_real_ocr_integration.py` (verified on bundled `pydicom` `US` DICOM `examples_rgb_color.dcm`).

### Changed
- Closed the AI engineering workflow feedback loop in `AGENTS.md`, `docs/ARCHITECTURE_AND_PIPELINE.md`, `.agents/workflows/02-implement-feature-tdd.md`, and `.agents/workflows/03-fix-bug-and-sync-docs.md` (`Read-First -> Plan -> Execute (TDD) -> Test & Verify -> [Bug? -> Fix] -> Doc-Sync -> Atomic Commit -> Loop Back`).
- Added `docs/DATASET_CHECKLIST.md` routing to `AGENTS.md` Read-First Gate, `README.md`, and `docs/CHECKLIST.md`.
- Verified official dataset names, URLs, and licenses in `docs/DATASET_CHECKLIST.md` (`Pseudo-PHI-DICOM-Data`, `COVID-19-AR`, `MIDRC-RICORD-1c` as CC BY-NC 4.0, `BREAST-LESIONS-USG`, `B-MODE-AND-CEUS-LIVER`, `pydicom-data`, `NIH ChestX-ray14`, `NLM-MontgomeryCXRSet`, `dicom3tools`/`dciodvfy`, `KitwareMedical/dicom-anonymizer`, `pydicom/deid`) and converted items to interactive GitHub checkboxes.
- Wired the read-only Codex CLI Cross-Verification Gate (`codex-cli 0.174.0`) into `AGENTS.md`, `docs/ARCHITECTURE_AND_PIPELINE.md`, and `.agents/workflows/02`–`04`, recorded as `ADR-006`, and synced `README.md` and `docs/CHECKLIST.md`.
- Added 4 zero-token-bloat reliability guardrails and Balanced `codex-verify` trigger policy across `AGENTS.md`, `.agents/rules/02-meddeid-safety-and-claims.md`, `.agents/skills/codex-verify/SKILL.md`, `.agents/workflows/02`–`03`, and `docs/ARCHITECTURE_AND_PIPELINE.md` (Max-2-Loops cap, 5-line report & compact 4-field handoff, data-vs-instruction/ask-first/no-fabricated-runs hygiene, and Top-5 pipeline failure guards).

### Fixed
- Updated `.agents/skills/codex-verify/SKILL.md` for verified `codex-cli 0.174.0` behavior: removed positional `[PROMPT]` from `codex review --uncommitted` and piped `"" |` into `codex exec` on Windows PowerShell so stdin closes cleanly.
