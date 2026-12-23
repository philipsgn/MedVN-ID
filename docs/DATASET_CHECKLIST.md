# Dataset, Mask, Font & Baseline Tool Download Checklist

Verified official names, portals, and licenses for **MedDeID-VN**. Never commit raw DICOMs, images, or `.parquet` files to Git (`.gitignore` blocks `data/`, `*.dcm`, `*.dicom`, `*.parquet`).

## 1. Local Storage Layout (Gitignored)

```text
data/
  raw/dicom/       # TCIA & pydicom-data DICOM collections
  raw/cxr/         # NIH ChestX-ray14 subset & NLM lung mask sets
  tuning/          # OCR/regex & profile rule-tuning ONLY (disjoint from eval)
  eval/            # Strictly held-out evaluation sets + human ground truth
  synthetic_demo/  # Synthetic / CC0 assets safe for public Streamlit demo
```

---

## 2. Verified Download Checklist

### A. Gold-Standard DICOM Metadata, Private Tags & Ultrasound ROI (`data/raw/dicom/`)

- [x] **`Pseudo-PHI-DICOM-Data`** (TCIA / NCI MIDI) — Downloaded locally to `data/raw/pseudo_phi_dicom_data/` (1,693 `.dcm` verified, 100% with real Private Tags across GE/SIEMENS/Philips/FUJIFILM/TOSHIBA; 72 2D `CR`/`DX`/`MG` + 1,621 3D `CT`/`MR`/`PT`).
  - **License:** CC BY 4.0 (attribution required) | **Portal:** https://www.cancerimagingarchive.net/ | **Demo safe:** Check attribution & collection terms
- [ ] **`COVID-19-AR`** (TCIA, optional) — Chest X-ray (`CR`/`DX`) and CT DICOMs from 105 patients.
  - **License:** CC BY 4.0 (attribution required) | **Portal:** https://www.cancerimagingarchive.net/ | **Demo safe:** Verify attribution
- [ ] **`MIDRC-RICORD-1c`** (TCIA, optional) — 998 `DX`/`CR` chest X-ray exams (361 patients) across multiple international sites.
  - **License:** **CC BY-NC 4.0** (non-commercial research only — keep out of commercial demos) | **Portal:** https://www.cancerimagingarchive.net/
- [x] **`B-MODE-AND-CEUS-LIVER`** (TCIA/IDC — **primary DICOM ultrasound target**) — Downloaded bounded representative series `LiverUS-107` via `idc-index` into `data/raw/dicom/B-MODE-AND-CEUS-LIVER/LiverUS-107/` (3 multi-frame GE Healthcare `US` `.dcm`, 247.7 MB, 3/3 with `(0018,6011)` `SequenceOfUltrasoundRegions` & Private Tags). Do **not** download full 272 GB collection.
  - **License:** CC BY 4.0 | **Portal:** https://www.cancerimagingarchive.net/
- [ ] ~~`BREAST-LESIONS-USG`~~ — **Correction:** distributed on TCIA as **PNG + XLSX only** (no `.dcm` files or `(0018,6011)` DICOM headers). Do **not** use as a DICOM ultrasound benchmark; use `B-MODE-AND-CEUS-LIVER` above instead.
- [ ] **`pydicom-data`** (PyPI / `pydicom`) — Official `pydicom` test DICOMs (JPEG/JPEG2000/RLE compressed, multi-frame, overlays, private tags).
  - **License:** MIT | **Docs:** https://pydicom.org/ | **Demo safe:** Yes

*(Access TCIA collections via NBIA Data Retriever or `tcia-utils`.)*

### B. Clean Base Images & Lung Masks (`data/raw/cxr/`)

- [x] **`NIH ChestX-ray14`** (NIH Clinical Center) — Downloaded `images_001` subset locally to `data/raw/images_001_nih/images/` (4,999 frontal CXR `.png`, CC0 / NIH open-access). Does not bundle native lung masks.
  - **License:** NIH Clinical Center open-access / CC0 (cite NIH) | **Box:** https://nihcc.app.box.com/v/ChestXray-NIHCC (also on Google Cloud Public Datasets) | **Demo safe:** Yes
- [x] **`NLM-MontgomeryCXRSet`** (U.S. NLM / NIH) — Downloaded locally to `data/raw/NLM-MontgomeryCXRSet/MontgomerySet/` (138/138 matched PA CXR + `leftMask`/`rightMask` pairs verified).
  - **License:** U.S. Gov Public Domain / Open Research | **Directory:** https://data.lhncbc.nlm.nih.gov/public/Tuberculosis-Chest-X-ray-Datasets/Montgomery-County-CXR-Set/MontgomerySet/ | **Note:** automated Python `urllib` returned HTTP 403; downloaded via browser.
- [ ] **`NLM Shenzhen CXR Set`** (U.S. NLM / NIH, optional extra PA CXRs) — ~662 PA CXRs from the same NLM index above.
  - **License:** U.S. Gov Public Domain / Open Research | **Index:** https://lhncbc.nlm.nih.gov/LHC-downloads/downloads.html#tuberculosis-image-data-sets

### C. Real Burned-In Text Subset (Secondary Eval — Reported Separately)

- [ ] Curated small public subset of real ultrasound, medical screenshots, or scanned 2D films with real burned-in text.
  - **Rule:** Verify per-file license; report **separately** from synthetic burn-in metrics (never pool); local eval only unless redistribution is explicitly allowed.

### D. Disjoint Vietnamese Fonts & 100% Synthetic PHI Corpus

- [ ] Tuning fonts (`data/tuning/fonts/`): e.g., `Arial`, `Roboto`, `DejaVu Sans` (full Vietnamese diacritics). **Tuning ONLY.**
- [ ] Held-out eval fonts (`data/eval/fonts/`): e.g., `Be Vietnam Pro`, `Noto Serif`, monospaced scanner fonts (`Courier`). **Strictly disjoint** from tuning fonts, sizes, contrasts, and overlay positions.
- [ ] 100% synthetic Vietnamese PHI templates (`data/tuning/` and `data/eval/`, disjoint values): fake names, DOBs, 12-digit **CCCD**, 15-char **thẻ BHYT**, fake clinic names — **zero real patient data**.

### E. Official Validators, Real Baselines & Offline OCR/Codec Packages

- [ ] **`dicom3tools` (`dciodvfy`)** by David Clunie — Stage 4 DICOM standard structural validator (`https://www.dclunie.com/dicom3tools.html`).
- [x] **`dicom-anonymizer`** (KitwareMedical, PyPI `2.1.0`) — Real baseline #3 (`https://github.com/KitwareMedical/dicom-anonymizer`). Executed in `benchmarks/baselines.py`.
- [x] **`deid`** (`pydicom/deid`, PyPI `0.4.13`) — Real baseline #4 (`https://github.com/pydicom/deid`). Executed in `benchmarks/baselines.py`.
- [x] **`rapidocr-onnxruntime`** (`1.4.4`) + **`opencv-python-headless`** (`5.1.0.95`) installed locally for Stage 3 CPU OCR (PaddleOCR VN weights optional).
- [ ] **`pylibjpeg`** (+ JPEG/JPEG-LS/OpenJPEG plugins) and/or **`python-gdcm`** for Stage 4 compressed/multi-frame DICOM handling.

---

## 3. Hard Leakage & Licensing Guardrails

1. **Zero Tuning-to-Eval Leakage:** Never reuse tuning fonts, font sizes, contrast ranges, or coordinates in the held-out **≥ 1,000 synthetic PHI** evaluation set (`docs/BENCHMARK_PROTOCOL.md`).
2. **Never Pool Real & Synthetic Metrics:** Report real burned-in text results separately with Clopper-Pearson 95% CI, sample size, and unit of analysis.
3. **Respect Non-Commercial & Restricted Terms:** Keep `MIDRC-RICORD-1c` (**CC BY-NC 4.0**) strictly for non-commercial research; never put **CheXpert** or any non-redistributable dataset into public demos.
4. **Zero Real PHI:** Never download, store, commit, or screenshot real Vietnamese hospital patient records.
5. **Attribution:** Log exact collection name, version/DOI, download date, and license whenever populating `data/raw/`.
