# Changelog

All notable changes to **MedDeID-VN** are documented in this file.
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added
- **Governance & AI agents:** `AGENTS.md`, `CLAUDE.md`, `.agents/rules/` (01–03), `.agents/workflows/` (01–04), `.agents/skills/` (`codex-verify`, `dicom-deid-guard`, `meddeid-architecture-review`), and `.gitignore`.
- **Modular specs (`< 8 KB` each):** `README.md`, `docs/CHECKLIST.md`, `docs/ARCHITECTURE_AND_PIPELINE.md`, `docs/DICOM_PROFILE_AND_CRYPTO.md`, `docs/BENCHMARK_PROTOCOL.md`, `docs/DATASET_CHECKLIST.md`, `docs/DATA_AND_COMPLIANCE.md`, `docs/DECISIONS.md` (`ADR-001`–`006`), `docs/BUG_LOG.md`.
- **Phase 1 scaffold & CI (`Python 3.12` + `uv`):** `.python-version`, `pyproject.toml`, `uv.lock`, `.env.example`, `profiles/vn_strict_v1.yaml` (incl. US ROI geometry tags), `src/meddeid_vn/` (`config.py`, `models.py`, `cli.py`), `tests/test_foundation.py`, `.github/workflows/ci.yml`.
- **Core pipeline Stages 1–6 (TDD, 37 tests):**
  - Stage 1 `metadata.py`: recursive whitelist, drops Private/`60xx`/`50xx`/`0088,0200`/free-text/File Meta, sets `0012,0062`/`0012,0063`, `UNKNOWN_TAG_REVIEW`.
  - Stage 2 `crypto.py`: `HMAC-SHA256` (`LO`≤64, `SH`≤16), consistent negative day shift `k`, `2.25.<dec>` UIDs ≤64, secret-free key validation.
  - Stage 3 `pixel.py`: US `(0018,6011)`/CXR border/strict ROIs, VN regex (CCCD/BHYT/DOB/labels), `uint8` normalization + `RapidOcrAdapter`, safe-mode zero-fill, multi-frame, 2nd-pass OCR.
  - Stage 4 `validate.py`: in-memory `dcmwrite`/`dcmread`, shape/dtype/photometric/transfer syntax/markers, optional `dciodvfy`.
  - Stage 5 `quarantine.py`: fail-closed gate, 2D modality guard, Stages 1–5 orchestrator.
  - Stage 6 `audit.py` + `cli.py run`: PHI-free `JsonlAuditSink` (audit before emit), hashed filenames, `BatchSummary`, real `RapidOCR` test on `examples_rgb_color.dcm`.
- **Khối 2 benchmark foundation (`benchmarks/` + `tests/test_benchmarks.py`):**
  - `metrics.py` (exact Clopper-Pearson 95% CI, box recall, Anatomical False Redaction Rate + central-lung check).
  - `synthetic_burnin.py` (disjoint `tuning` vs `eval` Vietnamese font/size/PHI pools).
  - `baselines.py` (executed `no_op`, `ps315_basic`, `dicom-anonymizer==2.1.0`, `deid==0.4.13`, `meddeid_vn_full`, and `meddeid_vn_no_private_strip`).
  - `fetch_datasets.py` (official NLM Montgomery directory fetcher + SHA-256 manifest) & `run_benchmark.py` (Markdown + JSON report).
- **Khối 3 service & deployment stack:**
  - `api/app.py` (FastAPI in-memory 15-min TTL store, `/health`, `/deidentify`, `/cases/{id}/download`, `/quarantine`, `/quarantine/{id}/review`, `/benchmark/latest`).
  - `ui/app.py` (Streamlit 3 screens: Compliance Diff Inspector, Benchmark Report, Quarantine Queue + disclaimer banner).
  - `listener/cstore_server.py` (`pynetdicom` C-STORE SCP enforcing fail-closed audit-before-emit).
  - `Dockerfile` & `docker-compose.yml` (`api`, `worker`, `ui`, `postgres`, `redis`, `minio`; optional `.env` `required: false`; `docker compose config --quiet` passed, live `docker compose up` pending Docker daemon).
  - `src/meddeid_vn/audit.py` (`PostgresAuditSink` with credential-free `AuditWriteError` and `build_audit_sink_from_env`), `worker/tasks.py` (Celery + Redis JSON-only async tasks), and `tests/test_worker_pg_audit.py` (5 unit/eager tests).
  - `tests/test_service_listener.py` (5 FastAPI TTL/quarantine + C-STORE handler tests).
- **Full v1 → v2 benchmark & v3 risk verification (`docs/BENCHMARK_RESULTS.md`):**
  - `benchmarks/run_full_benchmark.py`, `benchmarks/fetch_idc_ultrasound.py`, & `benchmarks/verify_risk_profile.py` (separate `quarantine`/`leak` gallery caps, `leak_details`, independent `NIH images_001` 1,000-span check, and `LiverUS-107` E2E multi-frame check).
  - Measured results: `meddeid_vn_full` `7,671/7,671` `[99.95%, 100.00%]`, Stage 5 blocked `128/128` 3D files, Montgomery v2 `2/1,000` (`0.2%`, `[0.02%, 0.72%]`, `52.8%` quarantine), NIH `images_001` `2/1,000` (`0.2%`, `[0.02%, 0.72%]`, `27.2%` quarantine), pooled `4/2,000` (`0.2%`, `[0.05%, 0.51%]`, 4/4 leaks from top-right marker collisions), and `3/3` `LiverUS-107` GE US multi-frame DICOMs (`114` frames) passed Stages 1–5 `CLEAN` with `5/5` private elements removed and `2/2` `(0018,6011)` ROIs preserved per file.

### Changed
- Closed AI workflow feedback loop (`Read-First -> Plan -> TDD -> Verify -> Codex -> [Bug? Fix] -> Doc-Sync -> Commit -> Loop Back`).
- Added 4 zero-token-bloat guardrails (Max-2-Loops cap, 5-line report & 4-field handoff, prompt-injection/ask-first/no-fabricated-runs hygiene, Top-5 failure guards) and Balanced `codex-verify` policy.
- Verified official dataset licenses (`MIDRC-RICORD-1c` CC BY-NC 4.0, `Pseudo-PHI-DICOM-Data`, `COVID-19-AR`, `B-MODE-AND-CEUS-LIVER`, `NIH ChestX-ray14`, `NLM-MontgomeryCXRSet`); corrected `BREAST-LESIONS-USG` (PNG+XLSX only, no `.dcm`) and updated `openi.nlm.nih.gov` Montgomery link to `data.lhncbc.nlm.nih.gov`.
- Upgraded `benchmarks/synthetic_burnin.py` to deterministic non-overlapping 2×N border-slot placement.
- Added `pythonpath = ["."]` and moved `numpy>=1.26` to core dependencies in `pyproject.toml`.

### Fixed
- Updated `.agents/skills/codex-verify/SKILL.md` for `codex-cli 0.174.0` (`--uncommitted` rejects `[PROMPT]`; pipe `"" |` into `codex exec` on Windows PowerShell).
- Wrapped `deid` baseline inputs via in-memory `dcmwrite`/`dcmread` (`FileDataset`) to satisfy `deid==0.4.13` hashing requirement.
