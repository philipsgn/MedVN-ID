# Changelog

All notable changes to **MedDeID-VN** are documented in this file.
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added
- **Kaggle T4 v2 `v4 Hybrid ONNX` benchmark (`ADR-008`):** Trained disjoint-train `YOLOv8n-ONNX` (`40` ep, `12.25 MB`, `conf=0.75` tuned on `[:13]`); pooled CXR `2/2,000` (CP `[0.01%, 0.36%]`, cluster `[0.00%, 0.25%]`), Mont `0/1,000` (`[0.00%, 0.37%]`, `0/51` lung), NIH `2/1,000`; `LiverUS-107` `3/3` `QUARANTINE` (`v3` for `US`).
- **ONNX conf threshold & TCIA 2D UI:** Added `DEFAULT_ONNX_CONF_THRESHOLD = 0.75` (`MEDDEID_ONNX_CONF_THRESHOLD` / `--onnx-conf`) matching profile floor per `[:13]` tuning sweep, and exposed `tcia_2d_e2e` on `/benchmark/latest` + Part D in `BenchmarkView.tsx`.
- **Secondary Real TCIA 2D E2E Eval:** Added `benchmarks/eval_tcia_2d_e2e.py` + `tests/test_tcia_2d_e2e.py` (`69/69` `pytest`); measured all 72 `CR`/`DX`/`MG` files in `Pseudo-PHI-DICOM-Data`: `66/72` `CLEAN` (`[82.74%, 96.88%]`), `6/72` `QUARANTINE` (`[3.12%, 17.26%]`), `239/239` private tags removed (`[98.47%, 100.00%]`), `66/66` TS/Photometric intact, `2/2` multi-image HMAC linkage consistent (`7.18` cases/min CPU).
- **Phase 3 Docker E2E readiness:** Added healthchecks (`postgres`, `redis`, `api`), health-gated `depends_on`, and read-only `./models:/app/models:ro` mount (`MEDDEID_OCR_MODE=auto`) in `docker-compose.yml` (`docker compose config --quiet` passed), plus `scripts/smoke_e2e_docker.py` and `tests/test_smoke_e2e.py` (`68/68` `pytest`).
- **Phase 1 OCR Factory & Kaggle T4 notebook:** `OcrMode`, `OcrEngineConfigError`, `NoOpOcrEngine`, `build_ocr_engine`, `build_ocr_engine_from_env` (`pixel.py`); wired across CLI, worker, API (`/health` `ocr_engine_mode`), benchmarks (`--onnx-model`, `--out-suffix`), and `ml/kaggle_burnin_t4.ipynb`.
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
- **Nordic Winter Editorial Web Redesign & ML Pipeline (`ADR-007`, `ADR-008`):**
  - Redesigned `web/` (`Newsreader`/`Atkinson Hyperlegible`/`JetBrains Mono`, `#FAF7F2`/`#143D2B`/`#9E1B32`/`#C89B3C`, `fragma-ui` motion, snow toggle); `/` shows `Workspace` & `Quarantine`, `/engineering` hosts hidden `Models` & `QA`.
  - Added `OnnxBurnInDetector` / `HybridBurnInOcrEngine` (`pixel.py`), `ml/` (`dataset_builder.py` `[:13]` cap, `kaggle_train_burnin_detector.py`, `README.md`), and `tests/test_ml_onnx_detector.py`; ignored `models/*.onnx` & `runs/`.
- **Service stack & Web Platform (`web/`, `ADR-007`):**
  - Replaced `ui/` (`streamlit`) with Vite + React 18 + TS + Tailwind v4 SPA (`web/Dockerfile`, `web/nginx.conf`, `start_local.bat`).
  - `api/app.py` (15m TTL, CORS, `/health`, `/deidentify`, `/demo/synthetic`, previews/download, `/quarantine`, `/benchmark/latest`), `listener/cstore_server.py`, `Dockerfile`, `docker-compose.yml` (`docker compose config --quiet` passed; live `up` deferred), `PostgresAuditSink`, `worker/tasks.py`, `tests/test_worker_pg_audit.py`, `tests/test_service_listener.py`.
- **Full benchmark suite & v3 border-strip OCR (`docs/BENCHMARK_RESULTS.md`):**
  - `benchmarks/run_full_benchmark.py`, `fetch_idc_ultrasound.py`, `verify_risk_profile.py`, and stacked border-strip canvas OCR (`3.4×` faster).
  - v3: `meddeid_vn_full` `7,671/7,671` `[99.95%, 100.00%]`, `128/128` 3D blocked; Montgomery `1/1,000` (`[0.00%, 0.56%]`), `0/50` central lung hits, mean AFR `0.949%`; NIH `2/1,000` (`[0.02%, 0.72%]`); pooled **`3/2,000` (`[0.03%, 0.44%]`)**; emitted-only `3/1,040` (`[0.06%, 0.84%]`); `3/3` `LiverUS-107` (`114` frames) `CLEAN`.

### Changed
- **Workflow 04 release audit:** Added `"Not a legal compliance solution"` to `web/src/App.tsx`, replaced stale `Streamlit` refs, and audited `docs/CHECKLIST.md` Section D (`ruff`/`mypy`/`web` build/links/`< 8 KB` passed; live `docker compose up` deferred).
- Closed AI loop (`Read-First -> Plan -> TDD -> Verify -> Codex -> Fix -> Doc-Sync -> Commit`) with Max-2-Loops cap, 5-line report, and Balanced `codex-verify`.
- Verified dataset licenses (`MIDRC-RICORD-1c`, `Pseudo-PHI-DICOM-Data`, `COVID-19-AR`, `B-MODE-AND-CEUS-LIVER`, `NIH ChestX-ray14`, `NLM-MontgomeryCXRSet`); corrected `BREAST-LESIONS-USG` (PNG+XLSX) & Montgomery URL.
- Deterministic non-overlapping 2×N slots (`synthetic_burnin.py`); `pythonpath = ["."]` & `numpy>=1.26` (`pyproject.toml`).

### Fixed
- **`BUG-004` (`codex-verify` v4):** Disjoint tuning `bg/fg`/grid (`eval` unchanged), `OnnxBurnInDetector` default `0.75`, `onnx_model_sha256` + conf pooling gate (`_pool_cxr_reports`), `/health` `MEDDEID_ONNX_CONF_THRESHOLD` & corrupt-`auto` parity, `>= 85%` proxy disclosure, exact CIs, and claim wording (`71/71` `pytest`).
- **`BUG-003` (`codex-verify`):** `max_tuning_cxrs` cap (`[0, 13]`), disjoint train sizes/contrasts, strict cluster sums, corrupt-ONNX `/health` + compose gate, and `_require()`/`dcmread` smoke checks.
- **`BUG-001`/`BUG-002` (`codex-verify`):** Blocked public `noop` (`400`), wrapped corrupt ONNX init & rejected bad tensors, defaulted `ocr_mode=None`, audited worker/API OCR config errors with unique IDs, allowlisted `reason_code`, restored Celery args, and guarded v3/v4 pooling + CI formatting.
- Updated `.agents/skills/codex-verify/SKILL.md` for `codex-cli 0.174.0` (`--uncommitted` / PowerShell stdin).
- Wrapped `deid` baseline inputs via in-memory `dcmwrite`/`dcmread` (`FileDataset`) to satisfy `deid==0.4.13` hashing requirement.
