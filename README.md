# MedDeID-VN

**Multi-layer, fail-closed DICOM de-identification system preserving longitudinal visit linkage for teleradiology consultation and research data sharing.**

> **Disclaimer:** Research and operational-support tooling only. Not a diagnostic medical device and not a certified legal compliance solution. Applies DICOM PS3.15 principles and Safe Harbor concepts; legal review under **Nghị định 13/2023/NĐ-CP** and applicable Vietnamese personal data protection law is required before use on real patient data.

## Status

**Phase:** Core Stages 1–6, benchmark suite, FastAPI + Vite/React/TS Web Platform (`web/`), C-STORE, Celery/PostgreSQL-audit stack, and v3 risk verification completed (see [docs/BENCHMARK_RESULTS.md](docs/BENCHMARK_RESULTS.md)). `docker compose config --quiet` passed; live `docker compose up` deferred until final release. On Windows local dev, run `.\start_local.bat` to launch FastAPI (`:8000`) and the web console (`:5173`) on synthetic demo data.
See [docs/CHECKLIST.md](docs/CHECKLIST.md) for current completion state.

## Observed Headline Results (`vn_strict_v1@1.0.0`, `seed=42`/`1042`, 4-core CPU)

Zero real patient PHI; no **RSNA CTP** comparison claimed (RSNA CTP was not executed). Full tables, ablations, and failure gallery live in [docs/BENCHMARK_RESULTS.md](docs/BENCHMARK_RESULTS.md).

| Evaluation | Dataset & Unit | Key Metric (Clopper-Pearson 95% CI) | Status |
| --- | --- | --- | --- |
| Metadata & Private Tags | `Pseudo-PHI-DICOM-Data` (`n=200` files, `7,671` non-empty tags) | `meddeid_vn_full`: `7,671/7,671` (`[99.95%, 100.00%]`); `deid==0.4.13`: `935/7,671`; `dicom-anonymizer==2.1.0`: `7,671/7,671` | **PASS** |
| 3D Modality Gate | `CT`/`MR`/`PT` (`n=128` files) | `128/128` rejected (`UNSUPPORTED_MODALITY`) | **PASS** |
| Pixel Burn-In (Montgomery v3) | `125` held-out CXRs × `8` VN spans (`n=1,000`) | Emitted leaks `1/1,000` (`0.1%`, `[0.00%, 0.56%]`); `60.0%` quarantine; `0/50` central lung hits | Reported |
| Pixel Burn-In (NIH CC0 v3) | `125` held-out CXRs × `8` VN spans (`n=1,000`) | Emitted leaks `2/1,000` (`0.2%`, `[0.02%, 0.72%]`); `36.0%` quarantine | Reported |
| Pooled CXR v3 (`pad=6` + border canvas) | `250` CXRs (`n=2,000` spans; 3/3 leaks = marker collisions) | System-level `3/2,000` (`0.15%`, **`[0.03%, 0.44%]`**); emitted-only `3/1,040` (`[0.06%, 0.84%]`) | **PASS** (system) |
| Real Multi-Frame US E2E | `LiverUS-107` (`3` GE `US` DICOMs, `114` frames, `YBR_FULL`) | `3/3` `CLEAN`, `5/5` private elements removed, `2/2` `(0018,6011)` ROIs intact | **PASS** |

## Central Claim

On an evaluation set with independent ground truth, MedDeID-VN reduces PHI exposure relative to a self-implemented DICOM PS3.15 Basic Profile baseline and real open-source tools (`dicom-anonymizer`, `deid`) without corrupting diagnostic image data, and quarantines uncertain cases instead of emitting them.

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
| [docs/BENCHMARK_RESULTS.md](docs/BENCHMARK_RESULTS.md) | Observed v1 results (`Pseudo-PHI` `n=200` + Montgomery `1,000` VN spans, 95% CI) |
| [docs/DATASET_CHECKLIST.md](docs/DATASET_CHECKLIST.md) | Download checklist for datasets, lung masks, VN fonts, and baseline tools |
| [docs/DATA_AND_COMPLIANCE.md](docs/DATA_AND_COMPLIANCE.md) | Data statement, licensing, Nghị định 13/2023/NĐ-CP framing, limitations |
| [docs/DECISIONS.md](docs/DECISIONS.md) | Architecture Decision Records (ADRs) |
| [docs/BUG_LOG.md](docs/BUG_LOG.md) | Living bug root-cause, regression test, and doc-sync ledger |
| [.agents/rules/](.agents/rules/) | Antigravity always-on rules (Read-First, Safety/Claims, Doc-Sync) |
| [.agents/workflows/](.agents/workflows/) | Actionable AI workflows (plan, TDD feature, bugfix+docs, verify/release) |
| [.agents/skills/](.agents/skills/) | Shared Antigravity/Codex skills (`codex-verify`, `dicom-deid-guard`, `meddeid-architecture-review`) |

## Planned Tech Stack

- **Core Library & CLI:** Python, `pydicom`, `pylibjpeg`/`gdcm` (compressed & multi-frame DICOM)
- **Burn-in OCR:** RapidOCR or PaddleOCR (tuned for Vietnamese diacritics) + regex (Name, DOB, CCCD, thẻ BHYT)
- **DICOM Listener:** `pynetdicom` (C-STORE receiver & forwarder)
- **API & Web Platform:** FastAPI + Nordic Winter Editorial SPA (`web/`, Vite/React/TS/Tailwind, `ADR-007`; 15m in-memory TTL)
- **Stage 3 AI/ML Extension:** Optional Kaggle GPU T4 `YOLOv8n` ONNX detector (`ml/`, `ADR-008`; script ready, training run pending)
- **Queue, Storage & Audit:** Celery + Redis, MinIO, PostgreSQL (PHI-free audit log)
- **Packaging & QA:** Docker Compose (single-command run), `pytest`, GitHub Actions CI, `dciodvfy` or equivalent structural validation

## Scope Note

MedDeID-VN is a standalone DICOM tool focused on **2D modalities** (X-ray, ultrasound, 2D images). It does not process 3D craniofacial reconstruction risk and is not claimed to be end-to-end integrated with external PNG/JPG chest X-ray datasets.
