# MedDeID-VN Benchmark & Risk Verification Results

All numbers below were executed directly on this machine with fixed seeds (`42` / `1042`) and zero real patient PHI. No comparison against **RSNA CTP** is claimed (RSNA CTP was **not** executed).

- **Profile:** `vn_strict_v1@1.0.0` (`redaction_padding_px: 6`; `RapidOCR 1.4.4` default weights)
- **Hardware:** `Intel64 Family 6 Model 140 Stepping 2, GenuineIntel` (`4` logical cores, Windows)
- **Date:** `2026-12-23`

---

## 1. Part A — Real Metadata & Private Tags (`Pseudo-PHI-DICOM-Data`, `n=200` files)

Stratified sample from `data/raw/pseudo_phi_dicom_data/` (`{'CR': 4, 'CT': 44, 'DX': 10, 'MG': 58, 'MR': 42, 'PT': 42}`), spanning GE, SIEMENS, Philips, FUJIFILM, and TOSHIBA Private Tags. Unit: **per non-empty DICOM tag** (`7,671` total: `1,448` standard PHI + `6,223` private tags; `349` pre-empty source tags excluded so `no_op` is `0/7,671`).

| System | Version | Std PHI | Private Tags | Combined Recall (Clopper-Pearson 95% CI) | Wall Time | Errors |
| --- | --- | --- | --- | --- | --- | --- |
| `no_op` | baseline | 0/1,448 | 0/6,223 | 0/7,671 (0.0%, 95% CI [0.00%, 0.05%]) | 1.0s | 0 |
| `ps315_basic` | self-impl | 935/1,448 | 0/6,223 | 935/7,671 (12.2%, 95% CI [11.46%, 12.94%]) | 0.6s | 0 |
| `dicom-anonymizer` | `2.1.0` | 1,448/1,448 | 6,223/6,223 | 7,671/7,671 (100.0%, 95% CI [99.95%, 100.00%]) | 1.6s | 0 |
| `deid` | `0.4.13` | 935/1,448 | 0/6,223 | 935/7,671 (12.2%, 95% CI [11.46%, 12.94%]) | 9.3s | 0 |
| `meddeid_vn_full` | `vn_strict_v1@1.0.0` | 1,448/1,448 | 6,223/6,223 | 7,671/7,671 (100.0%, 95% CI [99.95%, 100.00%]) | 0.6s | 0 |
| `meddeid_vn_no_private_strip` | ablation | 1,448/1,448 | 0/6,223 | 1,448/7,671 (18.9%, 95% CI [18.01%, 19.77%]) | 0.8s | 0 |

- **Ablation impact:** Removing Private Tag stripping drops recall by **6,223 tags (`-81.1 pp`)**.
- **Stage 5 3D Modality Gate:** Rejected **`128/128`** `CT`/`MR`/`PT` files (`UNSUPPORTED_MODALITY`).

---

## 2. Part B — Pixel Burn-In Across Two Independent CXR Cohorts

Both cohorts resized to `800×800`, using strictly disjoint eval fonts (`cour.ttf`, `georgia.ttf`, `consola.ttf`), sizes (`15`/`17`/`19`), and Vietnamese diacritic synthetic PHI strings (`8` non-overlapping border spans/image). First `13` sorted Montgomery CXRs remained reserved for tuning. Each cohort is reported separately before the pooled `2,000`-span summary.

| Cohort / Version | Passed / Quar. (95% CI) | Quarantine Reasons | Passed Recall | Emitted Leak vs All Spans (95% CI) | No-2nd-Pass Ablation | CPU Rate |
| --- | --- | --- | --- | --- | --- | --- |
| Montgomery v1 (`pad=0`, `n=1,000`) | `59/66` (`52.8%`) | `LOW_CONF=24, RESID=49` | `434/472` (`91.9%`) | `38/1,000` (`3.8%`, `[2.70%, 5.18%]`) | `65/808` leaked | `19.7/min` |
| **Montgomery v2 (`pad=6`, `n=1,000`)** | `59/66` (`52.8%`, `[43.67%, 61.79%]`) | `LOW_CONF=24, RESID=48` | **`470/472` (`99.6%`)** | **`2/1,000` (`0.2%`, `[0.02%, 0.72%]`)** | `10/808` leaked | `33.4/min` |
| **NIH `images_001` (`pad=6`, `n=1,000`)** | `91/34` (`27.2%`, `[19.63%, 35.88%]`) | `LOW_CONF=9, RESID=25` | **`726/728` (`99.7%`)** | **`2/1,000` (`0.2%`, `[0.02%, 0.72%]`)** | `5/928` leaked | `38.7/min` |
| Pooled CXR (`pad=6`, `n=2,000`)* | `150/100` (`40.0%`, `[33.88%, 46.36%]`) | — | `1,196/1,200` (`99.7%`) | `4/2,000` (`0.2%`, `[0.05%, 0.51%]`) | `15/1,736` leaked | — |

\*Pooled `4/2,000` (`0.51%` 95% upper bound) is `0.01 pp` above the `≤ 0.50%` target — reported honestly as a near-miss pending a Vietnamese-tuned OCR detector. On Montgomery v2, Anatomical False Redaction Rate was mean `1.167%` (max `6.631%`) with **`0/59` central lung hits**.

### Root-Cause Failure Gallery (`data/output/benchmarks/failure_gallery/`, gitignored)

Visual inspection confirmed **4/4 emitted leaks (100%)** across both independent cohorts share one root cause — **top-right `span_index=3` overlapping a real hospital lead/view marker**:

- `leak_063.png` (`MCUCXR_0100_0.png`): `"001176009876"`, `coverage=0.0` — white-on-black box overlapped real `"PA"` / `"ERECT"` white marker (`"ERECT"` redacted, synthetic box missed on both passes).
- `leak_090.png` (`MCUCXR_0228_1.png`): `"TRẦN THỊ BÌNH"`, `coverage=0.0` — overlapped real `"PA"` / `"ERECT"` (`"PA"` redacted, synthetic box missed).
- `nih_leak_063.png` (`00000683_004.png`): `"001176009876"`, `coverage=0.0` — collided with rotated `"M"` lead marker.
- `nih_leak_087.png` (`00000963_011.png`): `"001176009876"`, `coverage=0.6607` — collided with circled `(L)` marker (`"0011"` remained).
- `quarantine_000.png`: All 8 synthetic spans were fully redacted, while Montgomery's real vertical `"M C HEALTH"` / `"SILVER SPRING MD"` stamp triggered fail-closed quarantine — explaining why Montgomery quarantined `52.8%` vs `27.2%` on NIH.

---

## 3. Real Multi-Frame Ultrasound E2E (`B-MODE-AND-CEUS-LIVER/LiverUS-107`)

Full Stages 1–5 executed with `RapidOcrAdapter` (`run_dciodvfy=False`, synthetic `BENCHMARK_KEY`) on all 3 GE Healthcare `US` DICOMs (`114` total frames, `649×1170`, `YBR_FULL`, `Explicit VR Little Endian`, `247.7 MB`):

| File | Frames | Size | Private (`iterall`) | `(0018,6011)` ROIs | TS & Photo | Stage 4 | Decision | Time |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `b6471494-...dcm` | `38` | `82.6 MB` | `5/5` removed (`0` left) | `2/2` preserved | Preserved | `CLEAN` | `CLEAN` | `83.0s` |
| `d4a758c7-...dcm` | `35` | `76.0 MB` | `5/5` removed (`0` left) | `2/2` preserved | Preserved | `CLEAN` | `CLEAN` | `74.7s` |
| `f3d01719-...dcm` | `41` | `89.1 MB` | `5/5` removed (`0` left) | `2/2` preserved | Preserved | `CLEAN` | `CLEAN` | `142.4s` |

---

## 4. Risk & Gate Verification Matrix

| Risk / Gate | Status | Measured Evidence / Residual Risk |
| --- | --- | --- |
| Metadata & Private Tag leak | **PASS** | `7,671/7,671` (`[99.95%, 100.00%]`); `0` tool errors |
| 3D modality out-of-scope input | **PASS** | `128/128` `CT`/`MR`/`PT` blocked at Stage 5 |
| Anatomical lung safety (CXR) | **PASS** | `0/59` central lung hits; mean AFR `1.167%` (max `6.631%`) |
| Multi-frame US DICOM integrity | **PASS** | `3/3` `LiverUS-107` (`114` frames) `CLEAN`, ROIs/TS/Photo intact |
| Pixel PHI leak 95% upper bound | **NEAR-MISS** | Pooled `4/2,000` (`[0.05%, 0.51%]`, `0.01 pp` over `0.50%`); all 4 on marker collisions |
| Manual quarantine workload | **MODERATE** | `27.2%` on NIH, `52.8%` on Montgomery (real hospital stamps) |
| Dataset sufficiency | **SUFFICIENT** | **No extra downloads required** (`Montgomery`, `Pseudo-PHI`, `NIH`, `LiverUS-107`) |
| Unverified infra / tools | **OPEN** | `docker compose config --quiet` passed, but Docker Desktop daemon was stopped (`docker compose up` not run); `dciodvfy` binary and `codex-verify` (out of credits) not run. `worker/` Celery + `PostgresAuditSink` unit-tested with fakes/eager mode. |
