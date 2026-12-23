# Stage 6 & Real OCR Plan: Audit Sink, Batch CLI & `RapidOCR` Check

## Goal
Close Core Engine **Stage 6** (`src/meddeid_vn/audit.py`, `meddeid-vn run` in `src/meddeid_vn/cli.py`), normalize `uint16`/`int16` DICOM frames for `RapidOcrAdapter`, install `--extra ocr`, and verify real `RapidOCR` detection/redaction on a public `pydicom` 2D DICOM file.

## Contracts
- **`audit.py`:**
  - `AuditSink` Protocol + `JsonlAuditSink` (PHI-free `AuditRecord` JSON lines).
  - `BatchSummary` (`extra="forbid"`, counts + `reason_counts`, zero PHI).
  - `export_batch_report(results, output_path, profile_version) -> BatchSummary`.
  - `process_dicom_file(...) -> PipelineResult`: fail-closed read → `run_deid_pipeline` → write audit **before** emitting → write `<hashed_case_id>.dcm` or `<hashed_case_id>.quarantine.json`. If audit write fails, abort emit and return `QUARANTINE` (`AUDIT_WRITE_FAILED`).
- **`cli.py`:**
  - `meddeid-vn run` accepting file or recursive directory input, `--profile`, `--output-dir`, `--quarantine-dir`, `--audit-log`, `--report`, `--ocr {rapidocr,noop}`, `--strict-full-image`, `--run-dciodvfy`. Never prints raw PHI or `K_project`.
- **`pixel.py`:**
  - `_to_uint8_ocr_frame` safely normalizes non-`uint8` frames (`max == min` guarded) before calling `RapidOCR`.

## Verification & Doc-Sync
- `tests/test_audit_cli.py` (TDD RED→GREEN) + `tests/test_real_ocr_integration.py` (uses `importorskip` so CI without `--extra ocr` stays green while local runs execute real `RapidOCR`).
- `uv run pytest -v`, `uv run ruff check .`, `uv run mypy src tests`.
- `codex-verify` skipped per user instruction (credits exhausted).
- Sync `docs/CHECKLIST.md` & concise `CHANGELOG.md` (`< 8 KB` guard).
