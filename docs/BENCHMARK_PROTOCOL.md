# Benchmark & Evaluation Protocol

This document governs how MedDeID-VN is evaluated. No headline number may be published in `README.md`, reports, or CVs without following this protocol.

## 1. Datasets & Ground Truth Separation

| Dataset Role | Source / Construction | Separation Rule |
| --- | --- | --- |
| Metadata & Private Tags | Public DICOM from `pydicom` and **TCIA**; prioritize series with real **GE, Siemens, Philips** Private Tags | Separate evaluation series from profile debugging fixtures |
| Synthetic Burn-In (Primary) | **≥ 1,000 synthetic PHI spans** overlaid on clean images | Disjoint **fonts, sizes, contrasts, and positions** from the rule-tuning set |
| Real Burned-In Text (Secondary) | Small public subset of real ultrasound, screenshots, and scanned images | Reported **separately** from synthetic burn-in; never pooled to hide weak real performance |
| Ground Truth Labels | Human-annotated bounding boxes / tag labels | Stored separately from pipeline code; explicit unit of analysis recorded (`per-PHI-span`, `per-image`, `per-tag`) |

Zero real hospital PHI from Vietnam is used or committed.

---

## 2. Comparison Systems & Ablations

Run real tools on the exact same held-out evaluation sets:

1. **No-op baseline:** Unmodified input (risk upper bound).
2. **PS3.15 Basic Profile (self-implemented):** Internal baseline following DICOM PS3.15 Basic Profile.
3. **`dicom-anonymizer`:** Actual tool execution (record exact version & config).
4. **`deid` (`pydicom`):** Actual tool execution (record exact version & recipe).
5. **MedDeID-VN (full)** + **Ablations** measuring each layer's contribution:
   - Minus Private/Overlay/Curve/Icon stripping
   - Minus OCR pixel redaction
   - Minus 2nd-pass OCR verification
   - Minus whitelist (blacklist fallback comparison)

> **Hard Rule:** Do **not** claim comparison against **RSNA CTP** unless RSNA CTP was actually installed, configured, and executed in this repository.

---

## 3. Metrics & Statistical Reporting

Every proportion MUST include **Clopper-Pearson 95% confidence interval**, sample size `n`, and unit of analysis. When multiple PHI spans are nested within the same image, **per-image cluster bootstrap 95% CI** (`cluster_bootstrap_ci`, fixed seed) is reported alongside exact Clopper-Pearson 95% CI to account for intra-image correlation.

| Metric | Unit of Analysis | Definition / Notes |
| --- | --- | --- |
| Tag-level PHI recall | Per PHI tag | Fraction of identifying tags dropped or properly pseudonymized |
| Pixel-level PHI recall | Per PHI span | Fraction of burned-in PHI boxes meeting the `>= 85%` redaction-coverage proxy (`compute_box_recall`, `min_coverage=0.85`); not a guarantee of 100%-pixel character removal |
| Leak rate & 95% upper bound | Per PHI span / per image | E.g., `0/1,000` yields 95% upper bound ≈ `0.3%` (never report as "0% leak") |
| Anatomical False Redaction Rate | Pixel area vs lung mask | Fraction of redaction boxes overlapping anatomical lung region |
| Quarantine rate | Per study / image | Operational cost of fail-closed design |
| Output file validity | Per output file | Fraction readable by `pydicom` and passing `dciodvfy` or equivalent |
| Latency & throughput | Per case / min | Measured on CPU with documented CPU model, cores, RAM, and batch size |

---

## 4. Completion Criteria

- **Pixel leak rate:** Clopper-Pearson 95% upper bound **≤ 0.5%** on ≥ 1,000 synthetic burn-in PHI samples. If not achieved, report honestly and tighten quarantine thresholds.
- **Anatomy safety:** Anatomical False Redaction Rate published; **no** redaction box overlapping the central lung zone on passed (non-quarantined) cases.
- **Output validity:** 100% of processed cases are either structurally valid outputs or quarantined.
- **Automated unit tests:** Deterministic tests passing for HMAC, date shift, UID remapping, VR/length bounds (`SH` ≤ 16, `LO` ≤ 64, `UI` ≤ 64), and compressed/multi-frame DICOM handling.

---

## 5. Required Failure Analysis Gallery

Every benchmark report must include visual failure examples covering:

1. Low-contrast / blurry burned-in text.
2. Text overlapping anatomical ribs or dense bone structures.
3. Unusual or stylized fonts absent from rule-tuning set.
4. Vietnamese diacritics misread by OCR.

Explain whether each failure was caught by 2nd-pass OCR / quarantine or escaped, and link any resulting bug fix to `docs/BUG_LOG.md`.
