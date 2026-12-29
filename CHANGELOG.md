# Changelog

All notable changes to **MedDeID-VN** are documented in this file.
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added
- **Live `postgres`+MinIO+Celery & Browser UI E2E:** Added opt-in `MEDDEID_PERSISTENCE_MODE`/`MEDDEID_MINIO_*` passthrough (`docker-compose.yml`, fail-closed defaults). Verified live CR/CT async jobs (`meddeid-clean`/`meddeid-quarantine`, `meddeid-raw=[]`, `meddeid_audit_log` 5 rows / `0` PHI hits, `meddeid_quarantine_queue` 1 pending) and live SPA (`:5173`: banner, demo `CLEAN`, before/after viewer, Quarantine Desk, `/engineering/models` `/metrics`, `0` errors).
- **Kaggle T4 v3 & `v5` benchmark (`docs/BENCHMARK_RESULTS.md`):** Trained `meddeid_burnin_vn_v3.onnx` (SHA-256 `0d233f08b64e715e...` bound in `latest_report_v5.json`/`risk_verification_v5.json`); pooled CXR `1/2,000` (CP `[0.00%, 0.28%]`, cl `[0.00%, 0.15%]`), NIH `0/1,000` (`[0.00%, 0.37%]`), Mont `1/1,000` (`[0.00%, 0.56%]`, `0/52` lung `[0.00%, 6.85%]`, AFR `0.914%`), `LiverUS-107` `3/3 CLEAN` (`[29.24%, 100.00%]`, `15/15` priv `[78.20%, 100.00%]`). Updated `ml/model_card.py` (`risk_report_path` SHA-256 + cluster CIs) & `models/meddeid_burnin_vn_v3.model_card.json`.
- **Track 4 dataset v3 & model card:** Rotated `M`, circled `(L)/(R)` collisions, marker-only hard negatives, `ml/kaggle_train_v3_t4.py`, `ml/model_card.py` (symlink/CI/anti-hype guards), `models/meddeid_burnin_vn_v1.model_card.json`, `tests/test_ml_dataset_and_card.py`.
- **Track 3 storage, PG quarantine & async jobs:** `src/meddeid_vn/storage.py` (`Local`/`Minio`), `PostgresQuarantineStore` (`audit.py`), `execute_deid_object_job`/`deidentify_object_task` (`worker/tasks.py`), `persistence_mode` boundary (`memory`=`403`, `postgres`=`/jobs/deidentify`), `tests/test_storage_and_jobs.py`.
- **Track 2 atomic batch & telemetry UI:** `POST /deidentify/batch` (`16` files / `100 MB` `413`), token-gated `.zip` (`manifest.json` + linkage proof), multi-file `StudioView.tsx`, `/metrics` card on `PipelineModelsView.tsx`.
- **Track 1 hardened core (`ADR-009`):** Modality router (`auto`: `CR`/`DX` → `hybrid_onnx`, others → `rapidocr`), `SOPInstanceUID`-first `hashed_case_id`, `50 MB` `413`, pixel/frame/timeout bounds, LRU `InMemoryCaseStore`, `/metrics`, C-STORE env wiring.
- **v4 Hybrid ONNX & TCIA 2D E2E (`ADR-008`):** `YOLOv8n-ONNX` v2 (`conf=0.75`); pooled `2/2,000` (`[0.01%, 0.36%]`), Mont `0/1,000`, NIH `2/1,000`, `LiverUS-107` `3/3 QUAR`. TCIA 2D (`n=72`): `66/72 CLEAN` (`[82.74%, 96.88%]`), `239/239` private, `2/2` HMAC linkage.
- **Phase 1–3 foundation, benchmarks & web:** Governance (`AGENTS.md`, `.agents/`), `pyproject.toml`/`uv.lock` (`Python 3.12`), Stages 1–6 (`metadata`/`crypto`/`pixel`/`validate`/`quarantine`/`audit`/`cli`), `benchmarks/` (`metrics.py` CP & cluster CI, `baselines.py`, `run_full_benchmark.py`, `verify_risk_profile.py`), v3 canvas OCR (`3/2,000`, `3/3` `LiverUS-107 CLEAN`), Nordic Winter `web/` SPA, C-STORE, Celery/PG, `Dockerfile`, `docker-compose.yml`, `smoke_e2e_docker.py`.

### Changed
- **Production UI & API lock-down (`ADR-010`):** Removed `/engineering/*`, `PipelineModelsView`, `BenchmarkView`, OCR engine selector, dev offline hint, and `by_ocr_mode`/`ocr_engine_mode` from public UI/`/health`/`/metrics`. Public endpoints reject client `ocr_mode` overrides (`HTTP 400`, case-insensitive) and run the server-managed engine (`auto`); `/health` reports `degraded` on engine misconfig.
- Added `"Not a legal compliance solution"` banner (`web/src/App.tsx`); adopted closed AI loop (Max-2-Loops cap, 5-line report, Balanced `codex-verify`); verified public dataset licenses & deterministic 2×N slots (`synthetic_burnin.py`).

### Fixed
- **CI parity & `mypy`:** Updated `.github/workflows/ci.yml` (`--frozen --extra dev --extra ocr --extra service`, OpenCV/OpenMP/DejaVu libs, `mypy src tests api worker listener ml`, `web` build job); fixed `11` `mypy` errors (`api/app.py` `ttl_seconds: float`, `test_worker_pg_audit.py`, `test_benchmarks.py`).
- **`BUG-008` (Track 5 Docker E2E):** Switched `minio/minio` → `chainguard/minio:latest`, added `MEDDEID_K_PROJECT` passthrough, OpenCV/OpenMP/DejaVu libs (`Dockerfile`), and `web/.dockerignore`; live `smoke_e2e_docker.py` passed.
- **`BUG-007` (Track 3):** Blocked env `noop`, `require_postgres` + PG quarantine auto-wiring, `raw_deleted`/`quarantine_persisted`, atomic `Idempotency-Key` SHA-256 `409`, symlink/root/`max_bytes`/`secure=True`, allowlisted `resolve()`, `LIMIT %s`, `_sanitize_job_result`, `AsyncResult` polling, `503` without shared storage.
- **`BUG-006` (Track 2):** Rejected missing/dup SOPs, `_batch_audits`, allowlisted `Modality`, `X-Batch-Token` (`404`), `protect_batch_id` + unified `max_entries`, `OverflowError`, in-memory `BytesParser`, `delta_days_preserved=None`, UI seq guard.
- **`BUG-005` (Track 1):** Pre-multipart `413`, single-settlement timeout, multi-frame pixel cap, `auto`/modality-first init, `_case_audits`/reaper, opaque IDs, empty compose ONNX default, error audits.
- **`BUG-001`–`BUG-004` (`docs/BUG_LOG_ARCHIVE.md`):** Public `noop` `400`, corrupt ONNX, Celery args, `max_tuning_cxrs` cap (`[0, 13]`), disjoint tuning/eval grids & contrasts, `0.75` default, SHA-256 pooling gate, `/health` parity, `>= 85%` proxy, smoke `_require()`.
- Updated `.agents/skills/codex-verify/SKILL.md` for `codex-cli 0.174.0`; wrapped `deid` inputs via in-memory `FileDataset`.
