# Changelog

All notable changes to **MedDeID-VN** are documented in this file.
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added
- **Phase 1 OCR Factory & Kaggle T4 notebook:** Added `OcrMode`, `OcrEngineConfigError`, `NoOpOcrEngine`, `build_ocr_engine`, and `build_ocr_engine_from_env` in `src/meddeid_vn/pixel.py`; wired `hybrid_onnx` / `--onnx-model` across `cli.py`, `worker/tasks.py`, `api/app.py` (exposes `ocr_engine_mode` on `/health`, fail-closed `PIXEL_DECODE_OR_OCR_ERROR`), and benchmark runners (`--out-suffix`); added `ml/kaggle_burnin_t4.ipynb` and factory/API tests (`61/61`).
- **Cluster bootstrap 95% CI:** Added `cluster_bootstrap_ci` / `format_cluster_ci_pct` (`benchmarks/metrics.py`), wired into runners, documented in `docs/BENCHMARK_PROTOCOL.md`.
- **Governance & AI agents:** `AGENTS.md`, `CLAUDE.md`, `.agents/rules/`, `.agents/workflows/`, `.agents/skills/`, `.gitignore`.
- **Modular specs (`< 8 KB`):** `README.md`, `docs/*.md` (`ADR-001`–`008`, `BUG_LOG.md`, `CHECKLIST.md`, `BENCHMARK_RESULTS.md`).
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
- **Nordic Winter Editorial Web Redesign & Optional Kaggle T4 ML Pipeline (`ADR-007`, `ADR-008`):**
  - Redesigned `web/` (`Newsreader` + `Atkinson Hyperlegible` + `JetBrains Mono`, `#FAF7F2`/`#143D2B`/`#9E1B32`/`#C89B3C`, `fragma-ui` spring motion, reduced-motion-safe snowfall toggle); main platform (`/`) exposes strictly `De-ID Workspace` and `Quarantine Desk`, while `Pipeline & AI Models` (`/engineering/models`) and `System Verification` (`/engineering/verification`) are hidden behind the direct `/engineering` URL (no links or `/benchmark/latest` fetch on `/`).
  - Added pure-NumPy `OnnxBurnInDetector` (letterbox, unscale, NMS) and `HybridBurnInOcrEngine` to `src/meddeid_vn/pixel.py`.
  - Added `ml/` (`dataset_builder.py` with marker-collision augmentation & `[:13]` tuning cap, `kaggle_train_burnin_detector.py`, `README.md`) — training script ready, Kaggle T4 run not executed yet.
  - Added 3 unit tests in `tests/test_ml_onnx_detector.py` and ignored `models/*.onnx` & `runs/` in `.gitignore`.
- **Service stack & Web Platform (`web/`, `ADR-007`):**
  - Replaced legacy Streamlit `ui/` with a Vite + React 18 + TypeScript + Tailwind CSS v4 SPA (4 views: Overview, De-ID Studio with before/after comparison slider, Benchmarks with Clopper-Pearson 95% CI, Quarantine Queue) + `web/Dockerfile`, `web/nginx.conf`, & Windows `start_local.bat` launcher. Removed `streamlit` from `pyproject.toml` and `uv.lock`.
  - `api/app.py` (FastAPI in-memory 15-min TTL store, CORS, `/health`, `/deidentify`, `/demo/synthetic`, `/cases/{id}/preview/{stage}`, `/cases/{id}/download`, `/quarantine`, `/quarantine/{id}/review`, `/benchmark/latest` with `risk_verification`).
  - `listener/cstore_server.py` (`pynetdicom` C-STORE SCP enforcing fail-closed audit-before-emit).
  - `Dockerfile` & `docker-compose.yml` (`api`, `worker`, `web`, `postgres`, `redis`, `minio`; optional `.env` `required: false`; `docker compose config --quiet` passed, live `docker compose up` deferred until release).
  - `src/meddeid_vn/audit.py` (`PostgresAuditSink` with credential-free `AuditWriteError` and `build_audit_sink_from_env`), `worker/tasks.py` (Celery + Redis JSON-only async tasks), and `tests/test_worker_pg_audit.py` (5 unit/eager tests).
  - `tests/test_service_listener.py` (6 FastAPI TTL/CORS/previews/demo/quarantine + C-STORE handler tests).
- **Full benchmark suite & v3 border-strip stacked canvas OCR (`docs/BENCHMARK_RESULTS.md`):**
  - `benchmarks/run_full_benchmark.py`, `benchmarks/fetch_idc_ultrasound.py`, & `benchmarks/verify_risk_profile.py` (separate `quarantine`/`leak` gallery caps, `leak_details`, independent `NIH images_001` 1,000-span check, and `LiverUS-107` E2E multi-frame check).
  - Added zero-padded stacked border-strip canvas scanning (`scan_border_strips=True`) to `RapidOcrAdapter` in `src/meddeid_vn/pixel.py` (avoiding `96×800 → 736×6133` upscaling explosion; `3.4×` faster than naive strip crops) plus unit test `test_rapidocr_adapter_border_strip_y_offset_mapping`.
  - Measured v3 results: `meddeid_vn_full` `7,671/7,671` `[99.95%, 100.00%]`, `128/128` 3D blocked; Montgomery emitted leaks **`2/1,000` → `1/1,000` (`0.1%`, `[0.00%, 0.56%]`)**, eliminating `leak_090.png`, `0/50` central lung hits, mean AFR `0.949%`; NIH `images_001` `2/1,000` (`0.2%`, `[0.02%, 0.72%]`, no-2nd-pass ablation `5/928 → 2/880`); pooled **`3/2,000` (`0.15%`, Clopper-Pearson 95% CI `[0.03%, 0.44%]` ≤ `0.50%`)**; conditional emitted-only `3/1,040` (`[0.06%, 0.84%]`); `3/3` `LiverUS-107` GE US DICOMs (`114` frames) remained `CLEAN` (`519.8s` total).

### Changed
- **Workflow 04 release audit:** Added `"Not a legal compliance solution"` to the `web/src/App.tsx` banner, replaced stale `Streamlit` refs in active docs/rules/workflows (`ADR-007` kept), and updated `docs/CHECKLIST.md` Section D after verifying `59/59` `pytest`, `ruff`, `mypy`, `web` typecheck/build, secret/hype/link, and `< 8 KB` checks (`codex-verify` unavailable: out of credits; live `docker compose up` deferred).
- Closed AI workflow feedback loop (`Read-First -> Plan -> TDD -> Verify -> Codex -> [Bug? Fix] -> Doc-Sync -> Commit -> Loop Back`).
- Added 4 zero-token-bloat guardrails (Max-2-Loops cap, 5-line report & 4-field handoff, prompt-injection/ask-first/no-fabricated-runs hygiene, Top-5 failure guards) and Balanced `codex-verify` policy.
- Verified official dataset licenses (`MIDRC-RICORD-1c` CC BY-NC 4.0, `Pseudo-PHI-DICOM-Data`, `COVID-19-AR`, `B-MODE-AND-CEUS-LIVER`, `NIH ChestX-ray14`, `NLM-MontgomeryCXRSet`); corrected `BREAST-LESIONS-USG` (PNG+XLSX only, no `.dcm`) and updated `openi.nlm.nih.gov` Montgomery link to `data.lhncbc.nlm.nih.gov`.
- Upgraded `benchmarks/synthetic_burnin.py` to deterministic non-overlapping 2×N border-slot placement.
- Added `pythonpath = ["."]` and moved `numpy>=1.26` to core dependencies in `pyproject.toml`.

### Fixed
- Updated `.agents/skills/codex-verify/SKILL.md` for `codex-cli 0.174.0` (`--uncommitted` rejects `[PROMPT]`; pipe `"" |` into `codex exec` on Windows PowerShell).
- Wrapped `deid` baseline inputs via in-memory `dcmwrite`/`dcmread` (`FileDataset`) to satisfy `deid==0.4.13` hashing requirement.
