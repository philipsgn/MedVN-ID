# Changelog

All notable changes to **MedDeID-VN** are documented in this file.
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added
- **Track 4 dataset v3 & model card provenance:** Extended `ml/dataset_builder.py` (rotated `M`, circled `(L)/(R)` collisions, marker-only hard negatives with empty labels, `image_size>=256`, disjoint `>=2` tuning CXR guard), added `ml/kaggle_train_v3_t4.py`, `ml/model_card.py` (SHA-256 symlink guard, bound-digest check, CI/count & anti-hype validators across fields), `models/meddeid_burnin_vn_v1.model_card.json`, and `tests/test_ml_dataset_and_card.py` (`86/86` `pytest`).
- **Track 3 isolated storage, PG quarantine & async jobs:** `src/meddeid_vn/storage.py` (`LocalStorageSink`/`MinioStorageSink`), `PostgresQuarantineStore` (`audit.py`), `execute_deid_object_job`/`deidentify_object_task` (`worker/tasks.py`, audit-before-emit + raw cleanup), and `persistence_mode` boundary (`memory`=`403`, `postgres`=`POST /jobs/deidentify` + `GET /jobs/{id}`, `tests/test_storage_and_jobs.py`).
- **Track 2 atomic study batch & telemetry UI:** `POST /deidentify/batch` (max `16` files / `100 MB` pre-multipart `413`, dup-SOP guard, atomic study), token-gated `GET /batches/{id}/download.zip` (`manifest.json` + aggregate linkage proof), multi-file `StudioView.tsx`, and `/metrics` card on `PipelineModelsView.tsx` (`78/78` `pytest`).
- **Track 1 hardened core & telemetry (`ADR-009`):** Modality-aware `resolve_ocr_mode_for_modality` (`auto`: `CR`/`DX` → `hybrid_onnx`, `US`/`MG`/`XA`/`RF`/`SC`/`OT` → `rapidocr`), `SOPInstanceUID`-first `hashed_case_id`, FastAPI `413` cap (`50 MB`), pixel/frame/timeout bounds, LRU `InMemoryCaseStore`, PHI-free `GET /metrics`, and C-STORE env wiring.
- **Kaggle T4 v2 `v4 Hybrid ONNX` benchmark (`ADR-008`):** `YOLOv8n-ONNX` (`40` ep, `12.25 MB`, `conf=0.75` tuned on `[:13]`); pooled CXR `2/2,000` (CP `[0.01%, 0.36%]`, cluster `[0.00%, 0.25%]`), Mont `0/1,000` (`[0.00%, 0.37%]`, `0/51` lung), NIH `2/1,000`; `LiverUS-107` `3/3` `QUARANTINE` (`v3` for `US`).
- **ONNX conf threshold & TCIA 2D UI:** `DEFAULT_ONNX_CONF_THRESHOLD = 0.75` (`MEDDEID_ONNX_CONF_THRESHOLD` / `--onnx-conf`); exposed `tcia_2d_e2e` on `/benchmark/latest` + Part D in `BenchmarkView.tsx`.
- **Secondary Real TCIA 2D E2E Eval:** `benchmarks/eval_tcia_2d_e2e.py` + `tests/test_tcia_2d_e2e.py`; `72` `CR`/`DX`/`MG` files in `Pseudo-PHI-DICOM-Data`: `66/72` `CLEAN` (`[82.74%, 96.88%]`), `6/72` `QUARANTINE` (`[3.12%, 17.26%]`), `239/239` private tags removed, `66/66` TS/Photometric intact, `2/2` multi-image HMAC linkage consistent.
- **Phase 3 Docker E2E readiness:** Healthchecks (`postgres`, `redis`, `api`), health-gated `depends_on`, read-only `./models:/app/models:ro` (`docker compose config --quiet` passed), `scripts/smoke_e2e_docker.py`, `tests/test_smoke_e2e.py`.
- **Phase 1 OCR Factory & Kaggle T4 notebook:** `OcrMode`, `OcrEngineConfigError`, `NoOpOcrEngine`, `build_ocr_engine`, `build_ocr_engine_from_env`; wired across CLI, worker, API (`/health`), benchmarks, and `ml/kaggle_burnin_t4.ipynb`.
- **Cluster bootstrap 95% CI:** `cluster_bootstrap_ci` / `format_cluster_ci_pct` (`benchmarks/metrics.py`), wired into runners (`docs/BENCHMARK_PROTOCOL.md`).
- **Governance, scaffold & CI:** `AGENTS.md`, `CLAUDE.md`, `.agents/`, modular `docs/*.md` (`< 8 KB`), `pyproject.toml`/`uv.lock` (`Python 3.12`), `.env.example`, `profiles/vn_strict_v1.yaml`, `.github/workflows/ci.yml`.
- **Core pipeline Stages 1–6 (TDD):** `metadata.py` (recursive whitelist), `crypto.py` (`HMAC-SHA256`, date shift `k`, `2.25.<dec>` UIDs), `pixel.py` (ROIs, VN regex, `RapidOcrAdapter`, safe-mode, multi-frame, 2nd-pass), `validate.py`, `quarantine.py`, `audit.py`, `cli.py`.
- **Benchmarks (`benchmarks/`):** `metrics.py` (Clopper-Pearson 95% CI, AFR), `synthetic_burnin.py` (disjoint `tuning`/`eval`), `baselines.py` (`no_op`, `ps315_basic`, `dicom-anonymizer==2.1.0`, `deid==0.4.13`, `meddeid_vn_full`, ablation), `fetch_datasets.py`, `run_full_benchmark.py`, `fetch_idc_ultrasound.py`, `verify_risk_profile.py`.
- **v3 border-strip OCR (`docs/BENCHMARK_RESULTS.md`):** `meddeid_vn_full` `7,671/7,671` `[99.95%, 100.00%]`, `128/128` 3D blocked; Montgomery `1/1,000`, NIH `2/1,000`, pooled **`3/2,000` (`[0.03%, 0.44%]`)**; emitted-only `3/1,040`; `3/3` `LiverUS-107` (`114` frames) `CLEAN`.
- **Web, ML & services (`ADR-007`/`008`):** Nordic Winter `web/` SPA (`/` + `/engineering`), `OnnxBurnInDetector`/`HybridBurnInOcrEngine`, `ml/` trainer (`[:13]` cap), FastAPI, C-STORE, Celery/PG, `Dockerfile`, `docker-compose.yml`.

### Changed
- **Workflow 04 release audit:** `"Not a legal compliance solution"` banner in `web/src/App.tsx`; audited `docs/CHECKLIST.md` Section D.
- Closed AI loop (`Read-First -> Plan -> TDD -> Verify -> Codex -> Fix -> Doc-Sync -> Commit`), Max-2-Loops cap, 5-line report, Balanced `codex-verify`.
- Verified dataset licenses (`MIDRC-RICORD-1c`, `Pseudo-PHI-DICOM-Data`, `COVID-19-AR`, `B-MODE-AND-CEUS-LIVER`, `NIH ChestX-ray14`, `NLM-MontgomeryCXRSet`).
- Deterministic non-overlapping 2×N slots (`synthetic_burnin.py`); `pythonpath = ["."]` & `numpy>=1.26` (`pyproject.toml`).

### Fixed
- **`BUG-008` (Track 5 live Docker E2E):** Switched removed Docker Hub `minio/minio:latest` to `chainguard/minio:latest`, passed fail-closed `MEDDEID_K_PROJECT` env through `docker-compose.yml`, installed OpenCV/OpenMP/DejaVu runtime libs (`libgl1`, `libglib2.0-0`, `libxcb1`, `libgomp1`, `fonts-dejavu-core`) in `Dockerfile`, and added `web/.dockerignore`; verified live 6-container `docker compose up --build -d` + `smoke_e2e_docker.py` (`ok: true`, `rapidocr`, `CLEAN`, `noop` blocked, CT quarantined, web `/api/health` proxy OK).
- **`BUG-007` (`codex-verify` Track 3):** Blocked env `noop` in API/worker, `require_postgres` + PG quarantine auto-wiring, `raw_deleted`/`quarantine_persisted`, atomic `Idempotency-Key` SHA-256 `409`, symlink/root/`NamedTemporaryFile`/`max_bytes`/`secure=True`, allowlisted `resolve()`, `WHERE status='QUARANTINE'`, `LIMIT %s`, `_sanitize_job_result`, `AsyncResult` polling, `503` without shared storage.
- **`BUG-006` (`codex-verify` Track 2):** Rejected missing/dup SOPs, `_batch_audits`, allowlisted `Modality`, `X-Batch-Token` (`404`), `protect_batch_id` + unified `max_entries`, caught `OverflowError`/`Exception`, in-memory `BytesParser`, `delta_days_preserved=None`, UI seq guard.
- **`BUG-005` (`codex-verify` Track 1):** Pre-multipart `413`, single-settlement timeout, multi-frame pixel cap, unified `auto`/modality-first init, `_case_audits`/lifespan reaper, opaque IDs, empty compose ONNX default, error audits.
- **`BUG-004` (`codex-verify` v4):** Disjoint tuning `bg/fg`/grid, `0.75` default, `onnx_model_sha256` pooling gate, `/health` conf parity, `>= 85%` proxy, CIs, claim wording.
- **`BUG-001`–`BUG-003` (archived in `docs/BUG_LOG_ARCHIVE.md`):** Public `noop` `400`, corrupt/malformed ONNX, Celery arg shift, `max_tuning_cxrs` cap (`[0, 13]`), disjoint train sizes/contrasts, `/health` probe, smoke `_require()`/`dcmread`.
- Updated `.agents/skills/codex-verify/SKILL.md` for `codex-cli 0.174.0`; wrapped `deid` inputs via in-memory `FileDataset`.
