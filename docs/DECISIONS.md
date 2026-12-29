# Architecture Decision Records (ADRs)

Record every non-trivial architectural, safety, or governance decision here. Never silently reverse an `Accepted` ADR — propose a superseding entry and sync impacted docs. Format: `Date`, `Status`, `Context`, `Decision`, `Consequences`.

---

### ADR-001: Whitelist-Only Metadata De-Identification over Blacklist
- **Date:** 2026-12-19 | **Status:** Accepted
- **Context:** Private Tags, nested sequences, `60xx`/`50xx`, and free-text fields leak PHI under blacklists.
- **Decision:** Enforce a versioned **whitelist** profile in Stage 1; drop unlisted tags (or quarantine if flagged).
- **Consequences:** Lower leak risk; requires versioned profiles recorded in `(0012,0063)`.

### ADR-002: Stateless HMAC-SHA256 Longitudinal Linkage & Consistent Date Shift
- **Date:** 2026-12-19 | **Status:** Accepted
- **Context:** Multi-visit linkage is needed without a central re-identification mapping database.
- **Decision:** Derive `PatientID` (`LO` ≤ 64), `AccessionNumber` (`SH` ≤ 16), UIDs (`2.25.<dec>` ≤ 64), and date shift `k` via `HMAC-SHA256(K_project, value)`.
- **Consequences:** Zero mapping table; preserves inter-visit intervals. Losing `K_project` breaks linkage; exposing it risks offline correlation of low-entropy IDs.

### ADR-003: Fail-Closed Quarantine Gate with 2nd-Pass OCR Verification
- **Date:** 2026-12-19 | **Status:** Accepted
- **Context:** Single-pass OCR risks silently exporting readable burned-in PHI.
- **Decision:** Redact **all** text spans in active ROI, run **2nd-pass OCR**, and quarantine low confidence, residual text, unknown tag decisions, or invalid output structure.
- **Consequences:** Increases quarantine rate, which must be measured alongside leak-rate 95% upper bound.

### ADR-004: Modular `< 8 KB` Documentation & Pragmatic Bilingual Policy
- **Date:** 2026-12-19 | **Status:** Accepted
- **Context:** `context-mode` enforces an 8 KB single-file cutoff; portfolio needs English clarity plus exact Vietnamese legal terms.
- **Decision:** Keep every tracked `.md` strictly `< 8,192` bytes. Write technical docs in English; keep Vietnamese legal/domain forms (**Nghị định 13/2023/NĐ-CP**, **CCCD**, **thẻ BHYT**).
- **Consequences:** Full-file reads without truncation and accurate local compliance framing.

### ADR-005: Multi-Agent Governance (`AGENTS.md` + `.agents/` + `CLAUDE.md`)
- **Date:** 2026-12-19 | **Status:** Accepted
- **Context:** Multiple AI agents collaborate on MedVN-ID; inconsistent rules risk skipping Read-First or doc-sync.
- **Decision:** `AGENTS.md` as Single Source of Truth, always-on rules in `.agents/rules/`, workflows in `.agents/workflows/`, short `CLAUDE.md` redirect.
- **Consequences:** Uniform Read-First Gate, safety invariants, and mandatory bug-fix doc-sync.

### ADR-006: Independent Verification via Codex CLI & Workspace Skills
- **Date:** 2026-12-19 | **Status:** Accepted
- **Context:** High regression risk warrants an independent review gate without bloating context.
- **Decision:** Keep 3 workspace skills in `.agents/skills/` (`codex-verify`, `dicom-deid-guard`, `meddeid-architecture-review`) and run read-only `codex-cli` checks before commits, High/Critical fixes, and releases.
- **Consequences:** Second-opinion safety layer alongside `pytest`/`dciodvfy`. Never pass PHI/secrets to prompts.

### ADR-007: Replace Streamlit with Vite + React + TypeScript Web Platform (`web/`)
- **Date:** 2026-12-23 (updated 2026-12-25: Nordic Winter Editorial; `/engineering` superseded by `ADR-010`)
- **Status:** Accepted
- **Context:** Streamlit (`ui/app.py`) lacked ergonomics and looked generic instead of a clinical product.
- **Decision:** Build a Nordic Winter Editorial SPA in `web/` (`Vite + React + TS + Tailwind v4`) served behind Nginx in `docker-compose.yml` against FastAPI.
- **Consequences:** Fast, clean clinical UI (`Workspace` + `Quarantine`).

### ADR-008: Optional Kaggle GPU T4 `YOLOv8n` ONNX Burn-In Detector (`ml/`)
- **Date:** 2026-12-25 | **Status:** Accepted (`v2`/`v4` & `v3`/`v5` benchmarked in `docs/BENCHMARK_RESULTS.md`)
- **Context:** Residual `v3` leaks occurred where VN text collided with inverted hospital markers (`PA`/`ERECT`/`(L)`).
- **Decision:** Keep `RapidOCR` as CPU baseline; add lazy `OnnxBurnInDetector` + `HybridBurnInOcrEngine` (`pixel.py`) and leakage-guarded YOLO trainer (`ml/`, `[:13]` tuning cap).
- **Consequences:** Optional ONNX weights plug into Stage 3 without altering fail-closed rules.

### ADR-009: Modality-Aware OCR Routing & Instance-Scoped Case Identity
- **Date:** 2026-12-29 | **Status:** Accepted
- **Context:** In `v4`, CXR-trained ONNX quarantined `LiverUS-107` GE ultrasound (`3/3`), and `PatientID`-anchored case IDs risked multi-instance overwrites.
- **Decision:** In `auto` mode, resolve `Modality` first: `CR`/`DX` → `hybrid_onnx` (when weights exist), others (`US`/`MG`/`XA`/`RF`/`SC`/`OT`) → `RapidOCR v3`. Anchor `hashed_case_id` on `SOPInstanceUID` first (fallback `StudyInstanceUID`, `PatientID`).
- **Consequences:** Eliminates US domain-shift quarantines and multi-instance storage collisions.

### ADR-010: Production UI & Public API Engine Lock-Down
- **Date:** 2026-12-29 | **Status:** Accepted (supersedes `ADR-007` `/engineering` UI)
- **Context:** Exposing model pickers, `/engineering/*` routes, stack names, or `ocr_engine_mode` on public surfaces leaks internals and reads like demo/AI-slop.
- **Decision:** Keep only `Workspace` & `Quarantine` in `web/`. Reject client `ocr_mode` overrides (`400`) on public HTTP endpoints; remove `ocr_engine_mode` (`/health` returns `ok`/`degraded`) and `by_ocr_mode` (`/metrics`). Model selection stays server-side (`MEDDEID_OCR_MODE` / CLI / benchmarks).
- **Consequences:** Single server-managed engine in production with zero internal UI leakage; `docker-compose.yml` healthcheck gates on `status == "ok"`.
