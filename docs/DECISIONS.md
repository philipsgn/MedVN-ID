# Architecture Decision Records (ADRs)

Record every non-trivial architectural, safety, or governance decision here. Never silently reverse an `Accepted` ADR — propose a superseding entry and sync impacted docs.

## ADR Template

Format: `Date`, `Status`, `Context`, `Decision`, `Consequences`.

---

### ADR-001: Whitelist-Only Metadata De-Identification over Blacklist
- **Date:** 2026-12-19
- **Status:** Accepted
- **Context:** Vendor-specific Private Tags, nested sequences, Overlay (`60xx`), Curve (`50xx`), and free-text fields frequently leak PHI when relying on blacklists that miss unknown tags.
- **Decision:** Enforce a versioned **whitelist (allowlist)** profile in Stage 1; every unlisted tag is dropped (or routed to quarantine if flagged for decision).
- **Consequences:** Lower risk of unknown tag leakage; requires maintaining explicit profile versions and recording profile version in `(0012,0063)`.

### ADR-002: Stateless HMAC-SHA256 Longitudinal Linkage & Consistent Date Shift
- **Date:** 2026-12-19
- **Status:** Accepted
- **Context:** Hospitals and researchers need multi-visit longitudinal linkage without maintaining a central re-identification mapping database that becomes a high-value breach target.
- **Decision:** Derive `PatientID` (`LO` ≤ 64), `AccessionNumber` (`SH` ≤ 16), UIDs (`2.25.<dec>` ≤ 64), and per-patient date shift `k` deterministically via `HMAC-SHA256(K_project, value)`.
- **Consequences:** Zero mapping table required; preserves inter-visit intervals across runs. Losing `K_project` permanently breaks linkage to future runs; exposing `K_project` risks offline correlation of low-entropy IDs (CCCD/BHYT/MRN).

### ADR-003: Fail-Closed Quarantine Gate with 2nd-Pass OCR Verification
- **Date:** 2026-12-19
- **Status:** Accepted
- **Context:** Single-pass OCR and permissive redaction risk silently exporting readable burned-in PHI (e.g., blurred text, Vietnamese diacritics, unusual fonts).
- **Decision:** Redact **all** text spans detected in active ROI (not just regex matches), run **2nd-pass OCR** after redaction, and quarantine any study with low confidence, residual text, unknown tag decisions, or invalid output structure.
- **Consequences:** Raises manual review volume (quarantine rate), which must be measured and reported alongside leak rate 95% upper bound.

### ADR-004: Modular `< 8 KB` Documentation & Pragmatic Bilingual Policy
- **Date:** 2026-12-19
- **Status:** Accepted
- **Context:** AI coding agents operating with `context-mode` enforce an 8 KB single-file read cutoff; oversized monolithic specs truncate critical safety rules. Meanwhile, the portfolio targets international engineering standards while addressing Vietnamese healthcare/legal specifics.
- **Decision:** Split documentation into focused topic files, each strictly `< 8,192` bytes. Write technical specs, governance, rules, and workflows in **English**, preserving exact Vietnamese regulatory/domain terms (**Nghị định 13/2023/NĐ-CP**, **CCCD**, **thẻ BHYT**, diacritics).
- **Consequences:** Full-file agent reads without truncation; clear international readability with accurate local compliance framing.

### ADR-005: Multi-Agent Governance (`AGENTS.md` + `.agents/` + `CLAUDE.md`)
- **Date:** 2026-12-19
- **Status:** Accepted
- **Context:** Multiple AI agents (Antigravity, OpenAI Codex, Claude Code) will collaborate on MedVN-ID; inconsistent prompt rules risk skipping Read-First checks or doc-sync after bug fixes.
- **Decision:** Use `AGENTS.md` (no frontmatter) as Single Source of Truth, Antigravity always-on rules in `.agents/rules/`, actionable workflows in `.agents/workflows/`, and a short `CLAUDE.md` redirect. Keep the local multi-project proposal ignored via `.gitignore`.
- **Consequences:** Uniform Read-First Gate, safety invariants, and mandatory bug-fix doc-sync across tools.

### ADR-006: Independent Verification via Codex CLI & Workspace Skills
- **Date:** 2026-12-19 | **Status:** Accepted
- **Context:** DICOM de-identification carries high regression risk, while bulk skill packs bloat context. `superpowers` and `gravitas` already cover generic TDD/debugging, and `codex-cli 0.174.0` is installed locally.
- **Decision:** Add 3 workspace skills in `.agents/skills/` (`codex-verify`, `dicom-deid-guard`, `meddeid-architecture-review`) and use read-only `codex-cli` review as an independent gate before commits, High/Critical fixes, and releases.
- **Consequences:** Second-opinion safety layer alongside `pytest`/`dciodvfy` without context bloat. Findings require triage; prompts never contain PHI or secrets.

### ADR-007: Replace Streamlit with Vite + React + TypeScript Web Platform (`web/`)
- **Date:** 2026-12-23 (updated 2026-12-25: Nordic Winter Editorial redesign)
- **Status:** Accepted
- **Context:** Streamlit (`ui/app.py`) lacked layout ergonomics, and the initial dark-cyan dashboard felt generic and research-paper-heavy instead of a clinical Data Engineering product.
- **Decision:** Remove `ui/` and `streamlit`; build a standalone English SPA in `web/` (Vite, React 18, TypeScript strict, Tailwind CSS v4, `lucide-react`) using the Nordic Winter Editorial palette (`#FAF7F2`/`#143D2B`/`#9E1B32`/`#C89B3C`), `fragma-ui` spring motion tokens, and `prefers-reduced-motion`-safe snowfall toggle. Main platform (`/`) shows strictly **2 operational tabs** (`De-ID Workspace`, `Quarantine Desk`); `Pipeline & AI Models` and `System Verification` live exclusively behind the unlisted direct URL `/engineering` (`/engineering/models`, `/engineering/verification`). Served via `nginx:alpine` in Docker.
- **Consequences:** Clear Data/AI product positioning, smaller Python `service` extra, and clean backend/frontend separation. Requires Node 22+ for local dev builds.

### ADR-008: Optional Kaggle GPU T4 Burn-In Detector (`ml/` + ONNX Stage 3 Adapter)
- **Date:** 2026-12-25
- **Status:** Accepted (Kaggle T4 v2 executed & benchmarked in `docs/BENCHMARK_RESULTS.md`; keep `RapidOCR v3` for `US`)
- **Context:** All 3/3 remaining v3 pixel leaks occurred where Vietnamese burn-in text collided with inverted hospital markers (`PA`/`ERECT`/`(L)`). Hospital deployments must stay CPU-first, while portfolio/engineering workflows benefit from an optional GPU-trained detector.
- **Decision:** Keep `RapidOCR` as the active CPU baseline; add lazy `OnnxBurnInDetector` and `HybridBurnInOcrEngine` in `src/meddeid_vn/pixel.py` plus a leakage-guarded YOLO training pipeline in `ml/` (capping optional Montgomery tuning input to `[:13]`, never touching held-out eval images).
- **Consequences:** Zero extra required dependencies in core `.venv`; future Kaggle T4 ONNX weights plug cleanly into Stage 3 without altering fail-closed quarantine rules. No mAP or leak improvement is claimed until executed and benchmarked.

### ADR-009: Modality-Aware OCR Routing & Instance-Scoped Case Identity
- **Date:** 2026-12-29
- **Status:** Accepted
- **Context:** In `v4`, CXR-trained `YOLOv8n-ONNX` caused domain shift on `LiverUS-107` GE ultrasound (`3/3` quarantined), and `quarantine.py` anchored `hashed_case_id` on `PatientID`, risking overwrites across multiple instances of one patient.
- **Decision:** In `auto` mode, resolve `Modality` before OCR init: route `CR`/`DX` to `hybrid_onnx` (when weights exist) and keep `US`/`MG`/`XA`/`RF`/`SC`/`OT` on `RapidOCR v3` until validated per modality. Anchor `hashed_case_id` on `SOPInstanceUID` first (fallback `StudyInstanceUID`, `PatientID`), keeping longitudinal `PatientID` pseudonymization strictly in Stage 2.
- **Consequences:** Eliminates US domain-shift quarantines and multi-instance storage collisions; requires separate per-modality validation before expanding `HYBRID_AUTO_MODALITIES`.
