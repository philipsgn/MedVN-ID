# MedDeID-VN Benchmark Results (v1 → v2 Controlled Comparison)

All numbers below were executed directly on this machine with fixed seed `42` and zero real patient PHI. No comparison against **RSNA CTP** is claimed (RSNA CTP was **not** executed).

- **Profile:** `vn_strict_v1@1.0.0` (`v2` adds `redaction_padding_px: 6`; `RapidOCR` default weights)
- **Hardware:** `Intel64 Family 6 Model 140 Stepping 2, GenuineIntel` (`4` logical cores, Windows)
- **Date:** `2026-12-23`

---

## 1. Part A — Real Metadata & Private Tags (`Pseudo-PHI-DICOM-Data`, `n=200` files)

Stratified sample from `data/raw/pseudo_phi_dicom_data/` (`{'CR': 4, 'CT': 44, 'DX': 10, 'MG': 58, 'MR': 42, 'PT': 42}`), spanning GE, SIEMENS, Philips, FUJIFILM, and TOSHIBA Private Tags. Unit: **per non-empty DICOM tag** (`7,671` total: `1,448` standard PHI + `6,223` private tags; `349` pre-empty source tags excluded in v2 so `no_op` is `0/7,671`).

| System | Version | Std PHI | Private Tags | Combined Recall (Clopper-Pearson 95% CI) | Wall Time | Errors |
| --- | --- | --- | --- | --- | --- | --- |
| `no_op` | baseline | 0/1,448 | 0/6,223 | 0/7,671 (0.0%, 95% CI [0.00%, 0.05%]) | 0.7s | 0 |
| `ps315_basic` | self-impl | 935/1,448 | 0/6,223 | 935/7,671 (12.2%, 95% CI [11.46%, 12.94%]) | 0.4s | 0 |
| `dicom-anonymizer` | `2.1.0` | 1,448/1,448 | 6,223/6,223 | 7,671/7,671 (100.0%, 95% CI [99.95%, 100.00%]) | 1.1s | 0 |
| `deid` | `0.4.13` | 935/1,448 | 0/6,223 | 935/7,671 (12.2%, 95% CI [11.46%, 12.94%]) | 9.6s | 0 |
| `meddeid_vn_full` | `vn_strict_v1@1.0.0` | 1,448/1,448 | 6,223/6,223 | 7,671/7,671 (100.0%, 95% CI [99.95%, 100.00%]) | 1.4s | 0 |
| `meddeid_vn_no_private_strip` | ablation | 1,448/1,448 | 0/6,223 | 1,448/7,671 (18.9%, 95% CI [18.01%, 19.77%]) | 1.5s | 0 |

- **Ablation impact:** Removing Private Tag stripping drops recall by **6,223 tags (`-81.1 pp`)**.
- **Stage 5 3D Modality Gate:** Rejected **`128/128`** `CT`/`MR`/`PT` files (`UNSUPPORTED_MODALITY`, header-only check).

---

## 2. Part B — Pixel Burn-In (`NLM-MontgomeryCXRSet`, `125` held-out CXRs × `8` VN spans = `1,000` spans)

First `13` sorted Montgomery CXRs reserved as tuning-only; remaining `125` CXRs resized to `800×800` with strictly disjoint eval fonts (`cour.ttf`, `georgia.ttf`, `consola.ttf`), sizes (`15`/`17`/`19`), and Vietnamese diacritic synthetic PHI strings, run with `rapidocr-onnxruntime==1.4.4`.

| Metric | v1 (`pad=0 px`) | **v2 (`pad=6 px`)** | Status vs Target |
| --- | --- | --- | --- |
| Passed / Quarantined images | `59` / `66` (`52.8%`) | **`59` / `66`** (`52.8%`, 95% CI `[43.67%, 61.79%]`) | Reported fail-closed cost |
| Quarantine reasons | `LOW_CONF=24, RESIDUAL=49` | **`LOW_CONF=24, RESIDUAL=48`** | Images may trigger both |
| Emitted spans redacted (passed) | `434/472` (`91.9%`) | **`470/472` (`99.6%`, `[98.48%, 99.95%]`)** | **`+7.7 pp` jump** |
| Emitted leak rate vs all `1,000` | `38/1,000` (`3.8%`, `[2.70%, 5.18%]`) | **`2/1,000` (`0.2%`, `[0.02%, 0.72%]`)** | Point `≤ 0.5%`; **upper `0.72% > 0.5%` (honest miss)** |
| Ablation: minus 2nd-pass OCR | `65/808` leaked | **`10/808` leaked** (`passed=101`) | 2nd pass cuts leaks `10 → 2` |
| Anatomical False Redaction Rate | mean `0.546%`, max `4.190%` | mean **`1.167%`**, max **`6.631%`** | Honest padding trade-off |
| Central lung hits (passed cases) | `0 / 59` | **`0 / 59`** | **PASS** |
| CPU throughput (single-pass est.) | `19.7` cases/min | **`32.7` cases/min** (`229.5s` total) | 4-core CPU |

Side-by-side failure/quarantine PNGs saved locally to gitignored `data/output/benchmarks/failure_gallery/`.

---

## 3. Real Ultrasound DICOM Check (`B-MODE-AND-CEUS-LIVER/LiverUS-107`)

3 real multi-frame GE Healthcare `US` DICOMs (`35–41` frames, `649×1170`, `Explicit VR Little Endian`, `247.7 MB`, all carrying `(0018,6011)` `SequenceOfUltrasoundRegions` & 4 Private Tags each) passed Stages 1–2 with **4/4 Private Tags stripped per file** and **identical 3/3 peripheral ROI coordinates preserved** (`same_rois=True`). Full multi-frame pixel OCR benchmark on `LiverUS-107` remains a next step.

---

## 4. Remaining Bottlenecks (Honest Gate Status)

1. **Leak-rate 95% upper bound (`0.72%` vs `0.50%`):** Only `2/1,000` spans leaked in v2 (`-94.7%` vs v1), proving `+6 px` padding resolved most diacritic clipping; closing the final `0.22 pp` upper bound requires Vietnamese-tuned OCR recognition (e.g. PaddleOCR VN) or larger held-out `n` (plus evaluating on `images_001_nih`).
2. **Quarantine rate (`52.8%`):** High operational manual-review cost driven by `RESIDUAL_TEXT_SECOND_PASS` (`48`) and `LOW_OCR_CONFIDENCE` (`24`) on default `RapidOCR` weights.
3. **Dataset status:** Core datasets are **sufficient** (`Montgomery` 138 pairs, `Pseudo-PHI-DICOM-Data` 1,693 `.dcm`, `NIH images_001` 4,999 CC0 `.png`, `LiverUS-107` 3 multi-frame GE `US` `.dcm`). Optional `COVID-19-AR`/`MIDRC-RICORD-1c` are **not** required to proceed.
