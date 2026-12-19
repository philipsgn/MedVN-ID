# Dataset, Mask, Font & Baseline Tool Download Checklist

Check off each asset as you download and place it into the gitignored `data/` folders below. Never commit raw DICOMs, images, or `.parquet` files to Git (`.gitignore` blocks them).

## 1. Local Storage Layout (Gitignored)

```text
data/
  raw/             # Untouched downloaded source archives & DICOM series
  tuning/          # OCR/regex & profile rule-tuning subset ONLY
  eval/            # Strictly held-out evaluation sets + human ground truth
  synthetic_demo/  # Synthetic / CC0 assets safe for public Streamlit demo
```

---

## 2. Download Checklist

### A. DICOM Metadata, Private Tags & Validation Tools

| Status | Asset | Source / Tool | License | Role | Demo Safe? |
| --- | --- | --- | --- | --- | --- |
| - [ ] | `pydicom` built-in test dataset | Bundled via `pydicom.data` | MIT (per package) | Standard, JPEG/JPEG2000/RLE compressed, multi-frame, overlay, private-tag unit tests & Stage 4 round-trip | Yes |
| - [ ] | **TCIA** public 2D DICOM series (GE, Siemens, Philips Private Tags) | NBIA Data Retriever / `tcia-utils` (e.g. `MIDRC-RICORD-1c`, `COVID-19-AR` CXR DICOMs) | CC-BY 3.0 / 4.0 (attribution required) | Real vendor Private Tags metadata eval (separate series from tuning fixtures) | Check per collection license |
| - [ ] | **TCIA** public Ultrasound DICOM series | NBIA Data Retriever / `tcia-utils` (series containing `SequenceOfUltrasoundRegions` `(0018,6011)`) | CC-BY (verify per collection) | Real US ROI extraction & peripheral burn-in pipeline testing | Check per collection license |
| - [ ] | `dciodvfy` (**dicom3tools**) | Official dicom3tools binary / container package | Free / open-source (check notice) | Stage 4 structural DICOM validation & compliance diff check | Tooling only |

### B. Clean Base Images & Lung Masks (Synthetic Burn-In & Anatomy Safety)

| Status | Asset | Source | License | Role | Demo Safe? |
| --- | --- | --- | --- | --- | --- |
| - [ ] | **NIH ChestX-ray14** (clean frontal CXR subset) | NIH Clinical Center public release | CC0 | Clean base images to overlay **≥ 1,000 synthetic Vietnamese PHI spans** (`data/eval/`) and build public demo samples (`data/synthetic_demo/`) | **Yes (CC0)** |
| - [ ] | **Montgomery County & Shenzhen CXR Lung Masks** | NLM / public research segmentation releases | Public research (verify attribution) | Compute **Anatomical False Redaction Rate** & verify zero central lung box overlap on passed cases | Research / eval; verify before demo |

### C. Real Burned-In Text Subset (Secondary Eval — Reported Separately)

| Status | Asset | Source | License | Role | Demo Safe? |
| --- | --- | --- | --- | --- | --- |
| - [ ] | Curated public real burned-in text 2D images (ultrasound, screenshots, scanned 2D films) | Publicly licensed medical imaging repositories / TCIA screenshots | Verify per file | **Secondary evaluation only** — reported separately from synthetic burn-in metrics; never pooled | Only if license explicitly allows redistribution |

### D. Disjoint Vietnamese Fonts & Synthetic PHI Templates

| Status | Asset | Location | Split Rule | Notes |
| --- | --- | --- | --- | --- |
| - [ ] | Tuning font pack (e.g. `Arial`, `Roboto`, `DejaVu Sans`) | `data/tuning/fonts/` | **Tuning ONLY** | Vietnamese diacritics support required |
| - [ ] | Held-out eval font pack (e.g. `Be Vietnam Pro`, `Noto Serif`, monospaced scanner fonts like `Courier`) | `data/eval/fonts/` | **Eval ONLY (disjoint)** | Must NOT overlap with tuning fonts, sizes, contrasts, or positions |
| - [ ] | 100% synthetic Vietnamese PHI templates | `data/tuning/` & `data/eval/` | Disjoint values | Fake Vietnamese names, DOBs, 12-digit **CCCD** format, 15-char **thẻ BHYT** format, fake hospital names — **zero real patient data** |

### E. Real Baseline Tools & Offline OCR Weights (CPU Cache)

| Status | Package / Asset | Source | Purpose |
| --- | --- | --- | --- |
| - [ ] | `dicom-anonymizer` | PyPI | Real baseline #3 (record exact version & config) |
| - [ ] | `deid` (`pydicom`) | PyPI | Real baseline #4 (record exact version & recipe) |
| - [ ] | `rapidocr-onnxruntime` and/or PaddleOCR Vietnamese weights | PyPI / official model hub | Stage 3 Vietnamese diacritics OCR (cache offline for reproducible CPU benchmarks) |
| - [ ] | `pylibjpeg` (+ JPEG/JPEG-LS/OpenJPEG plugins) and/or `python-gdcm` | PyPI | Stage 4 compressed & multi-frame DICOM decode/re-encode |

---

## 3. Hard Leakage & Licensing Guardrails

1. **Zero Tuning-to-Eval Leakage:** Never reuse tuning fonts, font sizes, contrast ranges, or overlay coordinates when generating the held-out **≥ 1,000 synthetic PHI** evaluation set (`docs/BENCHMARK_PROTOCOL.md`).
2. **Never Pool Real & Synthetic Metrics:** Real burned-in text results are always reported in their own row with Clopper-Pearson 95% CI, sample size, and unit of analysis.
3. **Restricted Datasets Blocked from Demo:** Never upload or display **CheXpert** or any non-redistributable dataset in the public Streamlit demo or repo outputs.
4. **Zero Real PHI:** Never download, store, commit, or use real Vietnamese hospital patient records in this repo, tests, or screenshots.
5. **Attribution:** Record exact dataset version, download date, collection DOI/URL, and license note in your benchmark run log whenever populating `data/raw/`.
