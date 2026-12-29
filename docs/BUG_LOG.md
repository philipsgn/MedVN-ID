# Bug Log & Doc-Sync Ledger

Every bug fix **must** follow `.agents/workflows/03-fix-bug-and-sync-docs.md`: add a regression test, fix the root cause, log an entry here, update `CHANGELOG.md`, and sync every affected spec in `docs/`.

> **Zero-PHI Reminder:** Never include real patient names, MRNs, CCCD, BHYT numbers, or raw DICOM images in bug descriptions or reproduction steps. Use synthetic identifiers only.

## Status Summary

| Bug ID | Date | Severity | Stage | Summary | Regression Test | Status |
| --- | --- | --- | --- | --- | --- | --- |
| `BUG-001` | 2026-12-26 | Critical | Stage 3 / API / Worker | Public `ocr_mode=noop` bypass, corrupt/malformed ONNX fail-open, env override, duplicate quarantine ID, free-text `reason_code` | `tests/test_ml_onnx_detector.py`, `tests/test_service_listener.py`, `tests/test_worker_pg_audit.py` | Fixed |
| `BUG-002` | 2026-12-26 | High | Worker / Benchmarks | Celery positional arg shift and unguarded v3/v4 cross-pooling without cluster CI / ablation CI | `tests/test_worker_pg_audit.py::test_execute_deid_job_preserves_legacy_positional_signature` | Fixed |
| `BUG-003` | 2026-12-26 | High | ML / Benchmarks / API / Infra | Overridable `max_tuning_cxrs` cap, overlapping train/eval sizes & contrasts, weak cluster validation, corrupt ONNX `/health`, `assert`-based smoke verifier | `tests/test_ml_onnx_detector.py`, `tests/test_service_listener.py`, `tests/test_smoke_e2e.py` | Fixed |
| `BUG-004` | 2026-12-29 | High | Benchmarks / API / Stage 3 / Docs | Tuning/eval contrast & grid overlap, `>= 85%` proxy spec drift, unhashed ONNX pooling, `/health` ignoring `MEDDEID_ONNX_CONF_THRESHOLD`, `0.25` default, claim/CI gaps | `tests/test_benchmarks.py`, `tests/test_ml_onnx_detector.py`, `tests/test_service_listener.py` | Fixed |

---

## Entry Template

Format each entry under **Detailed Entries** with: `Date`, `Severity` (`Critical`/`High`/`Medium`/`Low`), `Pipeline Stage`, `Symptom`, `Root Cause`, `Fix Summary`, `Regression Test`, and `Docs Synced`.

---

## Detailed Entries

### BUG-001: Harden OCR/ONNX fail-closed paths, public `noop` guard, and review `reason_code`
- **Date:** 2026-12-26 | **Severity:** Critical (PHI leak / fail-open) | **Stage:** Stage 3 / API/UI / Worker
- **Symptom:** `codex-verify` flagged: (1) public API accepted `ocr_mode=noop`; (2) corrupt `.onnx` raised raw errors; (3) malformed ONNX tensors returned `[]`; (4) `"rapidocr"` defaults ignored `MEDDEID_OCR_MODE`; (5) worker config errors skipped audit write; (6) API config errors shared one `case_id`; (7) `ReviewRequest.reason_code` accepted free text.
- **Root Cause:** Factory wiring assumed valid ONNX artifacts, defaulted to `"rapidocr"`, lacked a `noop` gate, and left review codes unvalidated.
- **Fix Summary:** Blocked `noop` on `create_app()` unless opted in (`HTTP 400`); wrapped `OnnxBurnInDetector` init in `OcrEngineConfigError`; enforced batch `1`, `5`-col shape, and `np.isfinite` on ONNX tensors; defaulted `ocr_mode=None` across CLI/API/worker/`StudioView.tsx`; reported `hybrid_onnx_misconfigured`/`noop_disabled` on `/health`; routed worker errors via `_FailingOcrEngine`; hashed API errors per `SOPInstanceUID` (UUID fallback) with audit; allowlisted `reason_code`.
- **Regression Test:** `tests/test_ml_onnx_detector.py::test_build_ocr_engine_corrupt_onnx_wraps_config_error`, `::test_onnx_detector_malformed_output_fails_closed`, `tests/test_worker_pg_audit.py::test_execute_deid_job_missing_onnx_quarantines_and_audits`, `tests/test_service_listener.py::test_api_blocks_noop_by_default_and_honors_env_ocr_mode`, `::test_api_ocr_config_errors_use_distinct_case_ids_and_reject_free_text_reason`
- **Docs Synced:** `docs/BUG_LOG.md`, `docs/CHECKLIST.md`, `CHANGELOG.md`

### BUG-002: Restore Celery positional signature and guard benchmark v3/v4 pooling & CI formatting
- **Date:** 2026-12-26 | **Severity:** High | **Stage:** Worker / Benchmarks
- **Symptom:** `onnx_model_path` shifted legacy positional Celery args; `verify_risk_profile.py` fell back across suffixes without checking `ocr_engine_mode` or pooled cluster CI; `run_full_benchmark.py` omitted 95% CI on the no-2nd-pass line.
- **Root Cause:** New optional arg was not appended at the end; report loaders lacked mode checks and cluster pairs.
- **Fix Summary:** Moved `onnx_model_path` to the end of `execute_deid_job`/`deidentify_file_task`; removed cross-suffix fallback, required matching `ocr_engine_mode` + `sys_clusters`/`emitted_clusters` before pooling (with cluster bootstrap 95% CI); formatted ablation leak count with `format_ci_pct`.
- **Regression Test:** `tests/test_worker_pg_audit.py::test_execute_deid_job_preserves_legacy_positional_signature`
- **Docs Synced:** `docs/BUG_LOG.md`, `docs/CHECKLIST.md`, `CHANGELOG.md`

### BUG-003: Close ML leakage, cluster-count, corrupt-ONNX `/health`, and smoke-verifier defects
- **Date:** 2026-12-26 | **Severity:** High | **Stage:** ML / Benchmarks / API/UI / Infra
- **Symptom:** `max_tuning_cxrs` exceeded `[0, 13]`; `ml/dataset_builder.py` overlapped `EVAL_SIZES`/contrasts; `verify_risk_profile.py` skipped cluster count/sum checks; `/health` & `docker-compose.yml` ignored corrupt `.onnx`; `smoke_e2e_docker.py` used `assert` and shallow checks.
- **Root Cause:** Missing bounds/invariant validation in dataset builder, pooling gate, health probe, and smoke script.
- **Fix Summary:** Enforced `0 <= max_tuning_cxrs <= 13`, disjoint `_TRAIN_SIZES`/contrasts; validated cluster pair ints, lengths, and exact sums; cached ONNX init probe in `/health` and gated compose healthcheck; replaced `assert` with `_require()` + `dcmread` checks in `smoke_e2e_docker.py`.
- **Regression Test:** `tests/test_ml_onnx_detector.py::test_build_yolo_burnin_dataset_creates_valid_splits_and_labels`, `tests/test_service_listener.py::test_api_blocks_noop_by_default_and_honors_env_ocr_mode`, `tests/test_smoke_e2e.py::test_smoke_e2e_checks_pass_against_fastapi_app`
- **Docs Synced:** `docs/BUG_LOG.md`, `CHANGELOG.md`

### BUG-004: Close Codex v4 audit defects (tuning split, pooling hash, `/health` conf, docs)
- **Date:** 2026-12-29 | **Severity:** High | **Stage:** Benchmarks / API/UI / Stage 3 / Docs
- **Symptom:** Round-4 `codex-verify` found: (1) `synthetic_burnin.py` `tuning` shared grid and `fg=235` overlapped eval `218–250` (`45/2,000` spans); (2) `BENCHMARK_PROTOCOL.md` said "fully redacted" vs `>= 85%` box-coverage proxy; (3) pooling ignored `onnx_conf_threshold` and model SHA-256; (4) `/health` ignored `MEDDEID_ONNX_CONF_THRESHOLD` and corrupt `auto` ONNX; (5) `OnnxBurnInDetector` defaulted to `0.25`; (6) unqualified leakage wording, missing CIs, and unrun pixel claim vs `dicom-anonymizer`.
- **Root Cause:** Split/hash guards, `/health` env parity, default constant, and doc precision drifted from `v4` runtime behavior.
- **Fix Summary:** Separated `split="tuning"` (`bg=26, fg=192–210`, even sizes `{12..20}` step `-2`, disjoint `y0` bands vs odd eval `{11..19}`); aligned `OnnxBurnInDetector` default to `0.75`; hashed ONNX pre/post-load (`onnx_model_sha256`) and gated pooling via `_pool_cxr_reports`; validated `MEDDEID_ONNX_CONF_THRESHOLD` and corrupt `auto` ONNX in `/health`; documented `>= 85%` proxy, CIs, legacy `v1–v4` overlap, and exact metadata claim.
- **Regression Test:** `tests/test_benchmarks.py::test_synthetic_burnin_disjoint_tuning_vs_eval_splits`, `::test_verify_risk_profile_pooling_guards_onnx_conf_and_sha256`, `tests/test_ml_onnx_detector.py::test_build_ocr_engine_factory_modes_and_fail_closed`, `tests/test_service_listener.py::test_api_blocks_noop_by_default_and_honors_env_ocr_mode`
- **Docs Synced:** `README.md`, `ml/README.md`, `CHANGELOG.md`, `docs/BENCHMARK_PROTOCOL.md`, `docs/BENCHMARK_RESULTS.md`, `docs/CHECKLIST.md`, `docs/BUG_LOG.md`
