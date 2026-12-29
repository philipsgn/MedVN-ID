# Bug Log Archive (`BUG-001` to `BUG-004`)

Archived historical entries from [BUG_LOG.md](BUG_LOG.md) to keep every active Markdown file under **8,192 bytes (8 KB)** (`context-mode` rule). Never include real patient PHI here.

## Archived Entries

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
