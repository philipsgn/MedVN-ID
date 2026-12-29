# MedDeID-VN Benchmark & Risk Verification Results

All numbers below were executed directly on this machine with fixed seeds (`42` / `1042`) and zero real patient PHI. No comparison against **RSNA CTP** is claimed (RSNA CTP was **not** executed).

- **Profile:** `vn_strict_v1@1.0.0` (`v2`: `pad=6`; `v3`: border-strip canvas OCR; `v4`: `HybridBurnInOcrEngine` + Kaggle T4 v2 ONNX `0.75`; `v5`: Track 4 `v3` ONNX hard-neg + rotated `M`/circled `(L)/(R)` `0.75`, SHA-256 `0d233f08b64e715e...`)
- **Hardware:** `Intel64 Family 6 Model 140 Stepping 2, GenuineIntel` (`4` logical cores, Windows)
- **Dates:** `v1–v3`: `2026-12-23`; `TCIA 2D`: `2026-12-26`; `v4–v5` & live Docker: `2026-12-29` (`v5` meta timings from CLI stdout; Kaggle T4 val `mAP` from saved kernel log)

---

## 1. Real Metadata & Private Tags (`Pseudo-PHI-DICOM-Data`, `n=200` files)

Stratified sample (`{'CR': 4, 'CT': 44, 'DX': 10, 'MG': 58, 'MR': 42, 'PT': 42}`), GE/SIEMENS/Philips/FUJIFILM/TOSHIBA Private Tags. Unit: **per non-empty tag** (`7,671` total: `1,448` standard PHI + `6,223` private; `349` pre-empty excluded).

| System | Version | Std PHI | Private | Combined Recall (95% CI) | Time | Err |
| --- | --- | --- | --- | --- | --- | --- |
| `no_op` | baseline | 0/1,448 | 0/6,223 | 0/7,671 (0.0%, `[0.00%, 0.05%]`) | 1.3s | 0 |
| `ps315_basic` | self-impl | 935/1,448 | 0/6,223 | 935/7,671 (12.2%, `[11.46%, 12.94%]`) | 0.5s | 0 |
| `dicom-anonymizer` | `2.1.0` | 1,448/1,448 | 6,223/6,223 | 7,671/7,671 (100.0%, `[99.95%, 100.00%]`) | 1.3s | 0 |
| `deid` | `0.4.13` | 935/1,448 | 0/6,223 | 935/7,671 (12.2%, `[11.46%, 12.94%]`) | 9.5s | 0 |
| `meddeid_vn_full` | `vn_strict_v1@1.0.0` | 1,448/1,448 | 6,223/6,223 | 7,671/7,671 (100.0%, `[99.95%, 100.00%]`) | 0.9s | 0 |
| `no_private_strip` | ablation | 1,448/1,448 | 0/6,223 | 1,448/7,671 (18.9%, `[18.01%, 19.77%]`) | 0.8s | 0 |

- **Ablation:** Removing Private Tag stripping drops **6,223 tags (`-81.1 pp`)**. **3D Gate:** Rejected **`128/128`** `CT`/`MR`/`PT` (`100.0%`, `[97.16%, 100.00%]`).

---

## 2. Pixel Burn-In Progression (`v1 → v5`, `800×800`)

Post-`BUG-004` generator separates eval fonts (`cour`/`georgia`/`consola`), odd sizes (`{11,13,15,17,19}`), `y0` bands, contrast (`bg=10, fg=218–250`), and VN PHI strings from even tuning sizes (`{12,14,16,18,20}`, `bg=26, fg=192–210`). **Proxy:** `compute_box_recall` (`>= 85%` coverage, not 100%-pixel erasure). Historical `[:13]` tuning before `BUG-004` overlapped `45/2,000` eval spans (`fg=235`, step `-1`, shared grid); `v5` evaluates the same 250 Montgomery/NIH images for direct comparison. Kaggle T4 v3 (`480`+`96` hard-neg / `100`+`20` val, `50` ep, `12.25 MB`, val `mAP50=1.0`, `mAP50-95=0.996`, SHA-256 `0d233f08b64e715e...` **bound** in `v5` JSON & `models/meddeid_burnin_vn_v3.model_card.json`).

| Cohort / Version | Passed/Quar. (95% CI) | Passed Recall (95% CI) | Emitted Leak vs All (CP; Cluster) | No-2nd-Pass (95% CI) | CPU/m |
| --- | --- | --- | --- | --- | --- |
| Montgomery v1 (`pad=0`) | `59/66` (`52.8%`, `[43.67%, 61.79%]`) | `434/472` (`[89.12%, 94.24%]`) | `38/1,000` (`[2.70%, 5.18%]`) | `65/808` (`[6.26%, 10.14%]`) | `19.7` |
| Montgomery v2 (`pad=6`) | `59/66` (`52.8%`, `[43.67%, 61.79%]`) | `470/472` (`[98.48%, 99.95%]`) | `2/1,000` (`[0.02%, 0.72%]`) | `10/808` (`[0.60%, 2.26%]`) | `33.4` |
| NIH v2 (`pad=6`) | `91/34` (`27.2%`, `[19.63%, 35.88%]`) | `726/728` (`[99.01%, 99.97%]`) | `2/1,000` (`[0.02%, 0.72%]`) | `5/928` (`[0.18%, 1.25%]`) | `38.7` |
| Montgomery v3 (`+canvas`) | `50/75` (`60.0%`, `[50.86%, 68.66%]`) | `399/400` (`[98.62%, 99.99%]`) | `1/1,000` (`[0.00%, 0.56%]`) | `4/744` (`[0.15%, 1.37%]`) | `15.5` |
| NIH v3 (`+canvas`) | `80/45` (`36.0%`, `[27.61%, 45.07%]`) | `638/640` (`[98.88%, 99.96%]`) | `2/1,000` (`[0.02%, 0.72%]`) | `2/880` (`[0.03%, 0.82%]`) | `17.9` |
| Pooled CXR v3 (`n=2,000`) | `130/120` (`48.0%`, `[41.66%, 54.38%]`) | `1,037/1,040` (`[99.16%, 99.94%]`) | `3/2,000` (`[0.03%, 0.44%]`) | `6/1,624` (`[0.14%, 0.80%]`) | — |
| Montgomery v4 (`+ONNX v2`) | `51/74` (`59.2%`, `[50.05%, 67.90%]`) | `408/408` (`[99.10%, 100.00%]`) | `0/1,000` (`[0.00%, 0.37%]`; `[0.00%, 0.00%]`) | `1/744` (`[0.00%, 0.75%]`) | `11.2` |
| NIH v4 (`+ONNX v2`) | `79/46` (`36.8%`, `[28.35%, 45.89%]`) | `630/632` (`[98.86%, 99.96%]`) | `2/1,000` (`[0.02%, 0.72%]`; `[0.00%, 0.50%]`) | `2/880` (`[0.03%, 0.82%]`) | `20.3` |
| Pooled CXR v4 (`n=2,000`) | `130/120` (`48.0%`, `[41.66%, 54.38%]`) | `1,038/1,040` (`[99.31%, 99.98%]`) | `2/2,000` (`[0.01%, 0.36%]`; `[0.00%, 0.25%]`) | `3/1,624` (`[0.04%, 0.54%]`) | — |
| **Montgomery v5 (`+ONNX v3`)** | `52/73` (`58.4%`, `[49.25%, 67.15%]`) | `415/416` (`[98.67%, 99.99%]`) | `1/1,000` (`[0.00%, 0.56%]`; `[0.00%, 0.30%]`) | `2/744` (`[0.03%, 0.97%]`) | `7.3` |
| **NIH v5 (`+ONNX v3`)** | `71/54` (`43.2%`, `[34.37%, 52.36%]`) | **`568/568` (`[99.35%, 100.00%]`)** | **`0/1,000` (`[0.00%, 0.37%]`; `[0.00%, 0.00%]`)** | `0/880` (`[0.00%, 0.42%]`) | `4.6` |
| **Pooled CXR v5 (`n=2,000`)*** | `123/127` (`50.8%`, `[44.43%, 57.16%]`) | **`983/984` (`[99.44%, 100.00%]`)** | **`1/2,000` (`0.05%`, `[0.00%, 0.28%]`; `[0.00%, 0.15%]`)** | `2/1,624` (`[0.01%, 0.44%]`) | — |

\*Conditional emitted-only leak: `v3` `3/1,040` (`[0.06%, 0.84%]`), `v4` `2/1,040` (`[0.02%, 0.69%]`; cl `[0.00%, 0.48%]`), **`v5` `1/984` (`0.10%`, `[0.00%, 0.56%]`; cl `[0.00%, 0.30%]`)**. Montgomery v5: `LOW_CONF=32, RESID=52`, AFR mean **`0.914%`** (max `6.097%`), **`0/52` central lung hits (`[0.00%, 6.85%]`)**. NIH v5: `LOW_CONF=15, RESID=43`.

### Residual Failure Gallery (`data/output/benchmarks/failure_gallery/`, gitignored)

- `v5` eliminated both `v4` NIH leaks (`nih_leak_063.png` rotated `"M"`, `nih_leak_087.png` circled `(L)`), reaching **`0/1,000`** on NIH.
- **1/1 remaining v5 leak:** Montgomery `MCUCXR_0100_0.png` (`span_index=3`, synthetic CCCD, `cov=0.0`, same span as `v3`).

---

## 3. Real Clinical 2D & Multi-Frame Ultrasound E2E (Separate from Synthetic)

- **`LiverUS-107` (`3` GE `US`, `114` frames, `YBR_FULL`, `247.7 MB`; `15/15` private tags `[78.20%, 100.00%]`, `6/6` `(0018,6011)` ROIs `[54.07%, 100.00%]` total):**
  - **`v3` (`RapidOCR`, `519.8s`):** **`3/3` `CLEAN` (`[29.24%, 100.00%]`)**, TS/Photo intact.
  - **`v4` (`+ONNX v2`, `386.3s`):** `3/3` `QUARANTINE` (`[29.24%, 100.00%]`, `RESIDUAL_TEXT_SECOND_PASS`), `stage4=CLEAN`.
  - **`v5` (`+ONNX v3`, `1,206.0s`):** **`3/3` `CLEAN` (`[29.24%, 100.00%]`)**, TS/Photo intact under `hybrid_onnx` (no causal ablation isolated hard-neg vs epochs/dataset; `auto` router keeps `US` on `RapidOCR v3` for CPU speed).
- **`Pseudo-PHI-DICOM-Data` 2D E2E (`n=72`, `RapidOCR v3`, `601.41s`, `7.18/min`):** `CLEAN` **`66/72`** (`91.7%`, `[82.74%, 96.88%]`; `CR 1/4`, `DX 7/10`, `MG 58/58`); `QUARANTINE` **`6/72`** (`8.3%`, `[3.12%, 17.26%]`); `239/239` private (`[98.47%, 100.00%]`); `2/2` HMAC linkage (`[15.81%, 100.00%]`).

---

## 4. Risk & Gate Verification Matrix

| Risk / Gate | Status | Measured Evidence / Residual Risk |
| --- | --- | --- |
| Metadata & Private Tag leak | **PASS** | `7,671/7,671` (`[99.95%, 100.00%]`); `0` errors |
| 3D modality gate | **PASS** | `128/128` `CT`/`MR`/`PT` (`[97.16%, 100.00%]`) blocked |
| Lung safety (CXR v5) | **PASS** | `0/52` central lung hits (`[0.00%, 6.85%]`); mean AFR `0.914%` (max `6.097%`) |
| Real 2D & US integrity | **PASS** | `3/3` `LiverUS-107` `CLEAN` (`v3` & `v5`, `[29.24%, 100.00%]`); `66/72` TCIA 2D `CLEAN` |
| Pixel leak 95% upper bound | **PASS** (system) | v5 pooled `1/2,000` (`[0.00%, 0.28%]`; cl `[0.00%, 0.15%]`); NIH `0/1,000` (`[0.00%, 0.37%]`); Mont `1/1,000` (`[0.00%, 0.56%]`) |
| Quarantine / CPU trade-off | **MODERATE** | v5 CXR `50.8%` quar (vs v4 `48.0%`); CPU `4.6–7.3/min` |
| Live Docker 6-container E2E | **PASS** | `docker compose up --build -d` + `smoke_e2e_docker.py` (`ok: true`, `BUG-008` fixed) |
| Remaining / unrun | **OPEN** | Real VN hospital human-labeled set, `dciodvfy` binary, 60s demo video |
