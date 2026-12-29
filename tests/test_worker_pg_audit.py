"""Tests for PostgresAuditSink, env sink factory, and Celery worker tasks."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from pydicom import dcmwrite
from pydicom.dataset import Dataset, FileMetaDataset
from pydicom.uid import UID, ExplicitVRLittleEndian

from meddeid_vn.audit import (
    AUDIT_TABLE_DDL,
    AuditWriteError,
    JsonlAuditSink,
    PostgresAuditSink,
    build_audit_sink_from_env,
    process_dicom_file,
)
from meddeid_vn.config import load_profile
from meddeid_vn.models import AuditRecord, PipelineStatus, QuarantineReason
from meddeid_vn.pixel import OcrDetection
from worker.tasks import celery_app, deidentify_file_task, execute_deid_job

TEST_KEY = b"unit-test-synthetic-key-00000001"
TEST_KEY_STR = TEST_KEY.decode("ascii")
PROFILE_PATH = Path("profiles/vn_strict_v1.yaml")


class _NoOpOcr:
    def detect(self, frame: Any) -> list[OcrDetection]:
        return []


class _FakeCursor:
    def __init__(self, should_fail: bool = False) -> None:
        self.executed: list[tuple[str, tuple[Any, ...] | None]] = []
        self._should_fail = should_fail

    def __enter__(self) -> _FakeCursor:
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def execute(self, sql: str, params: tuple[Any, ...] | None = None) -> None:
        if self._should_fail:
            raise RuntimeError("secret-dsn-password-leak-check")
        self.executed.append((sql, params))


class _FakeConnection:
    def __init__(self, should_fail: bool = False) -> None:
        self.cursor_obj = _FakeCursor(should_fail=should_fail)
        self.committed = False

    def __enter__(self) -> _FakeConnection:
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def cursor(self) -> _FakeCursor:
        return self.cursor_obj

    def commit(self) -> None:
        self.committed = True


def _make_synthetic_cr_dicom(path: Path) -> Path:
    meta = FileMetaDataset()
    meta.MediaStorageSOPClassUID = UID("1.2.840.10008.5.1.4.1.1.1")
    meta.MediaStorageSOPInstanceUID = UID("1.2.826.0.1.3680043.8.498.70001")
    meta.TransferSyntaxUID = ExplicitVRLittleEndian

    ds = Dataset()
    ds.file_meta = meta
    ds.Modality = "CR"
    ds.SOPClassUID = UID("1.2.840.10008.5.1.4.1.1.1")
    ds.SOPInstanceUID = meta.MediaStorageSOPInstanceUID
    ds.StudyInstanceUID = UID("1.2.826.0.1.3680043.8.498.70002")
    ds.SeriesInstanceUID = UID("1.2.826.0.1.3680043.8.498.70003")
    ds.PatientName = "NGUYEN^SYNTHETIC_PHI"
    ds.PatientID = "SYNTH-WORKER-001"
    ds.AccessionNumber = "ACC-WORKER-01"
    ds.StudyDate = "20240601"
    ds.Rows = 32
    ds.Columns = 32
    ds.BitsAllocated = 8
    ds.BitsStored = 8
    ds.HighBit = 7
    ds.PixelRepresentation = 0
    ds.PhotometricInterpretation = "MONOCHROME2"
    ds.SamplesPerPixel = 1
    ds.PixelData = np.zeros((32, 32), dtype=np.uint8).tobytes()
    dcmwrite(path, ds, enforce_file_format=True)
    return path


def test_postgres_audit_sink_writes_ddl_and_phi_free_columns() -> None:
    fake_conn = _FakeConnection()
    sink = PostgresAuditSink(
        dsn="postgresql://user:supersecret@localhost:5432/meddeid",
        connection_factory=lambda _dsn: fake_conn,
    )
    records = [
        AuditRecord(
            action="metadata_whitelist",
            tag_category="metadata",
            hashed_case_id="case_abc123",
            outcome=PipelineStatus.CLEAN,
            quarantine_reason=None,
            profile_version="vn_strict_v1@1.0.0",
        ),
        AuditRecord(
            action="pixel_redaction",
            tag_category="pixel_burn_in",
            hashed_case_id="case_abc123",
            outcome=PipelineStatus.QUARANTINE,
            quarantine_reason=QuarantineReason.RESIDUAL_TEXT_SECOND_PASS,
            profile_version="vn_strict_v1@1.0.0",
        ),
    ]

    sink.write_records(records)

    assert fake_conn.committed is True
    assert fake_conn.cursor_obj.executed[0][0] == AUDIT_TABLE_DDL
    assert len(fake_conn.cursor_obj.executed) == 3

    first_params = fake_conn.cursor_obj.executed[1][1]
    second_params = fake_conn.cursor_obj.executed[2][1]
    assert first_params is not None and len(first_params) == 7
    assert first_params[1:] == (
        "metadata_whitelist",
        "metadata",
        "case_abc123",
        "CLEAN",
        None,
        "vn_strict_v1@1.0.0",
    )
    assert second_params is not None and second_params[5] == "RESIDUAL_TEXT_SECOND_PASS"
    serialized = repr(fake_conn.cursor_obj.executed)
    assert "NGUYEN" not in serialized
    assert "supersecret" not in serialized


def test_postgres_audit_sink_failure_redacts_dsn_and_fails_closed(tmp_path: Path) -> None:
    secret_dsn = "postgresql://meddeid:very-secret-pw@db:5432/meddeid"
    sink = PostgresAuditSink(
        dsn=secret_dsn,
        connection_factory=lambda _dsn: _FakeConnection(should_fail=True),
    )

    with pytest.raises(AuditWriteError) as exc_info:
        sink.write_records(
            [
                AuditRecord(
                    action="ingest",
                    tag_category="metadata",
                    hashed_case_id="case_xyz",
                    outcome=PipelineStatus.CLEAN,
                    profile_version="vn_strict_v1@1.0.0",
                )
            ]
        )
    assert "very-secret-pw" not in str(exc_info.value)
    assert "secret-dsn-password-leak-check" not in str(exc_info.value)

    src = _make_synthetic_cr_dicom(tmp_path / "input.dcm")
    out_dir = tmp_path / "clean"
    q_dir = tmp_path / "quarantine"
    result = process_dicom_file(
        input_path=src,
        output_dir=out_dir,
        quarantine_dir=q_dir,
        audit_sink=sink,
        key=TEST_KEY,
        profile=load_profile(PROFILE_PATH),
        ocr_engine=_NoOpOcr(),
    )
    assert result.status is PipelineStatus.QUARANTINE
    assert QuarantineReason.AUDIT_WRITE_FAILED in result.reasons
    assert not out_dir.exists() or list(out_dir.glob("*.dcm")) == []
    manifests = list(q_dir.glob("*.quarantine.json"))
    assert len(manifests) == 1
    assert "AUDIT_WRITE_FAILED" in manifests[0].read_text(encoding="utf-8")


def test_build_audit_sink_from_env_selects_postgres_or_jsonl(tmp_path: Path) -> None:
    fallback = tmp_path / "audit.jsonl"
    pg_sink = build_audit_sink_from_env(
        fallback,
        env={"MEDDEID_DATABASE_URL": "postgresql://u:p@localhost:5432/db"},
    )
    jsonl_sink = build_audit_sink_from_env(fallback, env={})
    assert isinstance(pg_sink, PostgresAuditSink)
    assert isinstance(jsonl_sink, JsonlAuditSink)


def test_celery_task_eager_clean_emits_hashed_dcm_and_phi_free_audit(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    src = _make_synthetic_cr_dicom(tmp_path / "synth_phi_name.dcm")
    out_dir = tmp_path / "clean"
    q_dir = tmp_path / "quarantine"
    audit_path = tmp_path / "audit.jsonl"

    monkeypatch.setenv("MEDDEID_K_PROJECT", TEST_KEY_STR)
    monkeypatch.delenv("MEDDEID_DATABASE_URL", raising=False)
    monkeypatch.setitem(celery_app.conf, "task_always_eager", True)
    monkeypatch.setitem(celery_app.conf, "task_eager_propagates", True)

    async_res = deidentify_file_task.delay(
        input_path=str(src),
        output_dir=str(out_dir),
        quarantine_dir=str(q_dir),
        profile_path=str(PROFILE_PATH),
        audit_log_path=str(audit_path),
        ocr_mode="noop",
    )
    payload = async_res.get()

    assert payload["status"] == "CLEAN"
    assert payload["reasons"] == []
    hashed_id = str(payload["hashed_case_id"])
    assert "NGUYEN" not in json.dumps(payload)
    assert "SYNTH-WORKER-001" not in json.dumps(payload)
    assert (out_dir / f"{hashed_id}.dcm").exists()
    assert audit_path.exists()
    audit_text = audit_path.read_text(encoding="utf-8")
    assert "NGUYEN" not in audit_text
    assert "SYNTH-WORKER-001" not in audit_text


def test_celery_task_eager_fails_closed_on_missing_key_and_corrupt_input(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    src = _make_synthetic_cr_dicom(tmp_path / "valid.dcm")
    bad = tmp_path / "corrupt.dcm"
    bad.write_bytes(b"NOT_A_DICOM_FILE")
    out_dir = tmp_path / "clean"
    q_dir = tmp_path / "quarantine"
    audit_path = tmp_path / "audit.jsonl"

    monkeypatch.delenv("MEDDEID_K_PROJECT", raising=False)
    monkeypatch.delenv("MEDDEID_DATABASE_URL", raising=False)
    monkeypatch.setitem(celery_app.conf, "task_always_eager", True)
    monkeypatch.setitem(celery_app.conf, "task_eager_propagates", True)

    missing_key_res = deidentify_file_task.delay(
        input_path=str(src),
        output_dir=str(out_dir),
        quarantine_dir=str(q_dir),
        profile_path=str(PROFILE_PATH),
        audit_log_path=str(audit_path),
        ocr_mode="noop",
    ).get()
    assert missing_key_res["status"] == "QUARANTINE"
    assert "MISSING_OR_INVALID_KEY" in missing_key_res["reasons"]

    monkeypatch.setenv("MEDDEID_K_PROJECT", TEST_KEY_STR)
    corrupt_res = deidentify_file_task.delay(
        input_path=str(bad),
        output_dir=str(out_dir),
        quarantine_dir=str(q_dir),
        profile_path=str(PROFILE_PATH),
        audit_log_path=str(audit_path),
        ocr_mode="noop",
    ).get()
    assert corrupt_res["status"] == "QUARANTINE"
    assert "CORRUPT_INPUT" in corrupt_res["reasons"]
    assert not out_dir.exists() or list(out_dir.glob("*.dcm")) == []


def test_execute_deid_job_missing_onnx_quarantines_and_audits(tmp_path: Path) -> None:
    src = _make_synthetic_cr_dicom(tmp_path / "valid_onnx.dcm")
    out_dir = tmp_path / "clean"
    q_dir = tmp_path / "quarantine"
    audit_path = tmp_path / "audit.jsonl"

    res = execute_deid_job(
        input_path=str(src),
        output_dir=str(out_dir),
        quarantine_dir=str(q_dir),
        profile_path=str(PROFILE_PATH),
        audit_log_path=str(audit_path),
        ocr_mode="hybrid_onnx",
        env={"MEDDEID_K_PROJECT": TEST_KEY_STR},
    )
    assert res["status"] == "QUARANTINE"
    reasons = res["reasons"]
    assert isinstance(reasons, list)
    assert "PIXEL_DECODE_OR_OCR_ERROR" in reasons
    assert audit_path.exists()
    assert list(q_dir.glob("*.json"))
    assert not out_dir.exists() or list(out_dir.glob("*.dcm")) == []


def test_execute_deid_job_preserves_legacy_positional_signature(tmp_path: Path) -> None:
    src = _make_synthetic_cr_dicom(tmp_path / "legacy_pos.dcm")
    out_dir = tmp_path / "clean"
    q_dir = tmp_path / "quarantine"
    audit_path = tmp_path / "audit.jsonl"

    res = execute_deid_job(
        str(src),
        str(out_dir),
        str(q_dir),
        str(PROFILE_PATH),
        str(audit_path),
        "noop",
        True,
        False,
        {"MEDDEID_K_PROJECT": TEST_KEY_STR},
    )
    assert res["status"] == "CLEAN"
    assert (out_dir / f"{res['hashed_case_id']}.dcm").exists()


def test_execute_deid_job_auto_routes_us_to_rapidocr(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from pydicom import dcmread, dcmwrite

    src = _make_synthetic_cr_dicom(tmp_path / "us_auto.dcm")
    ds = dcmread(src)
    ds.Modality = "US"
    dcmwrite(src, ds, enforce_file_format=True)

    dummy_onnx = tmp_path / "detector.onnx"
    dummy_onnx.write_bytes(b"corrupt-should-not-load-for-us")

    from meddeid_vn.pixel import build_ocr_engine_from_env as real_builder

    seen_modalities: list[str | None] = []

    def _spy_builder(*args: Any, **kwargs: Any) -> Any:
        seen_modalities.append(kwargs.get("modality"))
        return real_builder(*args, **kwargs)

    monkeypatch.setattr("worker.tasks.build_ocr_engine_from_env", _spy_builder)
    res = execute_deid_job(
        input_path=str(src),
        output_dir=str(tmp_path / "clean"),
        quarantine_dir=str(tmp_path / "q"),
        profile_path=str(PROFILE_PATH),
        audit_log_path=str(tmp_path / "audit.jsonl"),
        ocr_mode=None,
        onnx_model_path=str(dummy_onnx),
        env={"MEDDEID_K_PROJECT": TEST_KEY_STR, "MEDDEID_OCR_MODE": "auto"},
    )
    assert seen_modalities == ["US"]
    assert res["status"] in {"CLEAN", "QUARANTINE"}
    reasons = res["reasons"]
    assert isinstance(reasons, list)
    assert "PIXEL_DECODE_OR_OCR_ERROR" not in reasons
