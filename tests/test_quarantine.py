"""Integration tests for Stage 5 fail-closed quarantine gate and end-to-end pipeline."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray
from pydicom.dataset import Dataset, FileMetaDataset
from pydicom.tag import Tag
from pydicom.uid import UID, ExplicitVRLittleEndian

from meddeid_vn.config import (
    MAX_ACCESSION_NUMBER_LEN,
    MAX_PATIENT_ID_LEN,
    load_profile,
)
from meddeid_vn.models import PipelineStatus, QuarantineReason
from meddeid_vn.pixel import BoundingBox, OcrDetection
from meddeid_vn.quarantine import evaluate_quarantine_gate, run_deid_pipeline

PROFILE_PATH = Path("profiles/vn_strict_v1.yaml")
TEST_KEY = b"0123456789abcdef0123456789abcdef"


class _StubOcr:
    def __init__(self, pass1: list[OcrDetection], pass2: list[OcrDetection]) -> None:
        self._pass1 = pass1
        self._pass2 = pass2
        self.calls = 0

    def detect(self, frame: NDArray[Any]) -> list[OcrDetection]:
        self.calls += 1
        return list(self._pass1) if self.calls == 1 else list(self._pass2)


def _make_full_synthetic_dicom(modality: str = "CR") -> Dataset:
    meta = FileMetaDataset()
    meta.MediaStorageSOPClassUID = UID("1.2.840.10008.5.1.4.1.1.1")
    meta.MediaStorageSOPInstanceUID = UID("1.2.826.0.1.3680043.8.498.50001")
    meta.TransferSyntaxUID = ExplicitVRLittleEndian
    meta.SourceApplicationEntityTitle = "SYNTH_AE"

    pixels = np.full((64, 64), 180, dtype=np.uint8)
    ds = Dataset()
    ds.file_meta = meta
    ds.Modality = modality
    ds.SOPClassUID = UID("1.2.840.10008.5.1.4.1.1.1")
    ds.SOPInstanceUID = UID("1.2.826.0.1.3680043.8.498.50001")
    ds.StudyInstanceUID = UID("1.2.826.0.1.3680043.8.498.50002")
    ds.SeriesInstanceUID = UID("1.2.826.0.1.3680043.8.498.50003")
    ds.PatientName = "NGUYEN VAN SYNTHETIC"
    ds.PatientID = "SYNTH-PIPE-001"
    ds.AccessionNumber = "SYNTH-ACC-99999"
    ds.StudyDate = "20240615"
    ds.add_new(Tag(0x0011, 0x1010), "LO", "SYNTH_PRIVATE_SECRET")
    ds.Rows = 64
    ds.Columns = 64
    ds.BitsAllocated = 8
    ds.BitsStored = 8
    ds.HighBit = 7
    ds.PixelRepresentation = 0
    ds.PhotometricInterpretation = "MONOCHROME2"
    ds.SamplesPerPixel = 1
    ds.PixelData = pixels.tobytes()
    return ds


def test_evaluate_quarantine_gate_fail_closed() -> None:
    profile = load_profile(PROFILE_PATH)
    clean = evaluate_quarantine_gate("case_abc", profile, [])
    assert clean.status is PipelineStatus.CLEAN
    assert clean.reasons == []

    held = evaluate_quarantine_gate(
        "case_abc",
        profile,
        [QuarantineReason.LOW_OCR_CONFIDENCE, QuarantineReason.LOW_OCR_CONFIDENCE],
    )
    assert held.status is PipelineStatus.QUARANTINE
    assert held.reasons == [QuarantineReason.LOW_OCR_CONFIDENCE]


def test_pipeline_clean_emits_deidentified_dataset_and_phi_free_audit() -> None:
    profile = load_profile(PROFILE_PATH)
    ds = _make_full_synthetic_dicom("CR")
    det = OcrDetection(
        box=BoundingBox(x0=2, y0=1, x1=20, y1=6),
        text="SYNTH BURN TEXT",
        confidence=0.95,
    )
    out, result, audits = run_deid_pipeline(ds, TEST_KEY, profile, _StubOcr([det], []))

    assert result.status is PipelineStatus.CLEAN
    assert result.reasons == []
    assert out is not None
    assert "PatientName" not in out
    assert Tag(0x0011, 0x1010) not in out
    assert len(str(out.PatientID)) <= MAX_PATIENT_ID_LEN
    assert len(str(out.AccessionNumber)) <= MAX_ACCESSION_NUMBER_LEN
    assert str(out.BurnedInAnnotation) == "NO"
    assert len(audits) >= 1

    audit_blob = " ".join(record.model_dump_json() for record in audits)
    assert "NGUYEN VAN SYNTHETIC" not in audit_blob
    assert "SYNTH-PIPE-001" not in audit_blob
    assert "SYNTH BURN TEXT" not in audit_blob


def test_pipeline_fail_closed_quarantines_on_low_confidence_or_residual_text() -> None:
    profile = load_profile(PROFILE_PATH)
    ds = _make_full_synthetic_dicom("CR")
    low_det = OcrDetection(
        box=BoundingBox(x0=2, y0=1, x1=20, y1=6),
        text="SYNTH LOW",
        confidence=0.35,
    )
    out_low, res_low, _ = run_deid_pipeline(ds, TEST_KEY, profile, _StubOcr([low_det], []))
    assert out_low is None
    assert res_low.status is PipelineStatus.QUARANTINE
    assert QuarantineReason.LOW_OCR_CONFIDENCE in res_low.reasons

    high_det = OcrDetection(
        box=BoundingBox(x0=2, y0=1, x1=20, y1=6),
        text="SYNTH RESIDUAL",
        confidence=0.95,
    )
    out_res, res_res, _ = run_deid_pipeline(
        ds, TEST_KEY, profile, _StubOcr([high_det], [high_det])
    )
    assert out_res is None
    assert res_res.status is PipelineStatus.QUARANTINE
    assert QuarantineReason.RESIDUAL_TEXT_SECOND_PASS in res_res.reasons


def test_pipeline_rejects_3d_modality_ct_fail_closed() -> None:
    profile = load_profile(PROFILE_PATH)
    ds = _make_full_synthetic_dicom("CT")

    out, result, _ = run_deid_pipeline(ds, TEST_KEY, profile, _StubOcr([], []))

    assert out is None
    assert result.status is PipelineStatus.QUARANTINE
    assert QuarantineReason.UNSUPPORTED_MODALITY in result.reasons


def test_pipeline_quarantines_on_invalid_project_key() -> None:
    profile = load_profile(PROFILE_PATH)
    ds = _make_full_synthetic_dicom("CR")

    out, result, _ = run_deid_pipeline(ds, b"short", profile, _StubOcr([], []))

    assert out is None
    assert result.status is PipelineStatus.QUARANTINE
    assert QuarantineReason.MISSING_OR_INVALID_KEY in result.reasons


def test_same_patient_distinct_sop_uids_get_distinct_case_ids() -> None:
    profile = load_profile(PROFILE_PATH)
    ds1 = _make_full_synthetic_dicom("CR")
    ds1.PatientID = "SYNTH-LONG-01"
    ds1.SOPInstanceUID = UID("1.2.826.0.1.3680043.8.498.51001")
    ds2 = _make_full_synthetic_dicom("CR")
    ds2.PatientID = "SYNTH-LONG-01"
    ds2.SOPInstanceUID = UID("1.2.826.0.1.3680043.8.498.51002")

    out1, res1, _ = run_deid_pipeline(ds1, TEST_KEY, profile, _StubOcr([], []))
    out2, res2, _ = run_deid_pipeline(ds2, TEST_KEY, profile, _StubOcr([], []))

    assert out1 is not None and out2 is not None
    assert res1.status is PipelineStatus.CLEAN and res2.status is PipelineStatus.CLEAN
    assert res1.hashed_case_id != res2.hashed_case_id
    assert str(out1.PatientID) == str(out2.PatientID)
