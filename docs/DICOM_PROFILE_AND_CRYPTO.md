# DICOM Profile & Cryptographic Linkage Specification

This spec defines Stage 1 (Metadata Whitelist) and Stage 2 (Longitudinal Cryptographic Linkage) of MedDeID-VN.

## 1. Whitelist Philosophy

MedDeID-VN uses an **allowlist (whitelist)** driven by a versioned profile (`profiles/`). Only explicitly approved tags are retained or transformed; **every unknown or unlisted tag is dropped by default** (safer than blacklisting because vendor-specific or novel PHI tags fail safely).

### Mandatory Output Marking Tags

| Tag | Name | Value / Action |
| --- | --- | --- |
| `(0012,0062)` | `PatientIdentityRemoved` | Set to `YES` after Stage 1–5 pass |
| `(0012,0063)` | `DeidentificationMethod` | Set to method string including **profile ID & version** (e.g. `MedDeID-VN profile=<id>@<ver>`) |
| `(0028,0301)` | `BurnedInAnnotation` | Update after Stage 3 pixel redaction and 2nd-pass OCR verification |

---

## 2. Element-Class Handling Matrix

| Element Class | Default Action | Notes |
| --- | --- | --- |
| Standard whitelisted tags | Retain / transform per profile | Non-identifying acquisition & geometry tags needed for downstream reading/validation |
| Unlisted standard tags | **Drop** (or Quarantine) | If profile marks an unknown class as review-required, route to Quarantine |
| Private Tags (odd groups) | **Drop all** | High leak vector on GE, Siemens, Philips headers |
| Overlay Planes `(60xx,xxxx)` | **Drop all** | Can contain burned-in annotations or patient IDs |
| Curve Data `(50xx,xxxx)` | **Drop all** | Legacy waveform/annotation channel |
| Icon Image Sequence `(0088,0200)` | **Drop all** | Embedded thumbnail often retains unredacted burned-in text |
| Nested Sequences (`SQ`) | **Recurse with whitelist** | Apply identical whitelist & drop logic at every nesting depth |
| Free-text tags | **Drop / scrub** | `StudyDescription`, `SeriesDescription`, `ImageComments`, `ProtocolName`, physician names, institution names |
| DICOM Structured Reports (`SR`) | **Sanitize structure** | Remove free-text content items while preserving structural hierarchy (may drop/simplify if cut priority #1 is invoked) |
| File Meta Header `(0002,xxxx)` | **Sanitize / rebuild** | Update media storage SOP Instance UID to match remapped UID; drop source AE titles |
| `DICOMDIR` | **Rebuild or drop** | Prevent residual patient/file references in directory records |
| File names & directory paths | **Replace with hashed ID** | Never keep original filenames/folders containing names or MRNs |

---

## 3. Cryptographic Longitudinal Linkage

All linkage is **stateless** (no mapping table stored), keyed by a single project secret `K_project`.

### 3.1 Pseudonymous Identifiers (`HMAC-SHA256`)

- Formula: `HMAC-SHA256(K_project, normalized_value)` -> truncate and encode to safe charset matching DICOM VR limits.
- Strict VR & length enforcement (unit-tested):
  - `PatientID` `(0010,0020)`, VR **`LO`**: max **64 characters**.
  - `AccessionNumber` `(0008,0050)`, VR **`SH`**: max **16 characters**.
- Same `K_project` + same input always produces the same pseudonym, enabling multi-visit tracking without persisting raw PHI.

### 3.2 Consistent Date Shifting

- Patient offset `k` (in days) is deterministically derived from `HMAC-SHA256(K_project, PatientID)` mapped into a configured bounded day range.
- Every date tag retained for that patient shifts by the same `k`, preserving **inter-visit intervals** across studies without a lookup table.
- All runs for the same patient with the same `K_project` produce the same `k`.

### 3.3 Consistent UID Remapping

- Format: `2.25.<decimal_integer>` derived deterministically from `HMAC-SHA256(K_project, original_uid)`.
- Strict limit: **≤ 64 characters** (DICOM `UI` VR bound).
- Preserves relational integrity across `StudyInstanceUID`, `SeriesInstanceUID`, `SOPInstanceUID`, and references (including File Meta `(0002,0003)`).

---

## 4. Key Management (`K_project`)

- **Loading:** Loaded via environment variable or simulated KMS interface; never hardcoded, never committed, never written to audit logs.
- **Rotation:** Documented versioned rotation procedure — rotating `K_project` breaks longitudinal linkage with prior batches unless dual-version migration is explicitly scheduled under a new profile/key epoch.
- **Key Loss:** Because linkage is stateless with no mapping table, losing `K_project` irreversibly prevents re-linking new visits to old pseudonyms (by design for privacy).
- **Key Exposure Risk:** Exposure of `K_project` enables dictionary/offline correlation attacks on predictable IDs (e.g. sequential MRNs, CCCD, BHYT). Mitigate via high-entropy secrets, restricted access, isolated environments, and periodic rotation.

---

## 5. Pixel Burn-In Detection Scope (Summary)

- **Ultrasound:** Read `SequenceOfUltrasoundRegions` `(0018,6011)` to separate diagnostic pixel region from peripheral header/text zones.
- **X-ray:** Border scan mode (default) or full-image strict scan mode.
- **VN Patterns:** Vietnamese diacritics-tuned OCR (RapidOCR or PaddleOCR) combined with regex for Name, DOB, **CCCD**, and **thẻ BHYT**.
- **Safe-mode rule:** Redact **every** detected text box inside the active ROI, not only regex matches, then re-run **2nd-pass OCR** (any residual text triggers quarantine).
