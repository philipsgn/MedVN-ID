# MedDeID-VN Benchmark & Risk Verification Results

All numbers below were executed directly on this machine with fixed seeds (`42` / `1042`) and zero real patient PHI. No comparison against **RSNA CTP** is claimed (RSNA CTP was **not** executed).

- **Profile:** `vn_strict_v1@1.0.0` (`v2`: `redaction_padding_px=6`; `v3`: adds zero-padded stacked border-strip canvas OCR in `RapidOcrAdapter` to prevent `96×800 → 736×6133` upscaling)
- **Hardware:** `Intel64 Family 6 Model 140 Stepping 2, GenuineIntel` (`4` logical cores, Windows)
- **Date:** `2026-12-23`

---

## 1. Part A — Real Metadata & Private Tags (`Pseudo-PHI-DICOM-Data`, `n=200` files)

Stratified sample from `data/raw/pseudo_phi_dicom_data/` (`{'CR': 4, 'CT': 44, 'DX': 10, 'MG': 58, 'MR': 42, 'PT': 42}`), spanning GE, SIEMENS, Philips, FUJIFILM, and TOSHIBA Private Tags. Unit: **per non-empty DICOM tag** (`7,671` total: `1,448` standard PHI + `6,223` private tags; `349` pre-empty source tags excluded).

| System | Version | Std PHI | Private Tags | Combined Recall (Clopper-Pearson 95% CI) | Wall Time | Errors |
| --- | --- | --- | --- | --- | --- | --- |
| `no_op` | baseline | 0/1,448 | 0/6,223 | 0/7,671 (0.0%, 95% CI [0.00%, 0.05%]) | 1.5s | 0 |
| `ps315_basic` | self-impl | 935/1,448 | 0/6,223 | 935/7,671 (12.2%, 95% CI [11.46%, 12.94%]) | 0.6s | 0 |
| `dicom-anonymizer` | `2.1.0` | 1,448/1,448 | 6,223/6,223 | 7,671/7,671 (100.0%, 95% CI [99.95%, 100.00%]) | 1.7s | 0 |
| `deid` | `0.4.13` | 935/1,448 | 0/6,223 | 935/7,671 (12.2%, 95% CI [11.46%, 12.94%]) | 10.1s | 0 |
| `meddeid_vn_full` | `vn_strict_v1@1.0.0` | 1,448/1,448 | 6,223/6,223 | 7,671/7,671 (100.0%, 95% CI [99.95%, 100.00%]) | 0.7s | 0 |
| `meddeid_vn_no_private_strip` | ablation | 1,448/1,448 | 0/6,223 | 1,448/7,671 (18.9%, 95% CI [18.01%, 19.77%]) | 0.8s | 0 |

- **Ablation impact:** Removing Private Tag stripping drops recall by **6,223 tags (`-81.1 pp`)**.
- **Stage 5 3D Modality Gate:** Rejected **`128/128`** `CT`/`MR`/`PT` files (`UNSUPPORTED_MODALITY`).

---

## 2. Part B — Pixel Burn-In Progression (`v1 → v2 → v3`)

Both cohorts resized to `800×800`, using strictly disjoint eval fonts (`cour.ttf`, `georgia.ttf`, `consola.ttf`), sizes (`15`/`17`/`19`), and Vietnamese diacritic synthetic PHI strings (`8` non-overlapping border spans/image). First `13` sorted Montgomery CXRs stayed reserved for tuning (`scan_border_strips` validated there before eval).

| Cohort / Version | Passed / Quar. (95% CI) | Quarantine Reasons | Passed Recall | Emitted Leak vs All Spans (95% CI) | No-2nd-Pass Ablation | CPU Rate |
| --- | --- | --- | --- | --- | --- | --- |
| Montgomery v1 (`pad=0`) | `59/66` (`52.8%`) | `LOW_CONF=24, RESID=49` | `434/472` (`91.9%`) | `38/1,000` (`3.8%`, `[2.70%, 5.18%]`) | `65/808` leaked | `19.7/min` |
| Montgomery v2 (`pad=6`) | `59/66` (`52.8%`, `[43.67%, 61.79%]`) | `LOW_CONF=24, RESID=48` | `470/472` (`99.6%`) | `2/1,000` (`0.2%`, `[0.02%, 0.72%]`) | `10/808` leaked | `33.4/min` |
| NIH `images_001` v2 (`pad=6`) | `91/34` (`27.2%`, `[19.63%, 35.88%]`) | `LOW_CONF=9, RESID=25` | `726/728` (`99.7%`) | `2/1,000` (`0.2%`, `[0.02%, 0.72%]`) | `5/928` leaked | `38.7/min` |
| **Montgomery v3 (`+border canvas`)** | `50/75` (`60.0%`, `[50.86%, 68.66%]`) | `LOW_CONF=32, RESID=53` | **`399/400` (`99.8%`)** | **`1/1,000` (`0.1%`, `[0.00%, 0.56%]`)** | **`4/744` leaked** | `15.5/min` |
| **NIH `images_001` v3 (`+border canvas`)** | `80/45` (`36.0%`, `[27.61%, 45.07%]`) | `LOW_CONF=15, RESID=30` | **`638/640` (`99.7%`)** | **`2/1,000` (`0.2%`, `[0.02%, 0.72%]`)** | **`2/880` leaked** | `17.9/min` |
| Pooled CXR v2 (`n=2,000`) | `150/100` (`40.0%`, `[33.88%, 46.36%]`) | — | `1,196/1,200` (`99.7%`) | `4/2,000` (`0.2%`, `[0.05%, 0.51%]`) | `15/1,736` leaked | — |
| **Pooled CXR v3 (`n=2,000`)*** | `130/120` (`48.0%`, `[41.66%, 54.38%]`) | — | **`1,037/1,040` (`99.7%`)** | **`3/2,000` (`0.15%`, `[0.03%, 0.44%]`)** | **`6/1,624` leaked** | — |

\*On v3, system-level emitted leak vs all `2,000` synthetic spans is **`3/2,000` (`0.15%`, Clopper-Pearson 95% CI `[0.03%, 0.44%]`)**, meeting the `≤ 0.50%` upper-bound target. Emitted-only conditional leak rate is `3/1,040` (`0.29%`, `[0.06%, 0.84%]`), reported alongside for transparency. On Montgomery v3, Anatomical False Redaction Rate improved to mean **`0.949%`** (max `6.097%`) with **`0/50` central lung hits**.

### Residual Failure Gallery (`data/output/benchmarks/failure_gallery/`, gitignored)

All **3/3 remaining v3 leaks** are `span_index=3` (top-right corner) colliding directly with real hospital lead/view markers; v3 eliminated Montgomery's `leak_090.png` (`"TRẦN THỊ BÌNH"`):

- `leak_063.png` (`MCUCXR_0100_0.png`): `"001176009876"`, `coverage=0.0` (overlapped real `"PA"`/`"ERECT"` marker).
- `nih_leak_063.png` (`00000683_004.png`): `"001176009876"`, `coverage=0.0` (collided with rotated `"M"` lead marker).
- `nih_leak_087.png` (`00000963_011.png`): `"001176009876"`, `coverage=0.6607` (collided with circled `(L)` marker).
- `quarantine_000.png`: Real vertical `"M C HEALTH"` / `"SILVER SPRING MD"` stamp triggered fail-closed quarantine — driving higher quarantine on Montgomery (`60.0%`) vs NIH (`36.0%`).

---

## 3. Real Multi-Frame Ultrasound E2E v3 (`B-MODE-AND-CEUS-LIVER/LiverUS-107`)

Full Stages 1–5 executed with v3 `RapidOcrAdapter` (`run_dciodvfy=False`, synthetic `BENCHMARK_KEY`) on all 3 GE Healthcare `US` DICOMs (`114` frames, `649×1170`, `YBR_FULL`, `Explicit VR Little Endian`, `247.7 MB`, `519.8s` total):

| File | Frames | Size | Private (`iterall`) | `(0018,6011)` ROIs | TS & Photo | Stage 4 | Decision | Time |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `b6471494-...dcm` | `38` | `82.6 MB` | `5/5` removed (`0` left) | `2/2` preserved | Preserved | `CLEAN` | `CLEAN` | `175.1s` |
| `d4a758c7-...dcm` | `35` | `76.0 MB` | `5/5` removed (`0` left) | `2/2` preserved | Preserved | `CLEAN` | `CLEAN` | `143.8s` |
| `f3d01719-...dcm` | `41` | `89.1 MB` | `5/5` removed (`0` left) | `2/2` preserved | Preserved | `CLEAN` | `CLEAN` | `200.9s` |

### Real Multi-Vendor 2D `CR`/`DX`/`MG` E2E (`Pseudo-PHI-DICOM-Data`, `n=72`, separate from synthetic)

Executed `benchmarks.eval_tcia_2d_e2e` (`RapidOcrAdapter`, `601.41s`, `7.18` cases/min CPU):
- **Outcome (`n=72`):** `CLEAN` **`66/72`** (`91.7%`, `[82.74%, 96.88%]`; `CR 1/4`, `DX 7/10`, `MG 58/58`); `QUARANTINE` **`6/72`** (`8.3%`, `[3.12%, 17.26%]`; `LOW_OCR_CONFIDENCE=3`, `RESIDUAL_TEXT_SECOND_PASS=3`).
- **Privacy & integrity (`CLEAN`):** `239/239` private tags stripped (`[98.47%, 100.00%]`), `66/66` TS/Photometric/`PatientIdentityRemoved=YES` intact (`[94.56%, 100.00%]`), `2/2` multi-image HMAC linkage consistent.

---

## 4. Risk & Gate Verification Matrix

| Risk / Gate | Status | Measured Evidence / Residual Risk |
| --- | --- | --- |
| Metadata & Private Tag leak | **PASS** | `7,671/7,671` (`[99.95%, 100.00%]`); `0` tool errors |
| 3D modality out-of-scope input | **PASS** | `128/128` `CT`/`MR`/`PT` blocked at Stage 5 |
| Anatomical lung safety (CXR) | **PASS** | `0/50` central lung hits; mean AFR `0.949%` (max `6.097%`) |
| Multi-frame US DICOM integrity | **PASS** | `3/3` `LiverUS-107` (`114` frames) `CLEAN`, ROIs/TS/Photo intact |
| Pixel PHI leak 95% upper bound | **PASS** (system) | Pooled `3/2,000` (`0.15%`, **`[0.03%, 0.44%]` ≤ `0.50%`**); conditional emitted-only `3/1,040` (`[0.06%, 0.84%]`); per-cohort `n=1,000` upper bounds remain `0.56%`/`0.72%` |
| Manual quarantine workload | **MODERATE** | `36.0%` on NIH, `60.0%` on Montgomery; CPU rate `15.5–17.9` cases/min (`2.1×` trade-off vs v2) |
| Dataset sufficiency | **SUFFICIENT** | **No extra downloads required** |
| Deferred / unrun infra | **OPEN** | Live `docker compose up` (daemon offline), `dciodvfy` binary, Kaggle T4 `YOLOv8n` (`QUEUED`); `codex-verify` active (`BUG-001`–`003` logged) |
