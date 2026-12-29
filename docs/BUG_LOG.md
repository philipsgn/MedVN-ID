# Bug Log & Doc-Sync Ledger

Every bug fix **must** follow `.agents/workflows/03-fix-bug-and-sync-docs.md`: add a regression test, fix the root cause, log an entry here, update `CHANGELOG.md`, and sync every affected spec in `docs/`. Historical entries `BUG-001`–`BUG-004` live in [BUG_LOG_ARCHIVE.md](BUG_LOG_ARCHIVE.md) to stay `< 8 KB`.

> **Zero-PHI Reminder:** Never include real patient names, MRNs, CCCD, BHYT numbers, or raw DICOM images in bug descriptions or reproduction steps. Use synthetic identifiers only.

## Status Summary

| Bug ID | Date | Severity | Stage | Summary | Regression Test | Status |
| --- | --- | --- | --- | --- | --- | --- |
| `BUG-001`–`004` | 2026-12-26–29 | Crit/High | Stage 3 / ML / Benchmarks / API / Worker | Archived (`noop`, Celery sig, leakage, `/health`, smoke, `v4` audit) — see [BUG_LOG_ARCHIVE.md](BUG_LOG_ARCHIVE.md) | `tests/test_ml_onnx_detector.py`, `tests/test_worker_pg_audit.py`, `tests/test_benchmarks.py` | Fixed |
| `BUG-005` | 2026-12-29 | Critical | Stage 3 / Core / API / Worker / CLI | Timeout race, pre-multipart `413`, multi-frame pixel cap, `auto` missing-weights/modality, audit cap, active TTL, opaque IDs, `NumberOfFrames=""` `500` | `tests/test_service_listener.py`, `tests/test_ml_onnx_detector.py`, `tests/test_worker_pg_audit.py` | Fixed |
| `BUG-006` | 2026-12-29 | Critical | API / Web / Stage 2 | Missing-SOP batch dup, missing clean-batch audits, raw `Modality` echo, URL token, ZIP self-evict, `OverflowError` `500`, disk multipart spool, `delta_days` `N/A`, UI race | `tests/test_service_listener.py::test_api_batch_atomic_study_zip_linkage_and_token_guard` | Fixed |
| `BUG-007` | 2026-12-29 | Critical | Storage / Worker / API / PG | Env `noop` bypass, raw PHI cleanup, missing PG quarantine/audit fail-closed, idempotency race, symlink escape, MinIO TLS default, review overwrite, unbounded reads | `tests/test_storage_and_jobs.py` | Fixed |
| `BUG-008` | 2026-12-29 | High | Infra / Docker | Removed Docker Hub `minio/minio`, missing OpenCV runtime libs in `python:3.12-slim` (`/demo/synthetic` `500`), missing `MEDDEID_K_PROJECT` passthrough, slow `web` build context | `scripts/smoke_e2e_docker.py` (live 6-container pass), `tests/test_smoke_e2e.py` | Fixed |

---

## Detailed Entries

### BUG-005: Fix Track 1 timeout race, `413`, bounds, `auto` routing, store/IDs
- **Date:** 2026-12-29 | **Severity:** Critical | **Stage:** Stage 3 / Core / API / Worker / CLI
- **Symptom:** Timeout race, post-multipart `413`, spoofed multi-frame bounds, `auto` fallback on missing ONNX, missing worker/CLI modality, unaudited LRU, passive TTL, SOP/`case_unkeyed` collisions, oversized store wipe, `NumberOfFrames=""` `500`, empty error audits.
- **Root Cause:** Missing ASGI guard, thread settle gate, modality peek, per-case audit cap, active reaper, and opaque API retrieval IDs.
- **Fix Summary:** `_UploadSizeLimitMiddleware`, `threading.Semaphore` + single-settlement `state_lock`/`state["response"]`, `_safe_dicom_int` + decode quarantine + array bounds, fail-closed `auto` + worker/CLI modality-first init, `_case_audits` + review-first shedding + lifespan reaper, opaque IDs + `study_group_id`, empty compose ONNX default, error audits.
- **Regression Test:** `tests/test_service_listener.py`, `tests/test_ml_onnx_detector.py`, `tests/test_worker_pg_audit.py`
- **Docs Synced:** `docs/BUG_LOG.md`, `docs/CHECKLIST.md`, `CHANGELOG.md`

### BUG-006: Close Track 2 atomic-batch, token, memory-parse, and UI race defects
- **Date:** 2026-12-29 | **Severity:** Critical | **Stage:** API / Web / Stage 2
- **Symptom:** Missing-SOP dup bypass, missing clean-batch audits, raw `Modality` echo, URL token, ZIP self-evict, `OverflowError` `500`, disk multipart spool, `422`/`500` bad tokens, unverified `delta_days=True`, double `max_entries`, UI race.
- **Root Cause:** Incomplete batch fail-closed checks, disk-backed `UploadFile`, URL token, split entry caps.
- **Fix Summary:** Reject missing/dup SOPs; `_batch_audits`; allowlist `Modality`; `X-Batch-Token` (`404` UTF-8 compare); `protect_batch_id` + unified `max_entries`; catch `OverflowError`/`Exception`; in-memory `BytesParser`; `delta_days_preserved=None`; UI seq guard.
- **Regression Test:** `tests/test_service_listener.py::test_api_batch_atomic_study_zip_linkage_and_token_guard`
- **Docs Synced:** `docs/BUG_LOG.md`, `docs/ARCHITECTURE_AND_PIPELINE.md`, `docs/CHECKLIST.md`, `CHANGELOG.md`

### BUG-007: Close Track 3 storage, worker, PG quarantine, and async job defects
- **Date:** 2026-12-29 | **Severity:** Critical | **Stage:** Storage / Worker / API / PG
- **Symptom:** Env `MEDDEID_OCR_MODE=noop` bypassed API check (`noop_disabled` vs `noop`) and returned `CLEAN`; worker suppressed raw delete failures & lacked PG quarantine/audit fail-closed; non-atomic idempotency race & cross-payload replay; symlinked zone dir escape; `secure=False` MinIO default; review upsert overwrote resolved decisions; unbounded object/queue reads; unvalidated dispatcher fields; disconnected local staging in `postgres` mode.
- **Root Cause:** Missing env-level `noop` gate, permissive fallbacks, unvalidated idempotency/review fields, missing root/symlink/size checks, no `AsyncResult` polling.
- **Fix Summary:** Blocked env `noop` in API (`400`) & both workers (`_FailingOcrEngine`); `require_postgres=True` (`MEDDEID_DATABASE_URL`) + `build_quarantine_store_from_env`; tracked `raw_deleted`/`quarantine_persisted` (keep raw if quarantine persist fails or on unexpected crash; `put_quarantine` returns `bool` checking `rowcount`); atomic `idem_inflight` + param-aware SHA-256 `409`; symlink/root checks + `NamedTemporaryFile` + `max_bytes` + `secure=True` default; allowlisted `resolve()`, `WHERE status='QUARANTINE'`, `LIMIT %s`; strict regex `_sanitize_job_result`/`_sanitize_task_id` (preserves cleanup flags; invalid dispatcher/Celery result -> `FAILED`), `AsyncResult` polling, `503` without MinIO/local flag or on cleanup failure.
- **Regression Test:** `tests/test_storage_and_jobs.py`
- **Docs Synced:** `docs/BUG_LOG.md`, `docs/BUG_LOG_ARCHIVE.md`, `docs/ARCHITECTURE_AND_PIPELINE.md`, `docs/CHECKLIST.md`, `CHANGELOG.md`

### BUG-008: Fix live 6-container Docker Compose MinIO image and OpenCV runtime libs
- **Date:** 2026-12-29 | **Severity:** High | **Stage:** Infra / Docker
- **Symptom:** `docker compose up` failed pulling `minio/minio:latest` (`pull access denied`); `/demo/synthetic` returned `500` (`ImportError: libxcb.so.1`); `web` context uploaded `123 MB`.
- **Root Cause:** Docker Hub removed `minio/minio`; `python:3.12-slim` lacked `cv2`/OpenMP/DejaVu libs; `MEDDEID_K_PROJECT` was not forwarded; `web/.dockerignore` was missing.
- **Fix Summary:** Switched to `chainguard/minio:latest` and added empty-default `MEDDEID_K_PROJECT` passthrough (`docker-compose.yml`); installed `libgl1`, `libglib2.0-0`, `libxcb1`, `libgomp1`, `fonts-dejavu-core` (`Dockerfile`); added `web/.dockerignore`.
- **Regression Test:** Live 6-container `docker compose up --build -d` + `scripts/smoke_e2e_docker.py` (`ok: true`, `rapidocr`, `CLEAN`, CT quarantined, `/api/health` proxy OK) + `tests/test_smoke_e2e.py`.
- **Docs Synced:** `docs/BUG_LOG.md`, `docs/CHECKLIST.md`, `CHANGELOG.md`
