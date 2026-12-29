# MedDeID-VN Hybrid Data + AI Master Plan (`v5`)

> **Status:** Reviewed read-only by `codex` (`GO WITH ADJUSTMENTS`, session `01a2bfba-2257-7bf0-a2a3-9c5972066d3d`). Docker build is intentionally deferred to **Track 5**. Every `.md` deliverable stays strictly `< 8,192` bytes.

## Global Invariants

- Fail-closed quarantine on uncertainty, missing/invalid keys, corrupt ONNX/weights, invalid thresholds, decode/OCR/validation errors, or audit write failures.
- Zero real patient PHI in git, unit tests, PostgreSQL audit rows, logs, manifests, `/metrics`, or public demo caches.
- Public demo mode enforces in-memory processing with active `15`-minute auto-delete TTL and synthetic/redistributable data only.
- Every reported proportion includes Clopper-Pearson 95% CI, sample size, and unit of analysis (plus per-image cluster bootstrap 95% CI where nested).
- Every track runs: TDD tests -> `ruff` + `mypy` + `pytest` -> `codex-verify` -> doc-sync -> atomic commit.

---

## Track 0 — Close Codex `v4` Residuals (Complete)

- Enforce even-only tuning sizes (`{12,14,16,18,20}`) vs odd-only eval sizes (`{11,13,15,17,19}`) with shrink step `-2` and disjoint `y0` origins (`benchmarks/synthetic_burnin.py`, `benchmarks/run_full_benchmark.py`).
- Hash ONNX artifact **before** `build_ocr_engine()` and re-verify unchanged **after** init (`run_full_benchmark.py`, `verify_risk_profile.py`).
- Complete remaining Clopper-Pearson 95% CIs (`README.md`, `docs/BENCHMARK_RESULTS.md`), tighten Central Claim, update `docs/CHECKLIST.md` & `docs/BUG_LOG.md` (`BUG-004`).

---

## Track 1 — Hardened Core, Modality-Aware Router & Telemetry (`ADR-009`)

**Must lock before coding (Codex Criticals):**

1. **Modality-Aware OCR Router (`src/meddeid_vn/pixel.py` + `src/meddeid_vn/quarantine.py`):**
   - Resolve `Modality` from the dataset **before** OCR engine initialization.
   - Policy in `auto` mode: **`CR`/`DX` -> `Hybrid ONNX` (`conf=0.75`)**; **`US` -> `RapidOCR v3`** (proven domain shift on `LiverUS-107`).
   - Explicitly define **`MG`, `XA`, `RF`, `SC`, `OT`** (currently allowed by `quarantine.py:22`): keep on `RapidOCR v3` until each modality has held-out validation before enabling Hybrid.
   - Missing configured weights, invalid thresholds, and inference errors MUST fail closed to quarantine. Keep detector confidence filtering separate from Stage 3 OCR quarantine confidence.
   - Record trade-offs in `ADR-009` (`docs/DECISIONS.md`).
2. **Case Identity Separation (`src/meddeid_vn/quarantine.py` + `api/app.py`):**
   - Fix `quarantine.py:60` collision risk (currently anchors on `PatientID`, letting two instances from one patient overwrite each other).
   - Separate three distinct identifiers: (a) opaque per-instance retrieval ID (UUID/HMAC of SOPInstanceUID + nonce), (b) study grouping ID, and (c) longitudinal `PatientID` HMAC pseudonym (never used as storage primary key).
3. **Upload, RAM, Concurrency & Telemetry Guardrails (`api/app.py`):**
   - Enforce `MEDDEID_MAX_UPLOAD_MB=50` via streaming chunked read **before** full multipart buffering/disk spooling -> return `HTTP 413`.
   - Bound decoded pixels, frame count, concurrent OCR semaphore, and per-case timeout.
   - Thread-safe `InMemoryTTLStore` with LRU `max_entries=64`, `max_total_bytes=256 MB`, covering outputs, previews, diffs, and audits, plus active 15-minute expiry.
   - Run CPU-bound OCR via `run_in_threadpool` so `/health` never blocks.
   - `GET /metrics`: aggregate PHI-free counters/histograms only (by modality, outcome, `QuarantineReason`, p50/p95 latency, private tags stripped — zero identifiers, filenames, OCR text, or exception strings).
4. **C-STORE Listener Wiring (`listener/cstore_server.py`):**
   - Replace hardcoded `RapidOcrAdapter()` / `JsonlAuditSink` with `build_ocr_engine_from_env` + `build_audit_sink_from_env`, explicitly reject `noop` mode, and preserve audit-before-emit.

---

## Track 2 — Multi-File Study Batch & Longitudinal Linkage Proof

- `POST /deidentify/batch` (max file count + total MB cap) + `GET /batches/{batch_id}/download.zip`.
- **Study-level atomicity (Codex Critical):** if **any** constituent instance fails/quarantines, quarantine the entire study — no partial ZIP release.
- Opaque per-session/batch retrieval tokens, prevent cross-session downloads and duplicate-instance overwrites.
- Generated filenames only + allowlisted PHI-free `manifest.json`.
- Aggregate linkage proof summary: unique-patient count, instance count, and `delta_days_preserved: bool` — **no** raw dates, mapping tables, or stable patient hashes exposed in public UI/manifest.
- Upgrade `web/src/components/StudioView.tsx` for multi-file dropzone + linkage proof card + `.zip` download; add `/metrics` card on `/engineering`.

---

## Track 3 — DE Persistence (MinIO + PostgreSQL) & Async Celery Jobs

- **Persistence boundary (Codex Critical):** public-demo mode enforces `memory` mode and disables persistent job endpoints (`HTTP 403/400`).
- `src/meddeid_vn/storage.py`: `StorageSink` protocol (`LocalStorageSink`, `MinioStorageSink`) with isolated `raw`/`quarantine` vs `clean` buckets, restricted access, and explicit deletion/TTL policy.
- `PostgresQuarantineStore` selected via `MEDDEID_PERSISTENCE_MODE=memory|postgres` (default `memory` for demo safety).
- Async Job API (`POST /jobs/deidentify` -> Celery `deidentify_file_task`, `GET /jobs/{job_id}`) passing **opaque object references** through Redis/Celery (never raw DICOM bytes or PHI).
- Require Stage 5 validation AND Stage 6 audit write success before publishing clean objects.
- Test retries, duplicate-job idempotency, DB outages, and MinIO write failures.

---

## Track 4 — AI Precision Push (`v5`) & Model Card Provenance

- **Evaluation independence (Codex High):** known `v4` NIH leaks (`00000683_004.png` rotated `"M"`, `00000963_011.png` circled `(L)`) turn `v4` into a **regression set**. Reserve a **fresh untouched NIH `v5` cohort** (`[125:250]`, separate from `v4` `[0:125]`).
- Expand `ml/dataset_builder.py`: label PHI-bearing marker collisions as positives (`0: burned_in_phi`) and marker-only stamps/vertical hospital banners as **hard negatives** (zero eval pool overlap).
- Train Kaggle GPU T4 **v3** -> export `models/meddeid_burnin_vn_v2.onnx` + frozen `models/model_card.json` (SHA-256, `supported_modalities`, `conf_threshold`, seeds, dataset split provenance).
- Run held-out `v5` benchmark (regression `v4` + fresh untouched `v5` + `LiverUS-107` via `auto` router). Report **system-level** and **emitted-only** leaks separately with CP & cluster bootstrap 95% CIs.

---

## Track 5 — Live Docker Build & Final Release (Last)

- `docker compose up --build` (API + Web Nginx + Worker + Redis + PostgreSQL + MinIO).
- Execute live `scripts/smoke_e2e_docker.py` (single upload, batch `.zip`, async job, quarantine review, `/metrics`, `/health`).
- Record 60-second synthetic demo video and finalize `docs/CHECKLIST.md` Section D.
