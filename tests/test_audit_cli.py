"""Unit tests for Stage 6 PHI-free audit sinks, batch report, and CLI runner."""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from numpy.typing import NDArray
from pydicom import dcmwrite
from pydicom.dataset import Dataset, FileMetaDataset
from pydicom.uid import UID, ExplicitVRLittleEndian

from meddeid_vn.audit import (
    BatchSummary,
    JsonlAuditSink,
    export_batch_report,
    process_dicom_file,
)
from meddeid_vn.cli import main
from meddeid_vn.config import load_profile
from meddeid_vn.models import AuditRecord, PipelineResult, PipelineStatus, QuarantineReason
from meddeid_vn.pixel import BoundingBox, OcrDetection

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


class _FailingAuditSink:
    def write_records(self, records: Sequence[AuditRecord]) -> None:
        raise OSError("disk full")


def _write_synthetic_dcm(path: Path) -> Path:
    meta = FileMetaDataset()
    meta.MediaStorageSOPClassUID = UID("1.2.840.10008.5.1.4.1.1.1")
    meta.MediaStorageSOPInstanceUID = UID("1.2.826.0.1.3680043.8.498.60001")
    meta.TransferSyntaxUID = ExplicitVRLittleEndian

    pixels = np.full((64, 64), 180, dtype=np.uint8)
    ds = Dataset()
    ds.file_meta = meta
    ds.Modality = "CR"
    ds.SOPClassUID = UID("1.2.840.10008.5.1.4.1.1.1")
    ds.SOPInstanceUID = UID("1.2.826.0.1.3680043.8.498.60001")
    ds.StudyInstanceUID = UID("1.2.826.0.1.3680043.8.498.60002")
    ds.SeriesInstanceUID = UID("1.2.826.0.1.3680043.8.498.60003")
    ds.PatientName = "NGUYEN VAN SYNTHETIC"
    ds.PatientID = "SYNTH-STAGE6-001"
    ds.AccessionNumber = "SYNTH-ACC-6001"
    ds.StudyDate = "20240701"
    ds.Rows = 64
    ds.Columns = 64
    ds.BitsAllocated = 8
    ds.BitsStored = 8
    ds.HighBit = 7
    ds.PixelRepresentation = 0
    ds.PhotometricInterpretation = "MONOCHROME2"
    ds.SamplesPerPixel = 1
    ds.PixelData = pixels.tobytes()

    dcmwrite(path, ds, enforce_file_format=True)
    return path


def test_process_dicom_file_clean_writes_hashed_filename_and_jsonl_audit(
    tmp_path: Path,
) -> None:
    src = _write_synthetic_dcm(tmp_path / "NGUYEN_VAN_SYNTH_MRN123.dcm")
    clean_dir = tmp_path / "clean"
    quarantine_dir = tmp_path / "quarantine"
    audit_path = tmp_path / "audit.jsonl"

    profile = load_profile(PROFILE_PATH)
    det = OcrDetection(box=BoundingBox(x0=2, y0=1, x1=18, y1=5), text="SYNTH TEXT", confidence=0.95)
    result = process_dicom_file(
        input_path=src,
        output_dir=clean_dir,
        quarantine_dir=quarantine_dir,
        audit_sink=JsonlAuditSink(audit_path),
        key=TEST_KEY,
        profile=profile,
        ocr_engine=_StubOcr([det], []),
    )

    assert result.status is PipelineStatus.CLEAN
    clean_file = clean_dir / f"{result.hashed_case_id}.dcm"
    assert clean_file.exists()
    assert not (clean_dir / src.name).exists()

    raw_audit = audit_path.read_text(encoding="utf-8")
    lines = [line for line in raw_audit.splitlines() if line.strip()]
    assert len(lines) >= 1
    for line in lines:
        AuditRecord.model_validate_json(line)
    assert "NGUYEN_VAN_SYNTH_MRN123" not in raw_audit
    assert "NGUYEN VAN SYNTHETIC" not in raw_audit
    assert "SYNTH-STAGE6-001" not in raw_audit
    assert "SYNTH TEXT" not in raw_audit


def test_process_dicom_file_fail_closed_when_audit_sink_fails(tmp_path: Path) -> None:
    src = _write_synthetic_dcm(tmp_path / "SYNTH_AUDIT_FAIL.dcm")
    clean_dir = tmp_path / "clean"
    quarantine_dir = tmp_path / "quarantine"

    result = process_dicom_file(
        input_path=src,
        output_dir=clean_dir,
        quarantine_dir=quarantine_dir,
        audit_sink=_FailingAuditSink(),
        key=TEST_KEY,
        profile=load_profile(PROFILE_PATH),
        ocr_engine=_StubOcr([], []),
    )

    assert result.status is PipelineStatus.QUARANTINE
    assert QuarantineReason.AUDIT_WRITE_FAILED in result.reasons
    assert not clean_dir.exists() or list(clean_dir.glob("*.dcm")) == []


def test_process_dicom_file_quarantines_corrupt_file(tmp_path: Path) -> None:
    bad_file = tmp_path / "CORRUPT_PATIENT_XYZ.dcm"
    bad_file.write_bytes(b"not a dicom file at all")
    clean_dir = tmp_path / "clean"
    quarantine_dir = tmp_path / "quarantine"
    audit_path = tmp_path / "audit.jsonl"

    result = process_dicom_file(
        input_path=bad_file,
        output_dir=clean_dir,
        quarantine_dir=quarantine_dir,
        audit_sink=JsonlAuditSink(audit_path),
        key=TEST_KEY,
        profile=load_profile(PROFILE_PATH),
        ocr_engine=_StubOcr([], []),
    )

    assert result.status is PipelineStatus.QUARANTINE
    assert QuarantineReason.CORRUPT_INPUT in result.reasons
    assert not clean_dir.exists() or list(clean_dir.glob("*.dcm")) == []

    manifest = quarantine_dir / f"{result.hashed_case_id}.quarantine.json"
    assert manifest.exists()
    text = manifest.read_text(encoding="utf-8")
    assert "CORRUPT_PATIENT_XYZ" not in text


def test_export_batch_report_summarizes_counts_without_phi(tmp_path: Path) -> None:
    results = [
        PipelineResult(
            hashed_case_id="case_1",
            profile_version="vn_strict_v1@1.0.0",
            status=PipelineStatus.CLEAN,
            reasons=[],
        ),
        PipelineResult(
            hashed_case_id="case_2",
            profile_version="vn_strict_v1@1.0.0",
            status=PipelineStatus.QUARANTINE,
            reasons=[QuarantineReason.LOW_OCR_CONFIDENCE],
        ),
    ]
    report_path = tmp_path / "summary.json"
    summary = export_batch_report(results, report_path, "vn_strict_v1@1.0.0")

    loaded = BatchSummary.model_validate(json.loads(report_path.read_text(encoding="utf-8")))
    assert loaded == summary
    assert loaded.total_files == 2
    assert loaded.clean_count == 1
    assert loaded.quarantine_count == 1
    assert loaded.reason_counts == {"LOW_OCR_CONFIDENCE": 1}


def test_cli_run_batch_command(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MEDDEID_K_PROJECT", TEST_KEY.decode("utf-8"))
    in_dir = tmp_path / "in"
    in_dir.mkdir()
    _write_synthetic_dcm(in_dir / "SYNTH_CLI_001.dcm")

    clean_dir = tmp_path / "clean"
    quarantine_dir = tmp_path / "quarantine"
    audit_path = tmp_path / "audit.jsonl"
    report_path = tmp_path / "report.json"

    code = main(
        [
            "run",
            "--input",
            str(in_dir),
            "--profile",
            str(PROFILE_PATH),
            "--output-dir",
            str(clean_dir),
            "--quarantine-dir",
            str(quarantine_dir),
            "--audit-log",
            str(audit_path),
            "--report",
            str(report_path),
            "--ocr",
            "noop",
        ]
    )

    assert code == 0
    assert len(list(clean_dir.glob("*.dcm"))) == 1
    assert audit_path.exists()
    summary = BatchSummary.model_validate(json.loads(report_path.read_text(encoding="utf-8")))
    assert summary.total_files == 1
    assert summary.clean_count == 1
