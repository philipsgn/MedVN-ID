"""Unit tests for Stage 4 structural DICOM output validation."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from pydicom.dataset import Dataset, FileMetaDataset
from pydicom.tag import Tag
from pydicom.uid import UID, ExplicitVRLittleEndian

from meddeid_vn.config import load_profile
from meddeid_vn.crypto import apply_crypto_linkage
from meddeid_vn.metadata import filter_metadata
from meddeid_vn.models import QuarantineReason
from meddeid_vn.validate import validate_dicom_output

PROFILE_PATH = Path("profiles/vn_strict_v1.yaml")
TEST_KEY = b"0123456789abcdef0123456789abcdef"


def _make_valid_cr_dicom() -> Dataset:
    meta = FileMetaDataset()
    meta.MediaStorageSOPClassUID = UID("1.2.840.10008.5.1.4.1.1.1")
    meta.MediaStorageSOPInstanceUID = UID("1.2.826.0.1.3680043.8.498.40001")
    meta.TransferSyntaxUID = ExplicitVRLittleEndian

    pixels = np.full((16, 16), 128, dtype=np.uint8)
    ds = Dataset()
    ds.file_meta = meta
    ds.Modality = "CR"
    ds.SOPClassUID = UID("1.2.840.10008.5.1.4.1.1.1")
    ds.SOPInstanceUID = UID("1.2.826.0.1.3680043.8.498.40001")
    ds.StudyInstanceUID = UID("1.2.826.0.1.3680043.8.498.40002")
    ds.SeriesInstanceUID = UID("1.2.826.0.1.3680043.8.498.40003")
    ds.PatientID = "SYNTH-VAL-001"
    ds.AccessionNumber = "SYNTH-ACC-01"
    ds.StudyDate = "20240501"
    ds.Rows = 16
    ds.Columns = 16
    ds.BitsAllocated = 8
    ds.BitsStored = 8
    ds.HighBit = 7
    ds.PixelRepresentation = 0
    ds.PhotometricInterpretation = "MONOCHROME2"
    ds.SamplesPerPixel = 1
    ds.PixelData = pixels.tobytes()
    return ds


def test_validate_dicom_output_passes_on_valid_roundtrip() -> None:
    profile = load_profile(PROFILE_PATH)
    original = _make_valid_cr_dicom()
    filtered, _ = filter_metadata(original, profile)
    candidate, _ = apply_crypto_linkage(filtered, TEST_KEY, profile)

    report = validate_dicom_output(original, candidate)

    assert report.readable is True
    assert report.pixel_shape_preserved is True
    assert report.photometric_preserved is True
    assert report.transfer_syntax_preserved is True
    assert report.markers_present is True
    assert report.quarantine_reasons == []


def test_validate_dicom_output_flags_corrupt_or_mismatched_photometric() -> None:
    profile = load_profile(PROFILE_PATH)
    original = _make_valid_cr_dicom()
    filtered, _ = filter_metadata(original, profile)
    candidate, _ = apply_crypto_linkage(filtered, TEST_KEY, profile)
    candidate.PhotometricInterpretation = "MONOCHROME1"

    report_photo = validate_dicom_output(original, candidate)
    assert report_photo.photometric_preserved is False
    assert QuarantineReason.VALIDATION_FAILED in report_photo.quarantine_reasons

    corrupt, _ = apply_crypto_linkage(filtered, TEST_KEY, profile)
    corrupt.PixelData = b"\x00\x01"
    report_corrupt = validate_dicom_output(original, corrupt)
    assert QuarantineReason.VALIDATION_FAILED in report_corrupt.quarantine_reasons


def test_validate_dicom_output_flags_missing_deid_markers() -> None:
    profile = load_profile(PROFILE_PATH)
    original = _make_valid_cr_dicom()
    filtered, _ = filter_metadata(original, profile)
    candidate, _ = apply_crypto_linkage(filtered, TEST_KEY, profile)
    del candidate[Tag(0x0012, 0x0062)]

    report = validate_dicom_output(original, candidate)
    assert report.markers_present is False
    assert QuarantineReason.VALIDATION_FAILED in report.quarantine_reasons
