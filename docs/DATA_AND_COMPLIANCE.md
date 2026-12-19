# Data Statement, Licensing & Compliance Framing

## 1. Mandatory Disclaimer Banner

Display the following notice prominently in `README.md`, documentation exports, and every web UI view:

> **Research & Operational-Support Tooling Only.** MedDeID-VN is not a diagnostic medical device and is not a certified legal compliance solution. It applies DICOM PS3.15 principles and Safe Harbor concepts. Legal review under **Nghị định 13/2023/NĐ-CP** and applicable Vietnamese personal data protection law is required before any use with real patient data.

---

## 2. Data Statement & Licensing Hard Constraints

- **Public Demo Data:** Strictly synthetic or explicitly redistributable data only. No restricted-license datasets or real hospital images may be uploaded, cached, or displayed in public demos.
- **Web Demo Retention:** FastAPI + Streamlit demo processes files **in-memory** with **15-minute auto-delete TTL**.
- **Repository Hygiene:** `.gitignore` blocks raw/output imaging directories, `.dcm`, `.dicom`, `.parquet`, `.env`, keys, and logs. Never commit patient images or identifying headers.
- **Source Attribution:** Document exact source, version, and license for every public DICOM sample (`pydicom` test data, TCIA collections) and synthetic generator seed.
- **Standalone Scope:** MedDeID-VN operates on DICOM files independently. Do **not** represent it as an end-to-end pipeline connected to external PNG/JPG chest X-ray datasets whose DICOM headers are already stripped.

---

## 3. Approved Regulatory Framing

| Avoid (Non-Compliant / Overclaiming) | Use Instead |
| --- | --- |
| "HIPAA compliant" | "Applies Safe Harbor principles as a technical de-identification reference" |
| "Tuân thủ Nghị định 13/2023" / "Legally compliant" | "Requires legal review under **Nghị định 13/2023/NĐ-CP** and current Vietnamese personal data protection law before clinical deployment" |
| "Guarantees anonymity" / "0% PHI leak" | "Reduces measured PHI exposure with Clopper-Pearson 95% CI and fail-closed quarantine" |
| "RSNA CTP equivalent" | "Benchmarked against a self-implemented PS3.15 Basic Profile and real open-source tools (`dicom-anonymizer`, `deid`)" |

---

## 4. Limitations & Threats to Validity

1. **Synthetic Burn-In Dominance:** Pixel redaction is primarily evaluated on synthetic burn-in overlays (≥ 1,000 samples); it has **not** yet been validated on real Vietnamese hospital ultrasound/X-ray archives.
2. **Real Text Sample Size:** Public real burned-in text images are scarce and reported separately with wider confidence intervals.
3. **Baseline Scope:** The PS3.15 baseline is self-implemented rather than full RSNA CTP; no RSNA CTP comparison is claimed unless actually run.
4. **Residual Re-Identification Risk:** De-identification reduces risk but cannot eliminate all re-identification pathways (e.g., quasi-identifiers across external datasets or 3D facial reconstruction).
5. **2D Modality Boundary:** Project scope is strictly **X-ray, ultrasound, and 2D images**. 3D craniofacial CT/MRI de-facing is out of scope.
6. **Key Compromise Risk:** Exposure of `K_project` threatens pseudonymized IDs derived from low-entropy formats (sequential MRNs, CCCD, BHYT).
7. **Operational Quarantine Cost:** Fail-closed defaults trade lower leak risk for higher manual review volume (quarantine rate); both must be reported together.
