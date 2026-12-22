# Stage 1–2 Implementation Plan: Metadata Whitelist & Crypto Linkage

## Goal
Implement and unit-test **Stage 1** (`src/meddeid_vn/metadata.py`) and **Stage 2** (`src/meddeid_vn/crypto.py`) following TDD, grounded in `docs/DICOM_PROFILE_AND_CRYPTO.md` and `.agents/skills/dicom-deid-guard/SKILL.md`.

## Specs Consulted
- `AGENTS.md` (fail-closed, whitelist-only, VR length limits, zero PHI)
- `docs/DICOM_PROFILE_AND_CRYPTO.md` (Stages 1–2 matrix, markers, HMAC/date-shift/UID rules)
- `.agents/skills/dicom-deid-guard/SKILL.md` (Stage 1–2 safety checklist)

## Design Details & Pitfalls Addressed
- **Preserve pixel payload:** `filter_metadata` explicitly retains `(0x7FE0, 0x0010)` `PixelData`, `(0x7FE0, 0x0008)` `FloatPixelData`, and `(0x7FE0, 0x0009)` `DoubleFloatPixelData`.
- **Preserve Ultrasound ROI geometry:** `profiles/vn_strict_v1.yaml` whitelists `SequenceOfUltrasoundRegions` child geometry tags (`RegionSpatialFormat`, `RegionDataType`, `RegionFlags`, `RegionLocationMinX0..MaxY1`, `PhysicalUnitsX/YDirection`, `PhysicalDeltaX/Y`) so recursive sequence filtering keeps Stage 3 ROI coordinates while stripping nested PHI/private tags.
- **Unknown review-required tags:** `ProfileConfig.review_required_tags` lets Stage 1 emit `QuarantineReason.UNKNOWN_TAG_REVIEW` while still dropping the tag.
- **Non-mutating:** Both `filter_metadata` and `apply_crypto_linkage` operate on deep copies.
- **Stateless crypto linkage:** `HMAC-SHA256(K_project, value)` with `PatientID` (`LO` ≤ 64), `AccessionNumber` (`SH` ≤ 16), UID `2.25.<128-bit-int>` (`UI` ≤ 64), and bounded negative day shift `k` derived from original `PatientID` (fallback `StudyInstanceUID`/`SOPInstanceUID`).
- **Key hygiene:** `validate_project_key` rejects `< 16`-byte keys and placeholder `replace-with-...` strings without echoing key material in exceptions.
- **PHI-free reports:** `MetadataReport` and `CryptoReport` use `extra="forbid"` and record counts/hashes/reason codes only.

## Files
- Modify: `profiles/vn_strict_v1.yaml`, `src/meddeid_vn/config.py`
- Create: `src/meddeid_vn/crypto.py`, `src/meddeid_vn/metadata.py`
- Test: `tests/test_crypto.py`, `tests/test_metadata.py`

## Verification & Doc-Sync
- `uv run pytest -v`, `uv run ruff check .`, `uv run mypy src tests`
- `codex-verify` temporarily skipped per user instruction (workspace out of credits)
- Sync `docs/CHECKLIST.md`, `CHANGELOG.md`, and run `< 8 KB` / link / anti-hype audit
