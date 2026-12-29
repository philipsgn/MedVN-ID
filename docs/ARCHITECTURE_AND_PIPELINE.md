# Architecture and Pipeline Specifications

## 1. MedDeID-VN DICOM Processing Pipeline

```mermaid
flowchart TD
    IN["Ingest<br/>CLI Batch | pynetdicom C-STORE | FastAPI (in-memory, 15m TTL)"] --> S1
    S1["Stage 1: Metadata Whitelist Engine<br/>Drop unknown, Private, 60xx, 50xx, 0088,0200, SQ, free text, SR"] --> S2
    S2["Stage 2: Crypto Longitudinal Linkage<br/>HMAC-SHA256 IDs, date shift k, 2.25.<dec> UIDs"] --> S3
    S3["Stage 3: Pixel Burn-In Redaction<br/>US 0018,6011 / CXR ROI -> OCR (VN) + regex -> redact all -> 2nd-pass OCR"] --> S4
    S4["Stage 4: Re-encode & Structural Validation<br/>pylibjpeg/gdcm transfer syntax + photometric + dciodvfy/re-read"] --> S5
    S5{"Stage 5: Fail-Closed Gate<br/>Any trigger fired?"}
    S5 -- "No (Clean)" --> S6["Stage 6: Emit Clean Output<br/>MinIO / C-STORE forward + PHI-free Audit Log (PostgreSQL)"]
    S5 -- "Yes (Uncertain / Error)" --> Q["Quarantine Queue<br/>Manual Review + PHI-free Audit Log"]
```

### Stage Contracts

| Stage | Inputs | Responsibilities | Fail-Closed Trigger |
| --- | --- | --- | --- |
| **Ingest** | `.dcm`, DICOMDIR, C-STORE stream, HTTP upload | Parse safely; strip source filename/path; enforce 15-min in-memory TTL on web demo | Corrupt/unreadable file or unsupported modality |
| **1. Metadata Whitelist** | `pydicom.Dataset`, active profile | Keep only whitelisted tags; remove Private Tags, Overlay `60xx`, Curve `50xx`, Icon `0088,0200`, nested sequences, free text, DICOM SR free text, File Meta leaks; set `0012,0062`, `0012,0063` | Unknown/non-whitelisted tag flagged for manual profile decision |
| **2. Crypto Linkage** | Filtered dataset, `K_project` | Compute `HMAC-SHA256` PatientID/AccessionNumber obeying VR limits; derive patient date shift `k`; remap UIDs (`2.25.<dec>`) consistently | Missing/invalid `K_project` or VR length violation |
| **3. Pixel Burn-In** | Pixel array, modality, tags | Determine ROI (US via `0018,6011`; CXR border or strict full-image). Resolve modality *before* OCR init via `resolve_ocr_mode_for_modality` (`auto`: `CR`/`DX` -> `hybrid_onnx`, `US`/`MG`/`XA`/`RF`/`SC`/`OT` -> `rapidocr`). VN regex + safe-mode redact **all** text in ROI + **2nd-pass OCR**. Update `0028,0301` | Low OCR confidence, residual text on 2nd-pass OCR, invalid threshold/ONNX path, pixel/frame bounds exceeded, timeout, or OCR exception |
| **4. Re-encode & Validate** | Modified dataset + pixels | Preserve transfer syntax & photometric interpretation (compressed, multi-frame via `pylibjpeg`/`gdcm`). Re-read output and run `dciodvfy` or equivalent structural check | Re-read failure, frame mismatch, or validation error |
| **5. Quarantine Gate** | Stage 1–4 status + reason codes | Single fail-closed choke point deciding `CLEAN` vs `QUARANTINE` | Any upstream trigger or missing validation pass |
| **6. Audit & Emit** | Decision, clean bytes or hold ref | Write **PHI-free** audit record to PostgreSQL (action, tag category, hashed case ID, outcome, reason code, profile version). Emit clean DICOM to MinIO / C-STORE forward or hold in Quarantine Queue | Audit write failure aborts release (fail-closed) |

### Top-5 Failure Modes & Pre-Build Guards

| # | Failure Mode | Pre-Build Guard |
| --- | --- | --- |
| 1 | Malformed/corrupt DICOM or unsupported transfer syntax | Safe `pydicom` parse + `pylibjpeg`/`gdcm` fallback; fail-closed quarantine on decode error |
| 2 | OCR timeout, low confidence, or Vietnamese diacritic miss | Per-frame timeout + confidence floor + safe-mode redact all text in ROI + mandatory 2nd-pass OCR → quarantine |
| 3 | Hidden PHI in Private Tags, nested `SQ`, `60xx`/`50xx`, `0088,0200`, or filenames | Recursive whitelist-only engine + hashed output filenames |
| 4 | VR length overflow or inconsistent UID/date linkage (`SH`>16, `LO`>64, `UI`>64) | Deterministic HMAC truncation/encoding + strict VR validator before emit |
| 5 | PHI leak into PostgreSQL audit logs or public demo persistence | Structured PHI-free audit schema + in-memory 15-min TTL + synthetic-only demo guard |

---

## 2. Deployment & Infrastructure Architecture

```mermaid
flowchart LR
    UI["Web Platform (web/)<br/>Vite + React + TS"] --> API["FastAPI<br/>(in-memory, 15m TTL)"]
    SC["PACS / Modality"] --> LST["pynetdicom C-STORE<br/>Listener"]
    CLI["Batch CLI"] --> QRY["Celery + Redis<br/>Job Queue"]
    API --> CORE["MedDeID-VN Core<br/>(Stages 1-5)"]
    LST --> CORE
    QRY --> CORE
    CORE -- "CLEAN" --> MINIO["MinIO<br/>Clean DICOM Store"]
    CORE -- "QUARANTINE" --> QQ["Quarantine Queue<br/>Manual Review"]
    CORE --> PG["PostgreSQL<br/>PHI-Free Audit Log"]
```

- **Packaging:** One-command `docker-compose.yml` running FastAPI, React/Nginx web platform (`web/`), Celery worker, Redis, MinIO, and PostgreSQL (`ADR-007`).
- **Public Demo Safety:** Strictly in-memory, 15m TTL, synthetic/redistributable data only.
- **API Guardrails & Telemetry (`api/app.py`):** Pre-multipart `413` caps (`50 MB` / `100 MB` `16`-file batch), pixel/frame caps, semaphore + single-settlement timeout, LRU `InMemoryCaseStore` (`64` / `256 MB`, 15m TTL reaper), atomic `/deidentify/batch` + token-gated `.zip`, `GET /metrics`, `persistence_mode` boundary (`memory`=`403`; `postgres` requires MinIO or `MEDDEID_ALLOW_LOCAL_STORAGE=1`, single-process SHA-256 `Idempotency-Key` `409`, strict regex `AsyncResult`).
- **Storage & Async Worker (`src/meddeid_vn/storage.py`, `audit.py`, `worker/tasks.py`):** Isolated `raw`/`clean`/`quarantine` zones (`LocalStorageSink` symlink/root/temp guards, `MinioStorageSink` `secure=True` default + `max_bytes`), `PostgresQuarantineStore` (`LIMIT`, allowlisted `resolve()`, preserves resolved history), and `execute_deid_object_job` (audit-before-emit, `require_postgres`, `raw_deleted`/`quarantine_persisted` tracking, blocks env `noop`).
- **C-STORE Listener (`listener/cstore_server.py`):** Uses `build_ocr_engine_from_env` (forbids `noop`) and `build_audit_sink_from_env` with audit-before-emit.

### Web Platform Views (`web/`, Nordic Winter Editorial)

- **Main Operational Platform (`/` — zero engineering links shown):**
  1. **De-ID Workspace (Default):** Drag-and-drop `.dcm` upload, 1-click synthetic Vietnamese phantom demo, obsidian Radiology Viewing Bay with champagne before/after split-slider, PHI-free audit receipt, and Clean DICOM download.
  2. **Quarantine Desk:** Manual review workflow for held cases (approve/reject with reason code, logged PHI-free).
- **Direct-URL Engineering Console (hidden from main nav; `/engineering`):**
  3. **Pipeline & AI Models (`/engineering/models`):** 6-stage Data Engineering topology, infra stack, CPU `RapidOCR v3`, and optional Kaggle T4 `YOLOv8n` ONNX detector (`ml/`, pending run).
  4. **System Verification (`/engineering/verification`):** QA ledger with metadata baselines, pixel v3 Clopper-Pearson 95% CI, and `LiverUS-107` multi-frame US results (RSNA CTP not executed).

---

## 3. AI Engineering Workflow Pipeline

```mermaid
flowchart LR
    R["1. Read-First Gate<br/>AGENTS + CHECKLIST + BUG_LOG + specs"] --> P["2. Plan<br/>workflow 01 -> docs/plans/"]
    P --> E["3. Execute (TDD)<br/>workflow 02 (Red-Green-Refactor)"]
    E --> V{"4. Test & Verify<br/>pytest + DICOM valid + PHI check"}
    V -- "Fail" --> F["5a. Bug Fix<br/>workflow 03: Repro Test -> Root Cause -> Fix"]
    V -- "Pass" --> X{"5. Codex Cross-Verify<br/>codex-verify (read-only)"}
    X -- "Confirmed Defect" --> F
    F --> S["6. Mandatory Doc-Sync<br/>BUG_LOG + CHECKLIST + specs + CHANGELOG"]
    X -- "Approved" --> S
    S --> C["7. Atomic Commit"]
    C -- "Next Cycle" --> R
```

Every rule, workflow, and workspace skill referenced above lives in `.agents/rules/`, `.agents/workflows/`, and `.agents/skills/` and is indexed in [AGENTS.md](../AGENTS.md). When a milestone completes, run `.agents/workflows/04-verify-and-release.md` before tagging or publishing metrics.
