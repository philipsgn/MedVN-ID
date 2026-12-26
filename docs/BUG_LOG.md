# Bug Log & Doc-Sync Ledger

Every bug fix **must** follow `.agents/workflows/03-fix-bug-and-sync-docs.md`: add a regression test, fix the root cause, log an entry here, update `CHANGELOG.md`, and sync every affected spec in `docs/`.

> **Zero-PHI Reminder:** Never include real patient names, MRNs, CCCD, BHYT numbers, or raw DICOM images in bug descriptions or reproduction steps. Use synthetic identifiers only.

## Status Summary

| Bug ID | Date | Severity | Stage | Summary | Regression Test | Status |
| --- | --- | --- | --- | --- | --- | --- |
| `BUG-001` | 2026-12-26 | Critical | Stage 3 / API / Worker | Public `ocr_mode=noop` bypass, corrupt/malformed ONNX fail-open, env override, duplicate quarantine ID, free-text `reason_code` | `tests/test_ml_onnx_detector.py`, `tests/test_service_listener.py`, `tests/test_worker_pg_audit.py` | Fixed |
| `BUG-002` | 2026-12-26 | High | Worker / Benchmarks | Celery positional arg shift and unguarded v3/v4 cross-pooling without cluster CI / ablation CI | `tests/test_worker_pg_audit.py::test_execute_deid_job_preserves_legacy_positional_signature` | Fixed |
| `BUG-003` | 2026-12-26 | High | ML / Benchmarks / API / Infra | Overridable `max_tuning_cxrs` cap, overlapping train/eval sizes & contrasts, weak cluster validation, corrupt ONNX `/health`, `assert`-based smoke verifier | `tests/test_ml_onnx_detector.py`, `tests/test_service_listener.py`, `tests/test_smoke_e2e.py` | Fixed |

---

## Entry Template

Copy this block under **Detailed Entries** for every new bug fix:

```markdown
### BUG-NNN: <Short imperative summary>
- **Date:** YYYY-MM-DD
- **Severity:** Critical (PHI leak / fail-open) | High | Medium | Low
- **Pipeline Stage:** Ingest | Stage 1 Whitelist | Stage 2 Crypto | Stage 3 Pixel OCR | Stage 4 Validate | Stage 5 Quarantine | Stage 6 Audit/Emit | API/UI | Infra
- **Symptom:** What failed or leaked on synthetic repro input?
- **Root Cause:** Why did code and existing checks miss it?
- **Fix Summary:** What minimal change fixed the root cause? (Note if quarantine was tightened.)
- **Regression Test:** `tests/...::test_name`
- **Docs Synced:** List every updated file (`CHANGELOG.md`, `docs/...`, `docs/DECISIONS.md` if applicable).
```

---

## Detailed Entries

### BUG-001: Harden OCR/ONNX fail-closed paths, public `noop` guard, and review `reason_code`
- **Date:** 2026-12-26
- **Severity:** Critical (PHI leak / fail-open)
- **Pipeline Stage:** Stage 3 Pixel OCR / API/UI / Worker
- **Symptom:** `codex-verify` flagged: (1) public API accepted `ocr_mode=noop`; (2) corrupt `.onnx` raised raw runtime errors instead of `OcrEngineConfigError`; (3) malformed ONNX tensors returned `[]`; (4) explicit `"rapidocr"` defaults ignored `MEDDEID_OCR_MODE`; (5) worker OCR config errors raised before audit/manifest write; (6) API config failures shared one `case_id` with empty audits; (7) `ReviewRequest.reason_code` accepted arbitrary free text.
- **Root Cause:** Factory wiring assumed valid ONNX artifacts, used explicit `"rapidocr"` defaults, lacked a `noop` exposure gate, and left review codes unvalidated.
- **Fix Summary:** Disabled `noop` on `create_app()` unless `allow_noop_ocr=True`/env opt-in (`HTTP 400`); wrapped `OnnxBurnInDetector` init in `OcrEngineConfigError`; enforced batch size `1`, exact `5`-column `(5, N)`/`(N, 5)` shape, and `np.isfinite` on ONNX tensors so Stage 3 quarantines; defaulted `ocr_mode=None` across CLI/API/worker and `StudioView.tsx` (`server_default`/`rapidocr`/`hybrid_onnx`); reported `hybrid_onnx_misconfigured`/`noop_disabled` on `/health`; routed worker config errors through `_FailingOcrEngine`; hashed API config failures per `SOPInstanceUID` (UUID fallback when empty) with a PHI-free `AuditRecord`; restricted `ReviewRequest.reason_code` and `QuarantineView.tsx` to an explicit allowlist.
- **Regression Test:** `tests/test_ml_onnx_detector.py::test_build_ocr_engine_corrupt_onnx_wraps_config_error`, `::test_onnx_detector_malformed_output_fails_closed`, `tests/test_worker_pg_audit.py::test_execute_deid_job_missing_onnx_quarantines_and_audits`, `tests/test_service_listener.py::test_api_blocks_noop_by_default_and_honors_env_ocr_mode`, `::test_api_ocr_config_errors_use_distinct_case_ids_and_reject_free_text_reason`
- **Docs Synced:** `docs/BUG_LOG.md`, `docs/CHECKLIST.md`, `CHANGELOG.md`

### BUG-002: Restore Celery positional signature and guard benchmark v3/v4 pooling & CI formatting
- **Date:** 2026-12-26
- **Severity:** High
- **Pipeline Stage:** Worker / Benchmarks
- **Symptom:** `onnx_model_path` inserted before `strict_full_image` shifted legacy positional Celery args; `verify_risk_profile.py` fell back to unsuffixed `latest_report.json` without checking `ocr_engine_mode` and omitted pooled cluster bootstrap CI; `run_full_benchmark.py` omitted 95% CI on the no-2nd-pass ablation line.
- **Root Cause:** New optional argument was not appended at the end; report loaders lacked mode-match checks and serialized cluster pairs.
- **Fix Summary:** Moved `onnx_model_path` to the end of `execute_deid_job` and `deidentify_file_task`; removed cross-suffix fallback and required explicit matching `ocr_engine_mode` plus `sys_clusters`/`emitted_clusters` arrays before pooling 2,000-span results (always emitting cluster bootstrap 95% CI); formatted ablation leak count with `format_ci_pct`.
- **Regression Test:** `tests/test_worker_pg_audit.py::test_execute_deid_job_preserves_legacy_positional_signature`
- **Docs Synced:** `docs/BUG_LOG.md`, `docs/CHECKLIST.md`, `CHANGELOG.md`

### BUG-003: Close ML leakage, cluster-count, corrupt-ONNX `/health`, and smoke-verifier defects
- **Date:** 2026-12-26
- **Severity:** High
- **Pipeline Stage:** ML / Benchmarks / API/UI / Infra
- **Symptom:** `codex-verify` flagged: (1) `max_tuning_cxrs` accepted values outside `[0, 13]`; (2) `ml/dataset_builder.py` overlapped `EVAL_SIZES` (`15,17,19`) and eval contrasts; (3) `verify_risk_profile.py` checked only list type for cluster arrays; (4) `/health` & `docker-compose.yml` treated corrupt existing `.onnx` files or misconfigured modes as healthy; (5) `scripts/smoke_e2e_docker.py` used `assert` (stripped under `python -O`) and accepted any quarantine or non-empty download.
- **Root Cause:** Missing bounds/invariant validation in dataset builder, pooling gate, health probe, and smoke script.
- **Fix Summary:** Enforced `0 <= max_tuning_cxrs <= 13`, disjoint `_TRAIN_SIZES` & contrast ranges; validated cluster pair ints, lengths, and exact span/leak sums; cached ONNX initialization probe in `/health` and gated Docker `api` healthcheck on valid `ocr_engine_mode`; replaced `assert` with `_require()` and added forbidden-reason + `dcmread` private-tag/`PatientIdentityRemoved` checks in `scripts/smoke_e2e_docker.py`.
- **Regression Test:** `tests/test_ml_onnx_detector.py::test_build_yolo_burnin_dataset_creates_valid_splits_and_labels`, `tests/test_service_listener.py::test_api_blocks_noop_by_default_and_honors_env_ocr_mode`, `tests/test_smoke_e2e.py::test_smoke_e2e_checks_pass_against_fastapi_app`
- **Docs Synced:** `docs/BUG_LOG.md`, `CHANGELOG.md`
