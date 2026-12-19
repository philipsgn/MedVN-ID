---
name: meddeid-architecture-review
description: Architecture, boundary, audit-log, demo-safety, and benchmark-claims review checklist for MedDeID-VN before merging changes, UI screens, infra configs, or releases.
---

# MedDeID-VN Architecture & Claims Review (`meddeid-architecture-review`)

Use this skill alongside globally installed `superpowers` and `gravitas` skills (no duplication needed) when reviewing architectural changes, API/UI/worker/listener additions, Docker configs, or benchmark reports. Read `docs/ARCHITECTURE_AND_PIPELINE.md`, `docs/BENCHMARK_PROTOCOL.md`, and `docs/DATA_AND_COMPLIANCE.md` first.

## 1. Pipeline & Component Boundaries

- [ ] Single fail-closed choke point (**Stage 5 Quarantine Gate**) controls every emission path (CLI, `pynetdicom` C-STORE listener, FastAPI/Streamlit, Celery worker).
- [ ] Audit write failure in **Stage 6** aborts release (never emit unaudited outputs).
- [ ] Core library (`src/meddeid_vn/`) stays decoupled from UI/API/queue transport layers.
- [ ] Single-command `docker-compose.yml` reproducibility and fixed seeds remain intact.

## 2. PHI-Free Audit Log & Demo Safety

- [ ] **PostgreSQL audit log schema** records only: action, tag class/category, hashed case ID, outcome status, quarantine reason code, and profile version — **zero PHI**, zero raw IDs, zero `K_project` fragments.
- [ ] **Public demo constraints (FastAPI + Streamlit):**
  - Strictly in-memory processing with **15-minute auto-delete TTL**.
  - Accepts/displays **synthetic or redistributable data only** (no **CheXpert** or real hospital PHI; respect `MIDRC-RICORD-1c` `CC BY-NC 4.0`).
  - Visible disclaimer banner matching `docs/DATA_AND_COMPLIANCE.md` (not a diagnostic device; not certified legal compliance; requires review under **Nghị định 13/2023/NĐ-CP**).
- [ ] **3 Streamlit views aligned:** Compliance Diff Inspector, Benchmark Report, Quarantine Queue.

## 3. Benchmark, Data-Split & Anti-Hype Claims

- [ ] Disjoint tuning vs held-out eval sets (fonts, sizes, contrasts, positions separated for ≥ 1,000 synthetic burn-in PHI spans; real burned-in text subset reported separately).
- [ ] Real baselines executed (`dicom-anonymizer`, `deid`, PS3.15 self-impl) plus ablations; **no** RSNA CTP claims unless actually run.
- [ ] Every proportion includes **Clopper-Pearson 95% CI**, sample size `n`, and unit of analysis.
- [ ] Failure analysis gallery covers blurry text, rib overlap, unusual fonts, and Vietnamese diacritic errors.
- [ ] Zero banned wording ("guaranteed", "0% leak", "100% safe", "HIPAA compliant", "complies with Decree 13").
- [ ] 2D modality boundary preserved (X-ray, ultrasound, 2D images — no 3D craniofacial claims; standalone DICOM tool).

## 4. Documentation & Governance Sync

- [ ] Every modified/added `.md` file is strictly `< 8,192` bytes and all relative links resolve.
- [ ] `docs/CHECKLIST.md`, `CHANGELOG.md`, `docs/DECISIONS.md` (for trade-offs), and `docs/BUG_LOG.md` (for bugs) updated consistently.
