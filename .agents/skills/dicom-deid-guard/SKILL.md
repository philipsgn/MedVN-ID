---
name: dicom-deid-guard
description: Domain safety checklist for implementing or reviewing MedDeID-VN DICOM metadata whitelisting, HMAC/date-shift/UID crypto, Vietnamese burn-in OCR/redaction, and structural validation (Stages 1-5).
---

# DICOM De-Identification Guard (`dicom-deid-guard`)

Activate this skill whenever creating, editing, or reviewing code/tests touching **Stages 1–5** (`metadata.py`, `crypto.py`, `pixel.py`, `validate.py`, `quarantine.py`, or `profiles/`). Consult `docs/DICOM_PROFILE_AND_CRYPTO.md` and `docs/ARCHITECTURE_AND_PIPELINE.md` first.

## Stage 1: Metadata Whitelist Checklist

- [ ] **Whitelist-only (allowlist):** Unknown/unlisted tags are dropped by default (or quarantined if flagged for manual profile review). Never regress to blacklist-only.
- [ ] **All high-risk classes handled:** Private Tags (odd groups), Overlay Planes `(60xx,xxxx)`, Curve Data `(50xx,xxxx)`, Icon Image Sequence `(0088,0200)`, nested Sequences (`SQ`, recursive), free-text tags (`StudyDescription`, `SeriesDescription`, `ImageComments`, `ProtocolName`, physician & institution names), DICOM SR free text, File Meta Header `(0002,xxxx)`, `DICOMDIR`, and original filenames/paths.
- [ ] **Mandatory output markers:**
  - `(0012,0062)` `PatientIdentityRemoved` = `YES`
  - `(0012,0063)` `DeidentificationMethod` includes active **profile ID & version**
  - `(0028,0301)` `BurnedInAnnotation` updated accurately after Stage 3 redaction & 2nd-pass OCR

## Stage 2: Cryptographic Linkage Checklist

- [ ] **Stateless deterministic HMAC:** `HMAC-SHA256(K_project, normalized_value)` with no mapping table stored.
- [ ] **Strict VR & length bounds (unit-tested):**
  - `PatientID` `(0010,0020)` (`LO`): **≤ 64 chars**
  - `AccessionNumber` `(0008,0050)` (`SH`): **≤ 16 chars**
  - Remapped UIDs (`UI`): `2.25.<decimal>`, **≤ 64 chars**
- [ ] **Consistent date shift `k`:** Derived deterministically from `HMAC-SHA256(K_project, PatientID)`, preserving inter-visit intervals across batches/runs.
- [ ] **Relational UID integrity:** `StudyInstanceUID`, `SeriesInstanceUID`, `SOPInstanceUID`, references, and File Meta `(0002,0003)` stay consistent.
- [ ] **Secret hygiene:** Missing/invalid `K_project` fails closed to quarantine; never hardcode or log keys.

## Stage 3: Pixel Burn-In Redaction Checklist

- [ ] **Modality ROI:** Ultrasound uses `SequenceOfUltrasoundRegions` `(0018,6011)`; X-ray uses border scan (default) or strict full-image scan.
- [ ] **Vietnamese OCR + patterns:** RapidOCR/PaddleOCR tuned for Vietnamese diacritics + regex for Name, DOB, **CCCD** (12 digits), and **thẻ BHYT** (15 chars).
- [ ] **Safe-mode redaction:** Redact **all** detected text spans inside active ROI, not only regex hits.
- [ ] **Mandatory 2nd-pass OCR:** Re-run OCR after redaction; any residual text or low confidence triggers quarantine.

## Stage 4–5: Re-Encoding, Validation & Fail-Closed Gate

- [ ] **Pixel preservation:** Preserve transfer syntax and photometric interpretation on compressed and multi-frame images (`pylibjpeg` / `gdcm`).
- [ ] **Structural validity:** Re-read serialized output with `pydicom` and validate with `dciodvfy` (or equivalent structural validator).
- [ ] **Zero silent emits:** Any decode failure, OCR error, unknown review-required tag, VR overflow, or validation error routes to the Quarantine Queue with a PHI-free reason code.
- [ ] **Synthetic tests only:** Every unit/regression test uses synthetic zero-PHI fixtures.
