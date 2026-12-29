# Bug Log & Doc-Sync Ledger

Every bug fix **must** follow `.agents/workflows/03-fix-bug-and-sync-docs.md`: add a regression test, fix the root cause, log an entry here, update `CHANGELOG.md`, and sync every affected spec in `docs/`.

> **Zero-PHI Reminder:** Never include real patient names, MRNs, CCCD, BHYT numbers, or raw DICOM images in bug descriptions or reproduction steps. Use synthetic identifiers only.

## Status Summary

| Bug ID | Date | Severity | Stage | Summary | Regression Test | Status |
| --- | --- | --- | --- | --- | --- | --- |
| `BUG-001` | 2026-12-26 | Critical | Stage 3 / API / Worker | Public `ocr_mode=noop` bypass, corrupt/malformed ONNX fail-open, env override, duplicate quarantine ID, free-text `reason_code` | `tests/test_ml_onnx_detector.py`, `tests/test_service_listener.py`, `tests/test_worker_pg_audit.py` | Fixed |
| `BUG-002` | 2026-12-26 | High | Worker / Benchmarks | Celery positional arg shift and unguarded v3/v4 cross-pooling without cluster CI / ablation CI | `tests/test_worker_pg_audit.py::test_execute_deid_job_preserves_legacy_positional_signature` | Fixed |
| `BUG-003` | 2026-12-26 | High | ML / Benchmarks / API / Infra | Overridable `max_tuning_cxrs` cap, overlapping train/eval sizes & contrasts, weak cluster validation, corrupt ONNX `/health`, `assert`-based smoke verifier | `tests/test_ml_onnx_detector.py`, `tests/test_service_listener.py`, `tests/test_smoke_e2e.py` | Fixed |
| `BUG-004` | 2026-12-29 | High | Benchmarks / API / Stage 3 / Docs | Tuning/eval overlap, `>= 85%` proxy drift, unhashed ONNX pooling, `/health` conf, `0.25` default, claim/CI gaps | `tests/test_benchmarks.py`, `tests/test_ml_onnx_detector.py`, `tests/test_service_listener.py` | Fixed |
| `BUG-005` | 2026-12-29 | Critical | Stage 3 / Core / API / Worker / CLI | Timeout race, pre-multipart `413`, multi-frame pixel cap, `auto` missing-weights/modality, audit cap, active TTL, opaque IDs, `NumberOfFrames=""` `500` | `tests/test_service_listener.py`, `tests/test_ml_onnx_detector.py`, `tests/test_worker_pg_audit.py` | Fixed |
| `BUG-006` | 2026-12-29 | Critical | API / Web / Stage 2 | Missing-SOP batch dup, missing clean-batch audits, raw `Modality` echo, URL token, ZIP self-evict, `OverflowError` `500`, disk multipart spool, `delta_days` `N/A`, UI race | `tests/test_service_listener.py::test_api_batch_atomic_study_zip_linkage_and_token_guard` | Fixed |

---

## Entry Template

Format each entry under **Detailed Entries** with: `Date`, `Severity` (`Critical`/`High`/`Medium`/`Low`), `Pipeline Stage`, `Symptom`, `Root Cause`, `Fix Summary`, `Regression Test`, and `Docs Synced`.

---

## Detailed Entries

### BUG-001: Harden OCR/ONNX fail-closed paths, public `noop` guard, and `reason_code`
- **Date:** 2026-12-26 | **Severity:** Critical | **Stage:** Stage 3 / API / Worker
- **Symptom:** Public `noop`, raw corrupt-ONNX errors, bad tensors returning `[]`, env override, un-audited worker errors, shared API `case_id`, free-text `reason_code`.
- **Root Cause:** Factory assumed valid ONNX, defaulted `"rapidocr"`, lacked `noop`/review validation.
- **Fix Summary:** Blocked `noop` (`400`); wrapped ONNX init; enforced batch `1`/5-col/`isfinite`; defaulted `ocr_mode=None`; `/health` misconfig states; `_FailingOcrEngine`; hashed API error IDs + audits; allowlisted `reason_code`.
- **Regression Test:** `tests/test_ml_onnx_detector.py`, `tests/test_worker_pg_audit.py`, `tests/test_service_listener.py`
- **Docs Synced:** `docs/BUG_LOG.md`, `docs/CHECKLIST.md`, `CHANGELOG.md`

### BUG-002: Restore Celery signature and guard benchmark pooling & CI formatting
- **Date:** 2026-12-26 | **Severity:** High | **Stage:** Worker / Benchmarks
- **Symptom:** Shifted Celery args, unguarded suffix fallback/cluster CI, unformatted ablation CI.
- **Root Cause:** Optional arg inserted before tail; missing mode/cluster checks.
- **Fix Summary:** Appended `onnx_model_path`; removed fallback, enforced mode + cluster pairs + bootstrap CI; added `format_ci_pct`.
- **Regression Test:** `tests/test_worker_pg_audit.py::test_execute_deid_job_preserves_legacy_positional_signature`
- **Docs Synced:** `docs/BUG_LOG.md`, `docs/CHECKLIST.md`, `CHANGELOG.md`

### BUG-003: Close ML leakage, cluster-count, corrupt-ONNX `/health`, and smoke defects
- **Date:** 2026-12-26 | **Severity:** High | **Stage:** ML / Benchmarks / API / Infra
- **Symptom:** Unbounded `max_tuning_cxrs`, overlapping train sizes/contrasts, weak cluster checks, corrupt `/health`, `assert` smoke checks.
- **Root Cause:** Missing bounds/invariant validation across ML, pooling, health, and smoke scripts.
- **Fix Summary:** Enforced `[0, 13]` cap, disjoint train sizes/contrasts, exact cluster sums, cached ONNX `/health` probe, `_require()` + `dcmread`.
- **Regression Test:** `tests/test_ml_onnx_detector.py`, `tests/test_service_listener.py`, `tests/test_smoke_e2e.py`
- **Docs Synced:** `docs/BUG_LOG.md`, `CHANGELOG.md`

### BUG-004: Close Codex v4 audit defects (tuning split, pooling hash, `/health` conf, docs)
- **Date:** 2026-12-29 | **Severity:** High | **Stage:** Benchmarks / API / Stage 3 / Docs
- **Symptom:** Tuning/eval overlap, `>= 85%` proxy drift, unhashed pooling, `/health` conf gap, `0.25` default, claim/CI gaps.
- **Root Cause:** Split/hash guards, health parity, default constant, and docs drifted from `v4`.
- **Fix Summary:** Disjoint `tuning` (`bg=26, fg=192–210`, even `{12..20}` step `-2`, disjoint `y0`), default `0.75`, pre/post-load ONNX SHA-256 pooling gate, `/health` conf & corrupt-`auto` parity, proxy/CI/claim sync.
- **Regression Test:** `tests/test_benchmarks.py`, `tests/test_ml_onnx_detector.py`, `tests/test_service_listener.py`
- **Docs Synced:** `README.md`, `ml/README.md`, `CHANGELOG.md`, `docs/BENCHMARK_PROTOCOL.md`, `docs/BENCHMARK_RESULTS.md`, `docs/CHECKLIST.md`, `docs/BUG_LOG.md`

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
