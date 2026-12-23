# MedDeID-VN Benchmark Results (v1 Measured Baseline)

All results below were executed directly on this machine with fixed seed `42` and zero real patient PHI. No comparison against **RSNA CTP** is claimed (RSNA CTP was **not** executed).

- **Profile:** `vn_strict_v1@1.0.0`
- **Hardware:** `Intel64 Family 6 Model 140 Stepping 2, GenuineIntel` (`4` logical cores, Windows)
- **Date:** `2026-12-23`

---

## 1. Part A — Real Metadata & Private Tags (`Pseudo-PHI-DICOM-Data`, `n=200` files)

Stratified sample from `data/raw/pseudo_phi_dicom_data/` (all 72 2D `CR`/`DX`/`MG` + 128 stratified `CT`/`MR`/`PT`: `{'CR': 4, 'CT': 44, 'DX': 10, 'MG': 58, 'MR': 42, 'PT': 42}`), spanning GE, SIEMENS, Philips, FUJIFILM, and TOSHIBA Private Tags. Unit of analysis: **per DICOM tag** (`8,020` total tags evaluated: `1,513` standard PHI + `6,507` private tags).

| System | Version | Std PHI | Private Tags | Combined Recall (Clopper-Pearson 95% CI) | Wall Time | Tool Errors |
| --- | --- | --- | --- | --- | --- | --- |
| `no_op` | baseline | 65/1,513 | 284/6,507 | 349/8,020 (4.4%, 95% CI [3.92%, 4.82%]) | 1.2s | 0 |
| `ps315_basic` | self-impl | 1,000/1,513 | 284/6,507 | 1,284/8,020 (16.0%, 95% CI [15.21%, 16.83%]) | 1.0s | 0 |
| `dicom-anonymizer` | `2.1.0` | 1,513/1,513 | 6,507/6,507 | 8,020/8,020 (100.0%, 95% CI [99.95%, 100.00%]) | 2.1s | 0 |
| `deid` | `0.4.13` | 1,000/1,513 | 284/6,507 | 1,284/8,020 (16.0%, 95% CI [15.21%, 16.83%]) | 8.5s | 0 |
| `meddeid_vn_full` | `vn_strict_v1@1.0.0` | 1,513/1,513 | 6,507/6,507 | 8,020/8,020 (100.0%, 95% CI [99.95%, 100.00%]) | 0.6s | 0 |
| `meddeid_vn_no_private_strip` | ablation | 1,513/1,513 | 284/6,507 | 1,797/8,020 (22.4%, 95% CI [21.50%, 23.34%]) | 0.7s | 0 |

- **Empty-tag denominator note:** `no_op` counts `349/8,020` tags (`65` standard + `284` private) that were already empty strings in the source TCIA headers. A v2 scorer should exclude pre-empty tags from the denominator (`n=7,671`).
- **Ablation impact:** Removing Private Tag stripping drops recall by **6,223 tags (`-77.6 pp`)**.
- **Stage 5 3D Modality Gate:** Rejected **`128/128`** `CT`/`MR`/`PT` files (`UNSUPPORTED_MODALITY`, header-only check).

---

## 2. Part B — Pixel Burn-In (`NLM-MontgomeryCXRSet`, `125` held-out CXRs × `8` VN spans = `1,000` spans)

First `13` sorted Montgomery CXRs reserved as tuning-only; remaining `125` CXRs resized to `800×800` with strictly disjoint eval fonts (`cour.ttf`, `georgia.ttf`, `consola.ttf`), sizes (`15`/`17`/`19`), and Vietnamese diacritic synthetic PHI strings, run with `rapidocr-onnxruntime==1.4.4`.

| Metric | Observed Value (Clopper-Pearson 95% CI) | Target / Status |
| --- | --- | --- |
| Passed / Quarantined images | `59` passed / `66` quarantined (`52.8%`, 95% CI `[43.67%, 61.79%]`) | Reported as fail-closed cost |
| Quarantine reasons | `LOW_OCR_CONFIDENCE`: `24`, `RESIDUAL_TEXT_SECOND_PASS`: `49` | Images may trigger both |
| Emitted spans redacted (passed cases, per span) | `434/472` (`91.9%`, 95% CI `[89.12%, 94.24%]`) | Below target — see below |
| Emitted leak rate vs all `1,000` spans (per span) | `38/1,000` (`3.8%`, 95% CI `[2.70%, 5.18%]`) | **MISS** vs `≤ 0.5%` target (v1) |
| Anatomical False Redaction Rate (passed cases) | mean `0.546%`, max `4.190%` | Published vs manual masks |
| Central lung hits on passed cases | **`0 / 59`** | **PASS** |
| Ablation: minus 2nd-pass OCR | passed=`101`, emitted_leaked=`65/808` | 2nd pass cuts leaked spans `65 → 38` |
| CPU throughput (est. single-pass) | `19.7` cases/min (`381.1s` total for 125 CXRs) | 4-core CPU |

---

## 3. Honest Assessment & Next Optimization (v2 Hypothesis)

- **What passed:** Metadata/private-tag stripping matches `dicom-anonymizer==2.1.0` (`8,020/8,020`, `95% CI [99.95%, 100.00%]`) while running **3.5× faster** (`0.6s` vs `2.1s`), Stage 5 blocked `128/128` 3D files, and `0/59` passed CXRs overlapped the central lung zone.
- **What missed (reported transparently):** v1 `RapidOCR` default weights emitted `38/1,000` unredacted/under-covered spans (`3.8%`, 95% CI `[2.70%, 5.18%]`), missing the `≤ 0.5%` target while quarantining `52.8%` of images.
- **Likely causes & v2 plan:** (1) `0 px` redaction-box padding clips Vietnamese diacritics/descenders and drops coverage below `85%`; (2) default `RapidOCR` PP-OCR weights miss small serif/monospace Vietnamese diacritics; (3) real ultrasound DICOM `LiverUS-107` (`B-MODE-AND-CEUS-LIVER`, 3 multi-frame GE files with `(0018,6011)`) has passed Stage 1–2 ROI preservation checks (`same_rois=True`) and is pending full multi-frame pixel benchmark + visual failure-case gallery.
