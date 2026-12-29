"""Tests for Khối 3 FastAPI 15m-TTL backend and pynetdicom C-STORE handler."""

from __future__ import annotations

import io
from collections.abc import Sequence
from pathlib import Path

import numpy as np
import pytest
from pydicom import dcmwrite
from pydicom.dataset import Dataset, FileMetaDataset
from pydicom.uid import UID, ExplicitVRLittleEndian

from meddeid_vn.audit import JsonlAuditSink
from meddeid_vn.config import load_profile
from meddeid_vn.models import AuditRecord
from meddeid_vn.pixel import OcrDetection

TEST_KEY = b"0123456789abcdef0123456789abcdef"
PROFILE_PATH = Path("profiles/vn_strict_v1.yaml")


class _EmptyOcr:
    def detect(self, frame: object) -> list[OcrDetection]:
        return []


class _FailingAuditSink:
    def write_records(self, records: Sequence[AuditRecord]) -> None:
        raise OSError("audit sink unavailable")


def _make_dicom(modality: str = "CR") -> Dataset:
    meta = FileMetaDataset()
    meta.MediaStorageSOPClassUID = UID("1.2.840.10008.5.1.4.1.1.1")
    meta.MediaStorageSOPInstanceUID = UID("1.2.826.0.1.3680043.8.498.80001")
    meta.TransferSyntaxUID = ExplicitVRLittleEndian

    ds = Dataset()
    ds.file_meta = meta
    ds.Modality = modality
    ds.SOPClassUID = UID("1.2.840.10008.5.1.4.1.1.1")
    ds.SOPInstanceUID = UID("1.2.826.0.1.3680043.8.498.80001")
    ds.StudyInstanceUID = UID("1.2.826.0.1.3680043.8.498.80002")
    ds.SeriesInstanceUID = UID("1.2.826.0.1.3680043.8.498.80003")
    ds.PatientName = "NGUYEN VAN API SYNTH"
    ds.PatientID = "SYNTH-API-001"
    ds.AccessionNumber = "SYNTH-ACC-801"
    ds.StudyDate = "20240901"
    ds.Rows = 32
    ds.Columns = 32
    ds.BitsAllocated = 8
    ds.BitsStored = 8
    ds.HighBit = 7
    ds.PixelRepresentation = 0
    ds.PhotometricInterpretation = "MONOCHROME2"
    ds.SamplesPerPixel = 1
    ds.PixelData = np.full((32, 32), 160, dtype=np.uint8).tobytes()
    return ds


def _to_dcm_bytes(ds: Dataset) -> bytes:
    buf = io.BytesIO()
    dcmwrite(buf, ds, enforce_file_format=True)
    return buf.getvalue()


def test_api_health_includes_disclaimer_banner_and_ttl() -> None:
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    from fastapi.testclient import TestClient

    from api.app import create_app

    client = TestClient(create_app(profile_path=PROFILE_PATH, ttl_seconds=900))
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["ocr_engine_mode"] == "rapidocr"
    assert body["ttl_seconds"] == 900
    assert "Nghị định 13/2023/NĐ-CP" in body["banner"]


def test_api_deidentify_clean_download_and_ttl_eviction(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    from fastapi.testclient import TestClient

    from api.app import create_app

    monkeypatch.setenv("MEDDEID_K_PROJECT", TEST_KEY.decode("utf-8"))
    now = [100.0]
    client = TestClient(
        create_app(
            profile_path=PROFILE_PATH,
            ttl_seconds=900,
            clock=lambda: now[0],
            allow_noop_ocr=True,
        )
    )

    payload = _to_dcm_bytes(_make_dicom("CR"))
    resp = client.post(
        "/deidentify?ocr_mode=noop",
        files={"file": ("NGUYEN_VAN_PHI.dcm", payload, "application/dicom")},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "CLEAN"
    assert "NGUYEN_VAN_PHI" not in resp.text
    assert "NGUYEN VAN API SYNTH" not in resp.text
    assert "SYNTH-API-001" not in resp.text

    case_id = body["hashed_case_id"]
    dl = client.get(f"/cases/{case_id}/download")
    assert dl.status_code == 200
    assert len(dl.content) > 0

    # Advance clock past 15-minute TTL -> auto-deleted from memory.
    now[0] = 1001.0
    expired = client.get(f"/cases/{case_id}/download")
    assert expired.status_code == 404


def test_api_quarantine_list_and_manual_review(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    from fastapi.testclient import TestClient

    from api.app import create_app

    monkeypatch.setenv("MEDDEID_K_PROJECT", TEST_KEY.decode("utf-8"))
    client = TestClient(
        create_app(profile_path=PROFILE_PATH, ttl_seconds=900, allow_noop_ocr=True)
    )

    payload = _to_dcm_bytes(_make_dicom("CT"))
    resp = client.post(
        "/deidentify?ocr_mode=noop",
        files={"file": ("SYNTH_CT_UNSUPPORTED.dcm", payload, "application/dicom")},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "QUARANTINE"
    assert "UNSUPPORTED_MODALITY" in body["reasons"]

    case_id = body["hashed_case_id"]
    assert client.get(f"/cases/{case_id}/download").status_code == 404

    listing = client.get("/quarantine")
    assert listing.status_code == 200
    items = listing.json()["items"]
    assert any(item["hashed_case_id"] == case_id for item in items)
    assert "NGUYEN VAN API SYNTH" not in listing.text

    review = client.post(
        f"/quarantine/{case_id}/review",
        json={"decision": "reject", "reason_code": "manual_reject_3d"},
    )
    assert review.status_code == 200
    assert review.json()["status"] == "resolved"
    assert all(
        item["hashed_case_id"] != case_id for item in client.get("/quarantine").json()["items"]
    )


def test_cstore_handler_emits_hashed_clean_file_and_audits(tmp_path: Path) -> None:
    pytest.importorskip("pynetdicom")
    from listener.cstore_server import handle_cstore_dataset

    ds = _make_dicom("CR")
    out_dir = tmp_path / "clean"
    q_dir = tmp_path / "quarantine"
    audit_path = tmp_path / "audit.jsonl"

    status = handle_cstore_dataset(
        ds=ds,
        file_meta=ds.file_meta,
        output_dir=out_dir,
        quarantine_dir=q_dir,
        audit_sink=JsonlAuditSink(audit_path),
        key=TEST_KEY,
        profile=load_profile(PROFILE_PATH),
        ocr_engine=_EmptyOcr(),
    )

    assert status == 0x0000
    assert len(list(out_dir.glob("*.dcm"))) == 1
    assert audit_path.exists()
    raw_audit = audit_path.read_text(encoding="utf-8")
    assert "NGUYEN VAN API SYNTH" not in raw_audit


def test_cstore_handler_fail_closed_on_audit_failure(tmp_path: Path) -> None:
    pytest.importorskip("pynetdicom")
    from listener.cstore_server import handle_cstore_dataset

    ds = _make_dicom("CR")
    out_dir = tmp_path / "clean"
    q_dir = tmp_path / "quarantine"

    status = handle_cstore_dataset(
        ds=ds,
        file_meta=ds.file_meta,
        output_dir=out_dir,
        quarantine_dir=q_dir,
        audit_sink=_FailingAuditSink(),
        key=TEST_KEY,
        profile=load_profile(PROFILE_PATH),
        ocr_engine=_EmptyOcr(),
    )

    assert status == 0xC000
    assert not out_dir.exists() or list(out_dir.glob("*.dcm")) == []


def test_api_cors_synthetic_demo_previews_and_benchmark_risk(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import json

    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    from fastapi.testclient import TestClient

    from api.app import create_app

    bench_path = tmp_path / "latest_report.json"
    risk_path = tmp_path / "risk_verification.json"
    tcia_path = tmp_path / "tcia_2d_e2e.json"
    bench_path.write_text(json.dumps({"seed": 42, "metadata": []}), encoding="utf-8")
    risk_path.write_text(json.dumps({"liver_us_107_e2e": []}), encoding="utf-8")
    tcia_path.write_text(json.dumps({"files_evaluated": 72}), encoding="utf-8")

    monkeypatch.setenv("MEDDEID_K_PROJECT", TEST_KEY.decode("utf-8"))
    client = TestClient(
        create_app(
            profile_path=PROFILE_PATH,
            ttl_seconds=900,
            benchmark_json_path=bench_path,
            risk_json_path=risk_path,
            tcia_2d_json_path=tcia_path,
            allow_noop_ocr=True,
        )
    )

    health = client.get("/health", headers={"Origin": "http://localhost:5173"})
    assert health.status_code == 200
    assert health.headers.get("access-control-allow-origin") == "http://localhost:5173"

    demo = client.post("/demo/synthetic?ocr_mode=noop")
    assert demo.status_code == 200
    body = demo.json()
    assert body["status"] == "CLEAN"
    assert body["has_preview"] is True
    assert body["diff_summary"]["private_tags_dropped"] == 2
    assert "TRẦN THỊ BÌNH" not in demo.text

    case_id = body["hashed_case_id"]
    before = client.get(f"/cases/{case_id}/preview/before")
    after = client.get(f"/cases/{case_id}/preview/after")
    assert before.status_code == 200 and before.headers["content-type"] == "image/png"
    assert after.status_code == 200 and after.headers["content-type"] == "image/png"
    assert before.content.startswith(b"\x89PNG")
    assert after.content.startswith(b"\x89PNG")

    bench = client.get("/benchmark/latest")
    assert bench.status_code == 200
    bench_body = bench.json()
    assert bench_body["executed"] is True
    assert bench_body["risk_verification"] == {"liver_us_107_e2e": []}
    assert bench_body["tcia_2d_e2e"] == {"files_evaluated": 72}


def test_api_hybrid_onnx_missing_model_fails_closed_to_quarantine(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    from fastapi.testclient import TestClient

    from api.app import create_app

    monkeypatch.setenv("MEDDEID_K_PROJECT", TEST_KEY.decode("utf-8"))
    monkeypatch.delenv("MEDDEID_ONNX_MODEL_PATH", raising=False)
    client = TestClient(create_app(profile_path=PROFILE_PATH, ttl_seconds=900))

    resp = client.post("/demo/synthetic?ocr_mode=hybrid_onnx")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "QUARANTINE"
    assert "PIXEL_DECODE_OR_OCR_ERROR" in body["reasons"]


def test_api_blocks_noop_by_default_and_honors_env_ocr_mode(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    from fastapi.testclient import TestClient

    from api.app import create_app

    monkeypatch.setenv("MEDDEID_K_PROJECT", TEST_KEY.decode("utf-8"))
    monkeypatch.delenv("MEDDEID_ALLOW_NOOP_OCR", raising=False)
    monkeypatch.delenv("MEDDEID_ONNX_MODEL_PATH", raising=False)
    client = TestClient(create_app(profile_path=PROFILE_PATH, ttl_seconds=900))

    assert client.post("/demo/synthetic?ocr_mode=noop").status_code == 400
    assert (
        client.post(
            "/deidentify?ocr_mode=noop",
            files={"file": ("synth.dcm", _to_dcm_bytes(_make_dicom("CR")), "application/dicom")},
        ).status_code
        == 400
    )

    # Env mode hybrid_onnx without model must be honored (not overridden by rapidocr default).
    monkeypatch.setenv("MEDDEID_OCR_MODE", "hybrid_onnx")
    assert client.get("/health").json()["ocr_engine_mode"] == "hybrid_onnx_misconfigured"

    # Corrupt existing ONNX file must also report misconfigured on /health.
    corrupt_onnx = tmp_path / "corrupt.onnx"
    corrupt_onnx.write_bytes(b"corrupt-protobuf-bytes")
    monkeypatch.setenv("MEDDEID_ONNX_MODEL_PATH", str(corrupt_onnx))
    assert client.get("/health").json()["ocr_engine_mode"] == "hybrid_onnx_misconfigured"

    # auto mode with corrupt existing ONNX must fail health readiness too.
    monkeypatch.setenv("MEDDEID_OCR_MODE", "auto")
    assert client.get("/health").json()["ocr_engine_mode"] == "hybrid_onnx_misconfigured"

    # Invalid MEDDEID_ONNX_CONF_THRESHOLD must report misconfigured across all valid modes.
    monkeypatch.delenv("MEDDEID_ONNX_MODEL_PATH", raising=False)
    for bad_conf in ("invalid", "1.5"):
        monkeypatch.setenv("MEDDEID_ONNX_CONF_THRESHOLD", bad_conf)
        for mode in ("rapidocr", "auto", "hybrid_onnx"):
            monkeypatch.setenv("MEDDEID_OCR_MODE", mode)
            assert client.get("/health").json()["ocr_engine_mode"] == "hybrid_onnx_misconfigured"
    monkeypatch.delenv("MEDDEID_ONNX_CONF_THRESHOLD", raising=False)
    monkeypatch.setenv("MEDDEID_OCR_MODE", "hybrid_onnx")
    monkeypatch.setenv("MEDDEID_ONNX_MODEL_PATH", str(corrupt_onnx))

    env_resp = client.post("/demo/synthetic")
    assert env_resp.status_code == 200
    assert env_resp.json()["status"] == "QUARANTINE"
    assert "PIXEL_DECODE_OR_OCR_ERROR" in env_resp.json()["reasons"]


def test_api_ocr_config_errors_use_distinct_case_ids_and_reject_free_text_reason(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    from fastapi.testclient import TestClient

    from api.app import create_app

    monkeypatch.setenv("MEDDEID_K_PROJECT", TEST_KEY.decode("utf-8"))
    monkeypatch.delenv("MEDDEID_ONNX_MODEL_PATH", raising=False)
    client = TestClient(create_app(profile_path=PROFILE_PATH, ttl_seconds=900))

    ds1 = _make_dicom("CR")
    ds1.SOPInstanceUID = UID("1.2.826.0.1.3680043.8.498.81001")
    ds2 = _make_dicom("CR")
    ds2.SOPInstanceUID = UID("1.2.826.0.1.3680043.8.498.81002")

    r1 = client.post(
        "/deidentify?ocr_mode=hybrid_onnx",
        files={"file": ("a.dcm", _to_dcm_bytes(ds1), "application/dicom")},
    ).json()
    r2 = client.post(
        "/deidentify?ocr_mode=hybrid_onnx",
        files={"file": ("b.dcm", _to_dcm_bytes(ds2), "application/dicom")},
    ).json()
    assert r1["hashed_case_id"] != r2["hashed_case_id"]
    q_ids = {item["hashed_case_id"] for item in client.get("/quarantine").json()["items"]}
    assert {r1["hashed_case_id"], r2["hashed_case_id"]}.issubset(q_ids)

    bad_review = client.post(
        f"/quarantine/{r1['hashed_case_id']}/review",
        json={"decision": "reject", "reason_code": "Patient Nguyen Van A"},
    )
    assert bad_review.status_code == 422

    # Empty SOPInstanceUID values must still produce distinct quarantine entries.
    e1 = _make_dicom("CR")
    e1.SOPInstanceUID = ""
    e2 = _make_dicom("CR")
    e2.SOPInstanceUID = ""
    er1 = client.post(
        "/deidentify?ocr_mode=hybrid_onnx",
        files={"file": ("e1.dcm", _to_dcm_bytes(e1), "application/dicom")},
    ).json()
    er2 = client.post(
        "/deidentify?ocr_mode=hybrid_onnx",
        files={"file": ("e2.dcm", _to_dcm_bytes(e2), "application/dicom")},
    ).json()
    assert er1["hashed_case_id"] != er2["hashed_case_id"]
    q_ids_after = {item["hashed_case_id"] for item in client.get("/quarantine").json()["items"]}
    assert {er1["hashed_case_id"], er2["hashed_case_id"]}.issubset(q_ids_after)
