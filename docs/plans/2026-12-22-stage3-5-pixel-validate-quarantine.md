# Stage 3–5 Implementation Plan: Pixel Redaction, Validation & Quarantine Gate

## Goal
Implement and unit-test **Stage 3** (`src/meddeid_vn/pixel.py`), **Stage 4** (`src/meddeid_vn/validate.py`), and **Stage 5** (`src/meddeid_vn/quarantine.py`) using TDD, grounded in `docs/ARCHITECTURE_AND_PIPELINE.md`, `docs/DICOM_PROFILE_AND_CRYPTO.md`, and `.agents/skills/dicom-deid-guard/SKILL.md`.

## Contracts & Safety Rules
- **Stage 3 (`pixel.py`):**
  - `OcrEngine` Protocol (`detect(frame: NDArray[Any]) -> list[OcrDetection]`) + lazy `RapidOcrAdapter`.
  - Vietnamese PHI regex helper (`match_vietnamese_phi_patterns`) recognizing 12-digit **CCCD**, 15-char **thẻ BHYT**, DOB (`DD/MM/YYYY`), and Vietnamese labels (`Họ và tên`, `Ngày sinh`, `Mã BN`) — returns **category names only**, never raw text.
  - Modality ROI: Ultrasound uses `SequenceOfUltrasoundRegions` `(0018,6011)` (active scan zones = peripheral strips outside diagnostic box); CXR/2D defaults to border strips (12% margins) or full image in `strict_full_image=True` mode.
  - Safe-mode redacts **every** detected text box inside active ROI (zero-fill matching dtype), preserving frame count, shape, dtype, and `PhotometricInterpretation`.
  - Mandatory **2nd-pass OCR** after redaction; low confidence or residual text sets `BurnedInAnnotation="YES"` and emits quarantine reason.
- **Stage 4 (`validate.py`):**
  - In-memory `pydicom.dcmwrite` / `dcmread` round-trip check verifying readability, pixel shape/dtype, `PhotometricInterpretation`, `TransferSyntaxUID`, and mandatory `(0012,0062)`/`(0012,0063)` markers. Optional `dciodvfy` subprocess hook when requested and installed.
- **Stage 5 (`quarantine.py`):**
  - Single fail-closed choke point (`evaluate_quarantine_gate`, `run_deid_pipeline`).
  - Rejects non-2D modalities (`CT`, `MR`, etc.) with `UNSUPPORTED_MODALITY`, invalid keys with `MISSING_OR_INVALID_KEY`, VR errors with `VR_LENGTH_OVERFLOW`, and any Stage 1–4 trigger.
  - Emits `(None, PipelineResult(QUARANTINE, ...), audit_records)` whenever any trigger fires.
  - All `AuditRecord` entries are strictly PHI-free (`extra="forbid"`).

## Files
- Modify: `pyproject.toml` (move `numpy>=1.26` to core dependencies)
- Create: `src/meddeid_vn/pixel.py`, `src/meddeid_vn/validate.py`, `src/meddeid_vn/quarantine.py`
- Test: `tests/test_pixel.py`, `tests/test_validate.py`, `tests/test_quarantine.py`

## Verification & Doc-Sync
- `uv run pytest -v`, `uv run ruff check .`, `uv run mypy src tests`
- `codex-verify` temporarily skipped per user instruction (workspace out of credits)
- Sync `docs/CHECKLIST.md`, `CHANGELOG.md`, and run `< 8 KB` / link / anti-hype audit
