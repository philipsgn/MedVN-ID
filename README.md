# MedDeID-VN

**Multi-layer, fail-closed DICOM de-identification system preserving longitudinal visit linkage for teleradiology consultation and research data sharing.**

> **Disclaimer:** Research and operational-support tooling only. Not a diagnostic medical device and not a certified legal compliance solution. Applies DICOM PS3.15 principles and Safe Harbor concepts; legal review under **Nghị định 13/2023/NĐ-CP** and applicable Vietnamese personal data protection law is required before use on real patient data.

## Status

**Phase:** Stages 1–6, benchmarks (`v1–v5`), FastAPI + React/TS SPA (`web/`), C-STORE, and Celery/MinIO/PG stack verified ([docs/BENCHMARK_RESULTS.md](docs/BENCHMARK_RESULTS.md)). Live 6-container `docker compose up --build -d` + `smoke_e2e_docker.py` passed (`BUG-008`). Local dev: `.\start_local.bat` (`:8000` / `:5173`, synthetic only). See [docs/CHECKLIST.md](docs/CHECKLIST.md).

## Observed Headline Results (`vn_strict_v1@1.0.0`, `seed=42`/`1042`, 4-core CPU)

Zero real patient PHI; no **RSNA CTP** comparison claimed (RSNA CTP was not executed). Full tables, ablations, and failure gallery live in [docs/BENCHMARK_RESULTS.md](docs/BENCHMARK_RESULTS.md).

| Evaluation | Dataset & Unit | Key Metric (Clopper-Pearson 95% CI) | Status |
| --- | --- | --- | --- |
| Metadata & Private Tags | `Pseudo-PHI-DICOM-Data` (`n=200` files, `7,671` non-empty tags) | `meddeid_vn_full`: `7,671/7,671` (`[99.95%, 100.00%]`); `deid==0.4.13`: `935/7,671`; `dicom-anonymizer==2.1.0`: `7,671/7,671` | **PASS** |
| 3D Modality Gate | `CT`/`MR`/`PT` (`n=128` files) | `128/128` rejected (`[97.16%, 100.00%]`, `UNSUPPORTED_MODALITY`) | **PASS** |
| Pixel Burn-In (Montgomery v3) | `125` held-out CXRs × `8` VN spans (`n=1,000`) | `1/1,000` (`[0.00%, 0.56%]`); `60.0%` quar; `0/50` lung (`[0.00%, 7.11%]`) | Reported |
| Pixel Burn-In (NIH CC0 v3) | `125` held-out CXRs × `8` VN spans (`n=1,000`) | Emitted leaks `2/1,000` (`0.2%`, `[0.02%, 0.72%]`); `36.0%` quarantine | Reported |
| Pooled CXR v3 (`pad=6` + canvas) | `250` CXRs (`n=2,000` spans; 3/3 leaks = marker hits) | System `3/2,000` (`[0.03%, 0.44%]`); emitted `3/1,040` (`[0.06%, 0.84%]`) | **PASS** (system) |
| Pooled CXR v4 (`+ONNX v2 0.75`) | `250` CXRs (`n=2,000`) | Sys `2/2,000` (`[0.01%, 0.36%]`, cl `[0.00%, 0.25%]`); Mont `0/1,000` (`[0.00%, 0.37%]`); NIH `2/1,000` (`[0.02%, 0.72%]`) | Reported |
| **Pooled CXR v5 (`+ONNX v3` hard-neg)** | `250` CXRs (`n=2,000`; bound) | **Sys `1/2,000` (`[0.00%, 0.28%]`, cl `[0.00%, 0.15%]`)**; NIH `0/1,000` (`[0.00%, 0.37%]`); Mont `1/1,000` (`[0.00%, 0.56%]`) | **PASS** (CXR) |
| Real 2D `CR`/`DX`/`MG` E2E (`v3`) | `Pseudo-PHI-DICOM-Data` (`n=72`) | `66/72` `CLEAN` (`[82.74%, 96.88%]`), `239/239` priv (`[98.47%, 100.00%]`), `2/2` HMAC (`[15.81%, 100.00%]`) | **PASS** |
| Real Multi-Frame US E2E | `LiverUS-107` (`3` US, `114` fr.) | **`v3`/`v5`: `3/3` `CLEAN` (`[29.24%, 100.00%]`)**, `15/15` priv (`[78.20%, 100.00%]`), `6/6` ROI (`[54.07%, 100.00%]`) | **PASS** (`v3`/`v5`) |

## Central Claim

On public TCIA DICOMs, MedDeID-VN matches `dicom-anonymizer==2.1.0` (`7,671/7,671`) and exceeds self-implemented PS3.15 Basic Profile and `deid==0.4.13` (`935/7,671`) on metadata/private-tag PHI recall, adds Stage 3 Vietnamese pixel burn-in redaction while preserving DICOM structure, transfer syntax, photometric interpretation, and keeping central-lung zones unredacted on passed cases, and quarantines uncertain cases. (No pixel comparison against `dicom-anonymizer` was executed.)

All reported figures must include **Clopper-Pearson 95% confidence intervals (CI)**, sample size, and unit of analysis. No absolute safety claims are made (see [AGENTS.md](AGENTS.md) and [docs/DATA_AND_COMPLIANCE.md](docs/DATA_AND_COMPLIANCE.md)).

## Target Evaluation Metrics

| Metric | Target / Reporting Rule |
| --- | --- |
| Tag-level PHI recall | Reported with Clopper-Pearson 95% CI, per-tag unit |
| Pixel-level PHI recall | Reported with Clopper-Pearson 95% CI, per-PHI-span unit |
| Pixel leak rate (95% upper bound) | Target ≤ 0.5% upper bound on ≥ 1,000 synthetic burn-in PHI samples; otherwise report honestly and tighten quarantine |
| Anatomical False Redaction Rate | Measured vs lung mask; no central lung box on passed cases |
| Quarantine rate | Reported as the operational cost of fail-closed design |
| Output file validity | 100% of outputs either valid (`dciodvfy` / structural check) or quarantined |
| CPU latency & throughput | Cases/min on CPU with documented hardware spec |

## High-Level DICOM Pipeline

```mermaid
flowchart LR
    A["Ingest<br/>(CLI / C-STORE / API)"] --> B["Stage 1<br/>Metadata Whitelist"]
    B --> C["Stage 2<br/>HMAC Linkage & Shift"]
    C --> D["Stage 3<br/>ROI OCR & Redaction<br/>(+ 2nd-Pass Check)"]
    D --> E["Stage 4<br/>Re-encode & Validate"]
    E --> F{"Stage 5<br/>Fail-Closed Gate"}
    F -- "Pass" --> G["Stage 6<br/>Clean Output + PHI-Free Audit Log"]
    F -- "Uncertain / Error" --> Q["Quarantine Queue<br/>(Manual Review)"]
```

Detailed stage contracts, UI screens, and AI engineering workflows live in [docs/ARCHITECTURE_AND_PIPELINE.md](docs/ARCHITECTURE_AND_PIPELINE.md).

## Documentation Map

| File | Purpose |
| --- | --- |
| [AGENTS.md](AGENTS.md) | Single Source of Truth for AI agents (Read-First Gate, invariants, doc-sync) |
| [CLAUDE.md](CLAUDE.md) | Pointer redirecting Claude Code to `AGENTS.md` |
| [CHANGELOG.md](CHANGELOG.md) | Keep-a-Changelog history of releases, features, and fixes |
| [docs/CHECKLIST.md](docs/CHECKLIST.md) | Master checklist of governance, docs, code, release gates, and cut order |
| [docs/ARCHITECTURE_AND_PIPELINE.md](docs/ARCHITECTURE_AND_PIPELINE.md) | 6-stage DICOM pipeline, infra, web platform views, and AI workflow pipeline |
| [docs/DICOM_PROFILE_AND_CRYPTO.md](docs/DICOM_PROFILE_AND_CRYPTO.md) | Whitelist tags, element-class matrix, HMAC/date-shift/UID specs, key mgmt |
| [docs/BENCHMARK_PROTOCOL.md](docs/BENCHMARK_PROTOCOL.md) | Datasets, baselines, ablations, metrics, 95% CI rules, failure gallery |
| [docs/BENCHMARK_RESULTS.md](docs/BENCHMARK_RESULTS.md) | Observed v1–v5 results, TCIA 2D & `LiverUS-107` E2E (95% CI) |
| [docs/DATASET_CHECKLIST.md](docs/DATASET_CHECKLIST.md) | Download checklist for datasets, lung masks, VN fonts, and baseline tools |
| [docs/DATA_AND_COMPLIANCE.md](docs/DATA_AND_COMPLIANCE.md) | Data statement, licensing, Nghị định 13/2023/NĐ-CP framing, limitations |
| [docs/DECISIONS.md](docs/DECISIONS.md) | Architecture Decision Records (ADRs) |
| [docs/BUG_LOG.md](docs/BUG_LOG.md) | Living bug root-cause, regression test, and doc-sync ledger |
| [.agents/rules/](.agents/rules/) | Antigravity always-on rules (Read-First, Safety/Claims, Doc-Sync) |
| [.agents/workflows/](.agents/workflows/) | Actionable AI workflows (plan, TDD feature, bugfix+docs, verify/release) |
| [.agents/skills/](.agents/skills/) | Shared Antigravity/Codex skills (`codex-verify`, `dicom-deid-guard`, `meddeid-architecture-review`) |

## Tech Stack

- **Core Library & CLI:** Python, `pydicom`, `pylibjpeg`/`gdcm` (compressed & multi-frame DICOM)
- **Burn-in OCR:** RapidOCR or PaddleOCR (tuned for Vietnamese diacritics) + regex (Name, DOB, CCCD, thẻ BHYT)
- **DICOM Listener:** `pynetdicom` (C-STORE receiver & forwarder)
- **API & Web Platform:** FastAPI + Nordic Winter Editorial SPA (`web/`, Vite/React/TS/Tailwind, `ADR-007`; 15m in-memory TTL)
- **Stage 3 AI/ML Extension:** Optional Kaggle GPU T4 `YOLOv8n` ONNX detector (`ml/`, `ADR-008`; v3 hard-neg trained & `v5` benchmarked, SHA-256 bound)
- **Queue, Storage & Audit:** Celery + Redis, MinIO, PostgreSQL (PHI-free audit log)
- **Packaging & QA:** Docker Compose (single-command run), `pytest`, GitHub Actions CI, `dciodvfy` or equivalent structural validation

## Scope Note

MedDeID-VN is a standalone DICOM tool focused on **2D modalities** (X-ray, ultrasound, 2D images). It does not process 3D craniofacial reconstruction risk and is not claimed to be end-to-end integrated with external PNG/JPG chest X-ray datasets.
