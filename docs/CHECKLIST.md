# MedDeID-VN Master File & Quality Checklist

Track every critical file, governance artifact, deliverable, and release gate. Update this file whenever a deliverable completes (`.agents/rules/03-doc-sync-after-changes.md`).

## A. AI Governance & Workflow Files

- [x] `AGENTS.md` — Single Source of Truth (Read-First Gate, invariants, doc-sync contract)
- [x] `CLAUDE.md` — Pointer directing Claude Code to `AGENTS.md`
- [x] `.agents/rules/01-read-first-gate.md` — Always-on doc routing before edits
- [x] `.agents/rules/02-meddeid-safety-and-claims.md` — Fail-closed, zero-PHI, anti-hype, VR/crypto invariants
- [x] `.agents/rules/03-doc-sync-after-changes.md` — Mandatory doc-sync Definition of Done
- [x] `.agents/workflows/01-read-and-plan.md` — Read-First & planning workflow
- [x] `.agents/workflows/02-implement-feature-tdd.md` — TDD implementation workflow
- [x] `.agents/workflows/03-fix-bug-and-sync-docs.md` — Bug-fix + regression test + doc-sync workflow
- [x] `.agents/workflows/04-verify-and-release.md` — Verification, PHI/hype audit, and release workflow
- [x] `.agents/skills/codex-verify/SKILL.md` — Independent read-only `codex-cli` cross-verification gate
- [x] `.agents/skills/dicom-deid-guard/SKILL.md` — Stage 1–5 DICOM, crypto, and Vietnamese OCR guardrails
- [x] `.agents/skills/meddeid-architecture-review/SKILL.md` — Architecture, audit-log, demo, and benchmark claims review

## B. Core Project Documentation (`< 8 KB` per file)

- [x] `.gitignore` — Excludes local multi-project proposal, secrets, caches, raw/output DICOMs
- [x] `README.md` — Banner, central claim, metrics table, pipeline diagram, doc map
- [x] `CHANGELOG.md` — Keep-a-Changelog history
- [x] `docs/CHECKLIST.md` — This master file checklist
- [x] `docs/ARCHITECTURE_AND_PIPELINE.md` — 6-stage DICOM pipeline, infra, UI, AI workflow pipeline
- [x] `docs/DICOM_PROFILE_AND_CRYPTO.md` — Whitelist tags, element-class matrix, HMAC/date-shift/UID, keys
- [x] `docs/BENCHMARK_PROTOCOL.md` — Datasets, baselines, ablations, metrics, 95% CI, failure gallery
- [x] `docs/BENCHMARK_RESULTS.md` — Observed v1 → v2 → v3 benchmark + risk verification (200 TCIA DICOMs, Montgomery + NIH 2,000 VN spans, `LiverUS-107` E2E multi-frame)
- [x] `docs/DATASET_CHECKLIST.md` — Dataset, font, mask, and baseline tool download checklist
- [x] `docs/DATA_AND_COMPLIANCE.md` — Data statement, licensing, Nghị định 13/2023/NĐ-CP wording, limitations
- [x] `docs/DECISIONS.md` — Architecture Decision Records (`ADR-001` to `ADR-009`)
- [x] `docs/BUG_LOG.md` — Living bug-fix root-cause & doc-sync ledger

## C. Implementation & Infrastructure Deliverables (Pending)

- [x] `pyproject.toml` / lockfile (`uv.lock`, `.python-version` = 3.12) + `.env.example` (no real secrets)
- [x] `profiles/` — Versioned YAML whitelist de-identification profile (`profiles/vn_strict_v1.yaml`)
- [x] `src/meddeid_vn/metadata.py` — Whitelist engine (Private, Overlay `60xx`, Curve `50xx`, Icon `0088,0200`, nested SQ, free text, File Meta, markers, review-required tags; DICOM SR deep cleaning pending)
- [x] `src/meddeid_vn/crypto.py` — `HMAC-SHA256` IDs (`LO` ≤ 64, `SH` ≤ 16), deterministic date shift `k`, `2.25.<dec>` UID remapping, key validator/loader
- [x] `src/meddeid_vn/pixel.py` — ROI detection (US `0018,6011`, CXR border/strict), Vietnamese PHI regex + pluggable `OcrEngine`/lazy `RapidOcrAdapter`, safe-mode redaction, 2nd-pass OCR verification
- [x] `src/meddeid_vn/validate.py` — In-memory `dcmwrite`/`dcmread` round-trip, pixel shape/dtype, photometric, transfer syntax, markers & optional `dciodvfy` hook
- [x] `src/meddeid_vn/quarantine.py` — Fail-closed decision gate, 2D modality guard, and end-to-end Stages 1–5 orchestrator (DB review queue persistence pending)
- [x] `src/meddeid_vn/audit.py` + `storage.py` — PHI-free `AuditSink` (`Jsonl`/`Postgres`, `require_postgres`), `PostgresQuarantineStore` (`LIMIT`, allowlisted `resolve()`), isolated `raw`/`clean`/`quarantine` `StorageSink` (`Local`/`MinIO`, `secure=True`, `max_bytes`, symlink guards)
- [x] `src/meddeid_vn/cli.py` — Batch CLI (`check-profile`, `run --ocr {rapidocr,hybrid_onnx,noop}`)
- [x] `listener/` — `pynetdicom` C-STORE receiver, fail-closed Stages 1–6 audit-before-emit, hashed filenames (`listener/cstore_server.py`)
- [x] `api/` — FastAPI backend (CORS, in-memory 15-min TTL, PNG previews, `/demo/synthetic`, quarantine review, benchmark + risk JSON)
- [x] `web/` — Nordic Winter Editorial SPA (`Vite + React + TS + Tailwind v4`, `fragma-ui` motion, snowfall toggle; 2 main tabs on `/`, hidden `/engineering` console per `ADR-007`)
- [x] `ml/` — Kaggle GPU T4 YOLOv8n burn-in trainer (`v2` trained & `v4` benchmarked, `v3` script w/ rotated `M`, circled `(L)/(R)` & hard negatives in `ml/kaggle_train_v3_t4.py`), `ml/model_card.py` + `models/meddeid_burnin_vn_v1.model_card.json` (real SHA-256 + `v4` CIs)
- [x] `worker/` — Celery + Redis async queue tasks (`worker/tasks.py`, JSON-only, fail-closed)
- [x] `benchmarks/` — Clopper-Pearson 95% CI metrics, disjoint Vietnamese synthetic burn-in (non-overlapping slots), real `dicom-anonymizer`/`deid` runners, IDC ultrasound fetcher, full 200-DICOM + 1,000-span runner (`docs/BENCHMARK_RESULTS.md`)
- [x] `tests/` — Core unit & integration tests (86 synthetic + public DICOM tests: foundation, crypto, whitelist, pixel/OCR/ONNX, validation, quarantine, baselines, FastAPI/batch/jobs, C-STORE, worker, PG audit/quarantine, isolated storage, dataset v3/model card, smoke verifier, TCIA 2D E2E)
- [x] `Dockerfile`, `web/Dockerfile`, `web/.dockerignore`, `docker-compose.yml` (one-command 6-container stack: API, web Nginx SPA, worker, Redis, `chainguard/minio`, PostgreSQL; live `docker compose up --build -d` + `scripts/smoke_e2e_docker.py` passed)
- [x] `.github/workflows/ci.yml` — Automated pytest, ruff, mypy, and `< 8 KB` doc checks

## D. Portfolio Quality & Release Gates

- [x] One central claim and one primary benchmark results table (`README.md`, `docs/BENCHMARK_RESULTS.md`)
- [ ] Evaluation set independent from rule-tuning set, with human-labeled ground truth (post-`v4` synthetic split fixed via `BUG-004` + legacy `v1–v4` overlap disclosed; external real VN hospital human-labeled set pending)
- [x] Real baselines (`dicom-anonymizer`, `deid`, PS3.15 self-impl) and ablations executed
- [x] Every headline metric reports Clopper-Pearson 95% CI, sample size, and unit of analysis; no absolute claims (`cluster_bootstrap_ci` also wired)
- [x] Fail-closed quarantine behavior verified by automated tests (`86/86` `pytest` passing)
- [x] Limitations & Threats to Validity section published with failure-case images (`docs/DATA_AND_COMPLIANCE.md`; gallery in gitignored `data/output/benchmarks/failure_gallery/`, cataloged in `docs/BENCHMARK_RESULTS.md`)
- [ ] Green `pytest`, green CI, single-command Docker, fixed seeds (`86/86` `pytest`, `ruff`/`mypy`/`web` build, live 6-container `docker compose up --build -d` + `smoke_e2e_docker.py` verified; GitHub Actions run pending push)
- [x] Data statement, source attribution, and licensing documented (`docs/DATA_AND_COMPLIANCE.md`, `docs/DATASET_CHECKLIST.md`)
- [x] Visible banner stating "not a diagnostic device" and "not a legal compliance solution" (`README.md`, `web/src/App.tsx`, `api/app.py`)
- [ ] 60-second demo video telling a clear story on synthetic data (manual recording pending)

## E. Scope Cut Priority (If Behind Schedule)

Cut in this order only — **never** cut non-negotiables:

1. DICOM SR deep cleaning (keep strict whitelist dropping free text)
2. Advanced PACS viewer integrations (keep web/ SPA)

**Non-negotiable (never cut):** results table with 95% CI, fail-closed quarantine, data leakage / tuning-vs-test separation checks, Limitations section, single-command reproducibility.
