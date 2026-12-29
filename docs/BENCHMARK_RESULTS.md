# MedDeID-VN Benchmark & Risk Verification Results

All numbers below were executed directly on this machine with fixed seeds (`42` / `1042`) and zero real patient PHI. No comparison against **RSNA CTP** is claimed (RSNA CTP was **not** executed).

- **Profile:** `vn_strict_v1@1.0.0` (`v2`: `pad=6`; `v3`: stacked border-strip canvas OCR; `v4`: `HybridBurnInOcrEngine` = `RapidOCR v3` + Kaggle T4 v2 `YOLOv8n-ONNX`, `conf=0.75`)
- **Hardware:** `Intel64 Family 6 Model 140 Stepping 2, GenuineIntel` (`4` logical cores, Windows)
- **Dates:** `v1–v3`: `2026-12-23`; `TCIA 2D`: `2026-12-26`; `v4`: `2026-12-29`

---

## 1. Real Metadata & Private Tags (`Pseudo-PHI-DICOM-Data`, `n=200` files)

Stratified sample (`{'CR': 4, 'CT': 44, 'DX': 10, 'MG': 58, 'MR': 42, 'PT': 42}`), GE/SIEMENS/Philips/FUJIFILM/TOSHIBA Private Tags. Unit: **per non-empty tag** (`7,671` total: `1,448` standard PHI + `6,223` private; `349` pre-empty excluded).

| System | Version | Std PHI | Private | Combined Recall (95% CI) | Time | Err |
| --- | --- | --- | --- | --- | --- | --- |
| `no_op` | baseline | 0/1,448 | 0/6,223 | 0/7,671 (0.0%, `[0.00%, 0.05%]`) | 1.5s | 0 |
| `ps315_basic` | self-impl | 935/1,448 | 0/6,223 | 935/7,671 (12.2%, `[11.46%, 12.94%]`) | 0.6s | 0 |
| `dicom-anonymizer` | `2.1.0` | 1,448/1,448 | 6,223/6,223 | 7,671/7,671 (100.0%, `[99.95%, 100.00%]`) | 1.7s | 0 |
| `deid` | `0.4.13` | 935/1,448 | 0/6,223 | 935/7,671 (12.2%, `[11.46%, 12.94%]`) | 10.1s | 0 |
| `meddeid_vn_full` | `vn_strict_v1@1.0.0` | 1,448/1,448 | 6,223/6,223 | 7,671/7,671 (100.0%, `[99.95%, 100.00%]`) | 0.7s | 0 |
| `no_private_strip` | ablation | 1,448/1,448 | 0/6,223 | 1,448/7,671 (18.9%, `[18.01%, 19.77%]`) | 0.8s | 0 |

- **Ablation:** Removing Private Tag stripping drops **6,223 tags (`-81.1 pp`)**. **3D Gate:** Rejected **`128/128`** `CT`/`MR`/`PT` (`100.0%`, `[97.16%, 100.00%]`).

---

## 2. Pixel Burn-In Progression (`v1 → v2 → v3 → v4`, `800×800`)

Post-`BUG-004` generator separates eval fonts (`cour.ttf`, `georgia.ttf`, `consola.ttf`), odd sizes (`{11,13,15,17,19}`), `y0` bands, contrast (`bg=10, fg=218–250`), and VN PHI strings from even tuning sizes (`{12,14,16,18,20}`, `bg=26, fg=192–210`). **Proxy:** `compute_box_recall` (`>= 85%` box coverage, not 100%-pixel erasure). First `13` Montgomery CXRs reserved for tuning (`conf=0.75`: `0/48` leaks `[0.00%, 7.40%]`, `7/13` quar `53.8%` `[25.13%, 80.78%]` vs v3 `9/13` `69.2%` `[38.57%, 90.91%]`, `0` central hits). Historical `v1–v4` `[:13]` tuning used legacy `fg=235` (overlapping `45/2,000` eval spans), shrink step `-1`, and shared border grid before `BUG-004`. Kaggle T4 v2 (`400`/`80`, `40` ep, `0.054h`, `12.25 MB` ONNX, synthetic val `mAP50=1.0`, `mAP50-95=0.994`) used `TUNING_PHI_VALUES` and disjoint sizes/contrasts.

| Cohort / Version | Passed/Quar. (95% CI) | Passed Recall (95% CI) | Emitted Leak vs All (CP 95% CI; Cluster) | No-2nd-Pass (95% CI) | CPU/m |
| --- | --- | --- | --- | --- | --- |
| Montgomery v1 (`pad=0`) | `59/66` (`52.8%`, `[43.67%, 61.79%]`) | `434/472` (`91.9%`, `[89.12%, 94.24%]`) | `38/1,000` (`3.8%`, `[2.70%, 5.18%]`) | `65/808` (`[6.26%, 10.14%]`) | `19.7` |
| Montgomery v2 (`pad=6`) | `59/66` (`52.8%`, `[43.67%, 61.79%]`) | `470/472` (`99.6%`, `[98.48%, 99.95%]`) | `2/1,000` (`0.2%`, `[0.02%, 0.72%]`) | `10/808` (`[0.60%, 2.26%]`) | `33.4` |
| NIH v2 (`pad=6`) | `91/34` (`27.2%`, `[19.63%, 35.88%]`) | `726/728` (`99.7%`, `[99.01%, 99.97%]`) | `2/1,000` (`0.2%`, `[0.02%, 0.72%]`) | `5/928` (`[0.18%, 1.25%]`) | `38.7` |
| Montgomery v3 (`+canvas`) | `50/75` (`60.0%`, `[50.86%, 68.66%]`) | `399/400` (`99.8%`, `[98.62%, 99.99%]`) | `1/1,000` (`0.1%`, `[0.00%, 0.56%]`) | `4/744` (`[0.15%, 1.37%]`) | `15.5` |
| NIH v3 (`+canvas`) | `80/45` (`36.0%`, `[27.61%, 45.07%]`) | `638/640` (`99.7%`, `[98.88%, 99.96%]`) | `2/1,000` (`0.2%`, `[0.02%, 0.72%]`) | `2/880` (`[0.03%, 0.82%]`) | `17.9` |
| Pooled CXR v3 (`n=2,000`) | `130/120` (`48.0%`, `[41.66%, 54.38%]`) | `1,037/1,040` (`99.7%`, `[99.16%, 99.94%]`) | `3/2,000` (`0.15%`, `[0.03%, 0.44%]`) | `6/1,624` (`[0.14%, 0.80%]`) | — |
| **Montgomery v4 (`+ONNX`)** | `51/74` (`59.2%`, `[50.05%, 67.90%]`) | **`408/408` (`[99.10%, 100.00%]`)** | **`0/1,000` (`[0.00%, 0.37%]`; `[0.00%, 0.00%]`)** | `1/744` (`[0.00%, 0.75%]`) | `11.2` |
| **NIH v4 (`+ONNX`)** | `79/46` (`36.8%`, `[28.35%, 45.89%]`) | `630/632` (`[98.86%, 99.96%]`) | `2/1,000` (`0.2%`, `[0.02%, 0.72%]`; `[0.00%, 0.50%]`) | `2/880` (`[0.03%, 0.82%]`) | `20.3` |
| **Pooled CXR v4 (`n=2,000`)*** | `130/120` (`48.0%`, `[41.66%, 54.38%]`) | **`1,038/1,040` (`[99.31%, 99.98%]`)** | **`2/2,000` (`0.10%`, `[0.01%, 0.36%]`; `[0.00%, 0.25%]`)** | `3/1,624` (`[0.04%, 0.54%]`) | — |

\*On v4, system-level leak vs all `2,000` spans is **`2/2,000` (`0.10%`, CP `[0.01%, 0.36%]`, cluster `[0.00%, 0.25%]`)**; conditional emitted-only is `2/1,040` (`0.19%`, CP `[0.02%, 0.69%]`, cluster `[0.00%, 0.48%]`). Montgomery v4: `LOW_CONF=32, RESID=52`, AFR mean **`0.931%`** (max `6.097%`), **`0/51` central lung hits (`[0.00%, 6.98%]`)**. NIH v4: `LOW_CONF=15, RESID=31`. v3 emitted-only was `3/1,040` (`[0.06%, 0.84%]`); v3 central lung hits `0/50` (`[0.00%, 7.11%]`).

### Residual Failure Gallery (`data/output/benchmarks/failure_gallery/`, gitignored)

- `v4` eliminated Montgomery `leak_063.png` (`MCUCXR_0100_0.png`, `"PA"`/`"ERECT"` collision).
- **2/2 remaining v4 leaks** (both NIH `span_index=3`, `"001176009876"`): `nih_leak_063.png` (`00000683_004.png`, `cov=0.0`, rotated `"M"` marker) and `nih_leak_087.png` (`00000963_011.png`, `cov=0.6607`, circled `(L)` marker).
- `quarantine_000.png`: Real vertical `"M C HEALTH"` / `"SILVER SPRING MD"` stamp drives higher Montgomery quarantine (`59.2–60.0%`) vs NIH (`36.0–36.8%`).

---

## 3. Real Clinical 2D & Multi-Frame Ultrasound E2E (Separate from Synthetic)

- **`LiverUS-107` (`3` GE `US`, `114` frames, `YBR_FULL`, `247.7 MB`):**
  - **`v3` (`RapidOCR`, `519.8s`):** **`3/3` `CLEAN` (`[29.24%, 100.00%]`)**, `5/5` private tags stripped each (`[47.82%, 100.00%]`), `2/2` `(0018,6011)` ROIs (`[15.81%, 100.00%]`) & TS/Photo intact.
  - **`v4` (`+CXR ONNX`, `386.3s`):** **`3/3` fail-closed `QUARANTINE` (`[29.24%, 100.00%]`, `RESIDUAL_TEXT_SECOND_PASS`)**, `stage4=CLEAN`, `5/5` private stripped (`[47.82%, 100.00%]`), `2/2` ROIs (`[15.81%, 100.00%]`) & TS/Photo intact — CXR-trained ONNX shifts on GE US, so **keep `RapidOCR v3` for `US`**.
- **`Pseudo-PHI-DICOM-Data` 2D E2E (`n=72`, `RapidOCR v3`, `601.41s`, `7.18/min`):** `CLEAN` **`66/72`** (`91.7%`, `[82.74%, 96.88%]`; `CR 1/4` `[0.63%, 80.59%]`, `DX 7/10` `[34.75%, 93.33%]`, `MG 58/58` `[93.84%, 100.00%]`); `QUARANTINE` **`6/72`** (`8.3%`, `[3.12%, 17.26%]`; `LOW_CONF=3, RESID=3`); `239/239` private (`[98.47%, 100.00%]`); `66/66` TS/Photo/`PatientIdentityRemoved=YES` (`[94.56%, 100.00%]`); `2/2` HMAC linkage (`[15.81%, 100.00%]`).

---

## 4. Risk & Gate Verification Matrix

| Risk / Gate | Status | Measured Evidence / Residual Risk |
| --- | --- | --- |
| Metadata & Private Tag leak | **PASS** | `7,671/7,671` (`[99.95%, 100.00%]`); `0` errors |
| 3D modality gate | **PASS** | `128/128` `CT`/`MR`/`PT` (`[97.16%, 100.00%]`) blocked at Stage 5 |
| Lung safety (CXR v4) | **PASS** | `0/51` central lung hits (`[0.00%, 6.98%]`); mean AFR `0.931%` (max `6.097%`) |
| Real 2D & US integrity | **PASS** (`v3`) | `3/3` `LiverUS-107` `CLEAN` (`[29.24%, 100.00%]`, `v3`); `66/72` TCIA 2D `CLEAN`, `239/239` private; `v4` quarantines `3/3` US |
| Pixel leak 95% upper bound | **PASS** (system) | v4 pooled `2/2,000` (`[0.01%, 0.36%]`, cluster `[0.00%, 0.25%]`); Montgomery `0/1,000` (`[0.00%, 0.37%]`); NIH `2/1,000` (`[0.02%, 0.72%]`) |
| Quarantine / CPU trade-off | **MODERATE** | CXR `48.0%` quar; Montgomery v4 `11.2/min` vs v3 `15.5/min` |
| Deferred / unrun infra | **OPEN** | Live `docker compose up` (daemon offline), `dciodvfy` binary; `codex-verify` active (`BUG-001`–`004` logged) |
