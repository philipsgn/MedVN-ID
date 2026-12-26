"""Unit tests for secondary real TCIA 2D E2E benchmark evaluator (synthetic fixtures)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
from pydicom import dcmwrite
from pydicom.dataset import Dataset, FileMetaDataset
from pydicom.uid import UID, ExplicitVRLittleEndian

from benchmarks.eval_tcia_2d_e2e import evaluate_tcia_2d_files
from meddeid_vn.config import load_profile
from meddeid_vn.pixel import BoundingBox, OcrDetection

TEST_KEY = b"unit-test-synthetic-key-00000001"
PROFILE_PATH = Path("profiles/vn_strict_v1.yaml")


class _SelectiveLowConfOcr:
    """Returns empty OCR on clean frames and low-confidence text on dark-marker frames."""

    def detect(self, frame: Any) -> list[OcrDetection]:
        arr = np.asarray(frame)
        if int(arr[0, 0]) == 255:
            return [
                OcrDetection(
                    box=BoundingBox(x0=2, y0=2, x1=20, y1=12),
                    text="BLUR",
                    confidence=0.30,
                )
            ]
        return []


def _write_synth_cr(path: Path, patient_id: str, sop_suffix: str, marker_px: int = 120) -> Path:
    meta = FileMetaDataset()
    meta.MediaStorageSOPClassUID = UID("1.2.840.10008.5.1.4.1.1.1")
    meta.MediaStorageSOPInstanceUID = UID(f"1.2.826.0.1.3680043.8.498.77{sop_suffix}")
    meta.TransferSyntaxUID = ExplicitVRLittleEndian

    ds = Dataset()
    ds.file_meta = meta
    ds.Modality = "CR"
    ds.SOPClassUID = meta.MediaStorageSOPClassUID
    ds.SOPInstanceUID = meta.MediaStorageSOPInstanceUID
    ds.StudyInstanceUID = UID(f"1.2.826.0.1.3680043.8.498.78{sop_suffix}")
    ds.SeriesInstanceUID = UID(f"1.2.826.0.1.3680043.8.498.79{sop_suffix}")
    ds.PatientName = "SYNTH_TCIA_PATIENT"
    ds.PatientID = patient_id
    ds.AccessionNumber = f"ACC{sop_suffix}"
    ds.StudyDate = "20240901"
    ds.Rows = 32
    ds.Columns = 32
    ds.BitsAllocated = 8
    ds.BitsStored = 8
    ds.HighBit = 7
    ds.PixelRepresentation = 0
    ds.PhotometricInterpretation = "MONOCHROME2"
    ds.SamplesPerPixel = 1
    arr = np.full((32, 32), 120, dtype=np.uint8)
    arr[0, 0] = marker_px
    ds.PixelData = arr.tobytes()
    ds.add_new((0x0019, 0x0010), "LO", "SYNTH_VENDOR")
    ds.add_new((0x0019, 0x1001), "LO", "SYNTH_PRIV")
    dcmwrite(path, ds, enforce_file_format=True)
    return path


def test_evaluate_tcia_2d_files_tracks_linkage_private_tags_and_ci(tmp_path: Path) -> None:
    p1 = _write_synth_cr(tmp_path / "a.dcm", "SYNTH_TCIA_PATIENT_01", "01", marker_px=120)
    p2 = _write_synth_cr(tmp_path / "b.dcm", "SYNTH_TCIA_PATIENT_01", "02", marker_px=120)
    p3 = _write_synth_cr(tmp_path / "c.dcm", "SYNTH_TCIA_PATIENT_02", "03", marker_px=255)

    profile = load_profile(PROFILE_PATH)
    report = evaluate_tcia_2d_files([p1, p2, p3], profile, _SelectiveLowConfOcr(), TEST_KEY)

    assert report["files_evaluated"] == 3
    assert report["clean_count"] == 2
    assert report["quarantined_count"] == 1
    assert report["multi_image_patients_checked"] == 1
    assert report["multi_image_patients_consistent"] == 1
    assert report["private_tags_before_on_clean"] == 4
    assert report["private_tags_removed_on_clean"] == 4
    assert report["structural_integrity_passed"] == 2
    q_lo, q_hi = report["quarantine_rate_ci_95"]
    assert 0.0 <= q_lo <= q_hi <= 1.0
    serialized = json.dumps(report)
    assert "SYNTH_TCIA_PATIENT" not in serialized
    assert "SYNTH_PRIV" not in serialized
