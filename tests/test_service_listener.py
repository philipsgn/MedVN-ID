"""Tests for Khối 3 FastAPI 15m-TTL backend and pynetdicom C-STORE handler."""

from __future__ import annotations

import io
from collections.abc import Sequence
from pathlib import Path

import numpy as np
import pytest
from pydicom import dcmread, dcmwrite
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
    assert "ocr_engine_mode" not in body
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
    monkeypatch.setenv("MEDDEID_OCR_MODE", "noop")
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
        "/deidentify",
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
    monkeypatch.setenv("MEDDEID_OCR_MODE", "noop")
    client = TestClient(
        create_app(profile_path=PROFILE_PATH, ttl_seconds=900, allow_noop_ocr=True)
    )

    payload = _to_dcm_bytes(_make_dicom("CT"))
    resp = client.post(
        "/deidentify",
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
    monkeypatch.setenv("MEDDEID_OCR_MODE", "noop")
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

    demo = client.post("/demo/synthetic")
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
    monkeypatch.setenv("MEDDEID_OCR_MODE", "hybrid_onnx")
    monkeypatch.delenv("MEDDEID_ONNX_MODEL_PATH", raising=False)
    client = TestClient(create_app(profile_path=PROFILE_PATH, ttl_seconds=900))

    resp = client.post("/demo/synthetic")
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

    # Client-supplied ocr_mode overrides are rejected on every public endpoint.
    cr_bytes = _to_dcm_bytes(_make_dicom("CR"))
    for override in ("noop", "rapidocr", "hybrid_onnx"):
        assert client.post(f"/demo/synthetic?ocr_mode={override}").status_code == 400
        assert (
            client.post(
                f"/deidentify?ocr_mode={override}",
                files={"file": ("synth.dcm", cr_bytes, "application/dicom")},
            ).status_code
            == 400
        )
        assert (
            client.post(
                f"/deidentify/batch?ocr_mode={override}",
                files=[("files", ("synth.dcm", cr_bytes, "application/dicom"))],
            ).status_code
            == 400
        )
    assert client.post("/demo/synthetic?OCR_MODE=rapidocr").status_code == 400
    for field_name, field_val in (("ocr_mode", "noop"), ("OCR_MODE", "rapidocr")):
        r_single_form = client.post(
            "/deidentify",
            files={"file": ("synth.dcm", cr_bytes, "application/dicom")},
            data={field_name: field_val},
        )
        assert r_single_form.status_code == 400
        assert "server-side" in r_single_form.json()["detail"]

        r_batch_form = client.post(
            "/deidentify/batch",
            files=[("files", ("synth.dcm", cr_bytes, "application/dicom"))],
            data={field_name: field_val},
        )
        assert r_batch_form.status_code == 400
        assert "server-side" in r_batch_form.json()["detail"]

    # Unauthorized server-side noop must report degraded without leaking engine names.
    monkeypatch.setenv("MEDDEID_OCR_MODE", "noop")
    h_noop = client.get("/health").json()
    assert h_noop["status"] == "degraded"
    assert "ocr_engine_mode" not in h_noop
    assert client.post("/demo/synthetic").status_code == 400

    # Env mode hybrid_onnx without model must report degraded (not overridden by rapidocr default).
    monkeypatch.setenv("MEDDEID_OCR_MODE", "hybrid_onnx")
    h_miss = client.get("/health").json()
    assert h_miss["status"] == "degraded"
    assert "ocr_engine_mode" not in h_miss

    # Corrupt existing ONNX file must also report degraded on /health.
    corrupt_onnx = tmp_path / "corrupt.onnx"
    corrupt_onnx.write_bytes(b"corrupt-protobuf-bytes")
    monkeypatch.setenv("MEDDEID_ONNX_MODEL_PATH", str(corrupt_onnx))
    assert client.get("/health").json()["status"] == "degraded"

    # auto mode with corrupt existing ONNX must fail health readiness too.
    monkeypatch.setenv("MEDDEID_OCR_MODE", "auto")
    assert client.get("/health").json()["status"] == "degraded"

    # Invalid MEDDEID_ONNX_CONF_THRESHOLD must report degraded across all valid modes.
    monkeypatch.delenv("MEDDEID_ONNX_MODEL_PATH", raising=False)
    for bad_conf in ("invalid", "1.5"):
        monkeypatch.setenv("MEDDEID_ONNX_CONF_THRESHOLD", bad_conf)
        for mode in ("rapidocr", "auto", "hybrid_onnx"):
            monkeypatch.setenv("MEDDEID_OCR_MODE", mode)
            assert client.get("/health").json()["status"] == "degraded"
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
    monkeypatch.setenv("MEDDEID_OCR_MODE", "hybrid_onnx")
    monkeypatch.delenv("MEDDEID_ONNX_MODEL_PATH", raising=False)
    client = TestClient(create_app(profile_path=PROFILE_PATH, ttl_seconds=900))

    ds1 = _make_dicom("CR")
    ds1.SOPInstanceUID = UID("1.2.826.0.1.3680043.8.498.81001")
    ds2 = _make_dicom("CR")
    ds2.SOPInstanceUID = UID("1.2.826.0.1.3680043.8.498.81002")

    r1 = client.post(
        "/deidentify",
        files={"file": ("a.dcm", _to_dcm_bytes(ds1), "application/dicom")},
    ).json()
    r2 = client.post(
        "/deidentify",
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
        "/deidentify",
        files={"file": ("e1.dcm", _to_dcm_bytes(e1), "application/dicom")},
    ).json()
    er2 = client.post(
        "/deidentify",
        files={"file": ("e2.dcm", _to_dcm_bytes(e2), "application/dicom")},
    ).json()
    assert er1["hashed_case_id"] != er2["hashed_case_id"]
    q_ids_after = {item["hashed_case_id"] for item in client.get("/quarantine").json()["items"]}
    assert {er1["hashed_case_id"], er2["hashed_case_id"]}.issubset(q_ids_after)


def test_api_same_patient_distinct_sop_uids_do_not_collide(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    from fastapi.testclient import TestClient

    from api.app import create_app

    monkeypatch.setenv("MEDDEID_K_PROJECT", TEST_KEY.decode("utf-8"))
    monkeypatch.setenv("MEDDEID_OCR_MODE", "noop")
    client = TestClient(create_app(profile_path=PROFILE_PATH, allow_noop_ocr=True))

    ds1 = _make_dicom("CR")
    ds1.PatientID = "SAME-PAT-001"
    ds1.SOPInstanceUID = UID("1.2.826.0.1.3680043.8.498.82001")
    ds2 = _make_dicom("CR")
    ds2.PatientID = "SAME-PAT-001"
    ds2.SOPInstanceUID = UID("1.2.826.0.1.3680043.8.498.82002")

    b1 = client.post(
        "/deidentify",
        files={"file": ("i1.dcm", _to_dcm_bytes(ds1), "application/dicom")},
    ).json()
    b2 = client.post(
        "/deidentify",
        files={"file": ("i2.dcm", _to_dcm_bytes(ds2), "application/dicom")},
    ).json()
    assert b1["status"] == "CLEAN" and b2["status"] == "CLEAN"
    assert b1["hashed_case_id"] != b2["hashed_case_id"]
    assert client.get(f"/cases/{b1['hashed_case_id']}/download").status_code == 200
    assert client.get(f"/cases/{b2['hashed_case_id']}/download").status_code == 200
    assert (
        b1["diff_summary"]["pseudonymized_patient_id"]
        == b2["diff_summary"]["pseudonymized_patient_id"]
    )


def test_api_upload_size_limit_lru_bounds_metrics_and_listener_router(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    from fastapi.testclient import TestClient

    from api.app import InMemoryCaseStore, create_app
    from listener.cstore_server import resolve_listener_ocr_engine
    from meddeid_vn.models import PipelineStatus, QuarantineReason
    from meddeid_vn.pixel import HybridBurnInOcrEngine, OcrEngineConfigError, RapidOcrAdapter
    from meddeid_vn.quarantine import evaluate_quarantine_gate

    monkeypatch.setenv("MEDDEID_K_PROJECT", TEST_KEY.decode("utf-8"))

    # 1. Store LRU eviction (max_entries + max_total_bytes).
    profile = load_profile(PROFILE_PATH)
    now = [0.0]
    lru_store = InMemoryCaseStore(
        ttl_seconds=900,
        clock=lambda: now[0],
        max_entries=2,
        max_total_bytes=1024,
    )
    lru_store.put_clean("c1", b"a" * 300, [])
    lru_store.put_clean("c2", b"b" * 300, [])
    # Touch c1 so c2 becomes oldest LRU.
    assert lru_store.get_clean("c1") is not None
    lru_store.put_clean("c3", b"c" * 300, [])
    assert lru_store.get_clean("c2") is None
    assert lru_store.get_clean("c1") is not None
    assert lru_store.get_clean("c3") is not None
    # Inserting a large payload evicts oldest until <= max_total_bytes.
    lru_store.put_clean("c4", b"d" * 800, [])
    assert lru_store.stats()["bytes"] <= 1024
    assert lru_store.get_clean("c4") is not None
    lru_store.put_quarantine(
        evaluate_quarantine_gate("q1", profile, [QuarantineReason.CORRUPT_INPUT]),
        [],
    )
    assert lru_store.stats()["entries"] <= 2

    # 2. HTTP 413 oversized upload, decoded pixel bound, and PHI-free /metrics.
    monkeypatch.setenv("MEDDEID_OCR_MODE", "noop")
    client = TestClient(
        create_app(
            profile_path=PROFILE_PATH,
            allow_noop_ocr=True,
            max_upload_bytes=2048,
            max_decoded_pixels=64 * 64,
            max_decoded_frames=4,
        )
    )
    too_big = client.post(
        "/deidentify",
        files={"file": ("secret_patient_name.dcm", b"x" * 3072, "application/dicom")},
    )
    assert too_big.status_code == 413

    ds_ok = _make_dicom("CR")
    ds_ok.SOPInstanceUID = UID("1.2.826.0.1.3680043.8.498.83001")
    ok_bytes = _to_dcm_bytes(ds_ok)
    assert len(ok_bytes) <= 2048
    r_ok = client.post(
        "/deidentify",
        files={"file": ("alice_nguyen_secret.dcm", ok_bytes, "application/dicom")},
    )
    assert r_ok.status_code == 200
    assert r_ok.json()["status"] == PipelineStatus.CLEAN.value

    ds_huge_meta = _make_dicom("CR")
    ds_huge_meta.SOPInstanceUID = UID("1.2.826.0.1.3680043.8.498.83002")
    ds_huge_meta.Rows = 4096
    ds_huge_meta.Columns = 4096
    r_huge = client.post(
        "/deidentify",
        files={"file": ("huge.dcm", _to_dcm_bytes(ds_huge_meta), "application/dicom")},
    )
    assert r_huge.status_code == 200
    assert r_huge.json()["status"] == PipelineStatus.QUARANTINE.value
    assert "PIXEL_DECODE_OR_OCR_ERROR" in r_huge.json()["reasons"]

    m = client.get("/metrics")
    assert m.status_code == 200
    metrics_json = m.json()
    assert "by_ocr_mode" not in metrics_json
    assert metrics_json["total_processed"] >= 2
    assert metrics_json["by_status"]["CLEAN"] == 1
    assert metrics_json["by_status"]["QUARANTINE"] == 1
    assert metrics_json["by_modality"]["CR"] == 2
    assert "p50" in metrics_json["latency_ms"] and "p95" in metrics_json["latency_ms"]
    raw_metrics = m.text
    assert "alice_nguyen_secret" not in raw_metrics
    assert r_ok.json()["hashed_case_id"] not in raw_metrics

    # 3. C-STORE listener OCR router forbids noop and routes US -> rapidocr in auto.
    with pytest.raises(OcrEngineConfigError, match="noop"):
        resolve_listener_ocr_engine(modality="CR", env={"MEDDEID_OCR_MODE": "noop"})

    dummy_onnx = tmp_path / "model.onnx"
    dummy_onnx.write_bytes(b"placeholder")

    class _StubDetector:
        def __init__(self, model_path: str | Path, conf_threshold: float = 0.75) -> None:
            pass

        def detect(self, frame: object) -> list[object]:
            return []

    monkeypatch.setattr("meddeid_vn.pixel.OnnxBurnInDetector", _StubDetector)
    eng_us, mode_us = resolve_listener_ocr_engine(
        modality="US",
        env={"MEDDEID_OCR_MODE": "auto", "MEDDEID_ONNX_MODEL_PATH": str(dummy_onnx)},
    )
    assert mode_us == "rapidocr" and isinstance(eng_us, RapidOcrAdapter)
    eng_cr, mode_cr = resolve_listener_ocr_engine(
        modality="CR",
        env={"MEDDEID_OCR_MODE": "auto", "MEDDEID_ONNX_MODEL_PATH": str(dummy_onnx)},
    )
    assert mode_cr == "hybrid_onnx" and isinstance(eng_cr, HybridBurnInOcrEngine)


def test_api_bug005_regressions_opacity_timeout_bounds_capacity_and_reaper(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import time

    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    from fastapi.testclient import TestClient

    from api.app import InMemoryCaseStore, StoreCapacityError, create_app
    from meddeid_vn.models import AuditRecord, PipelineStatus, QuarantineReason
    from meddeid_vn.quarantine import evaluate_quarantine_gate

    monkeypatch.setenv("MEDDEID_K_PROJECT", TEST_KEY.decode("utf-8"))

    # 1. Auto mode with missing configured ONNX path must report degraded on /health.
    monkeypatch.setenv("MEDDEID_OCR_MODE", "auto")
    monkeypatch.setenv("MEDDEID_ONNX_MODEL_PATH", str(tmp_path / "missing.onnx"))
    c_cfg = TestClient(create_app(profile_path=PROFILE_PATH, allow_noop_ocr=True))
    assert c_cfg.get("/health").json()["status"] == "degraded"
    assert "ocr_engine_mode" not in c_cfg.get("/health").json()
    monkeypatch.setenv("MEDDEID_OCR_MODE", "noop")
    monkeypatch.delenv("MEDDEID_ONNX_MODEL_PATH", raising=False)

    # 2. Repeated exact SOPInstanceUID produces distinct opaque retrieval IDs & same study group.
    client = TestClient(create_app(profile_path=PROFILE_PATH, allow_noop_ocr=True))
    ds_dup = _make_dicom("CR")
    ds_dup.SOPInstanceUID = UID("1.2.826.0.1.3680043.8.498.84001")
    ds_dup.StudyInstanceUID = UID("1.2.826.0.1.3680043.8.498.84000")
    dup_bytes = _to_dcm_bytes(ds_dup)
    r1 = client.post(
        "/deidentify",
        files={"file": ("d1.dcm", dup_bytes, "application/dicom")},
    ).json()
    r2 = client.post(
        "/deidentify",
        files={"file": ("d2.dcm", dup_bytes, "application/dicom")},
    ).json()
    assert r1["hashed_case_id"] != r2["hashed_case_id"]
    assert r1["study_group_id"] == r2["study_group_id"]
    assert client.get(f"/cases/{r1['hashed_case_id']}/download").status_code == 200
    assert client.get(f"/cases/{r2['hashed_case_id']}/download").status_code == 200

    # 3. Empty NumberOfFrames must NOT trigger HTTP 500.
    ds_empty_nf = _make_dicom("CR")
    ds_empty_nf.SOPInstanceUID = UID("1.2.826.0.1.3680043.8.498.84002")
    ds_empty_nf.NumberOfFrames = ""
    r_nf = client.post(
        "/deidentify",
        files={"file": ("nf.dcm", _to_dcm_bytes(ds_empty_nf), "application/dicom")},
    )
    assert r_nf.status_code == 200

    # 4. Spoofed frame count (header says 1, array has 2 frames) beats header bounds check.
    ds_mf = _make_dicom("CR")
    ds_mf.SOPInstanceUID = UID("1.2.826.0.1.3680043.8.498.84003")
    mf_arr = np.full((2, 32, 32), 160, dtype=np.uint8)
    ds_mf.Rows = 32
    ds_mf.Columns = 32
    ds_mf.PixelData = mf_arr.tobytes()
    ds_mf.NumberOfFrames = 1
    c_tight = TestClient(
        create_app(
            profile_path=PROFILE_PATH,
            allow_noop_ocr=True,
            max_decoded_pixels=1024,
            max_decoded_frames=1,
        )
    )
    r_mf = c_tight.post(
        "/deidentify",
        files={"file": ("mf.dcm", _to_dcm_bytes(ds_mf), "application/dicom")},
    )
    assert r_mf.status_code == 200
    assert r_mf.json()["status"] == "QUARANTINE"
    assert "PIXEL_DECODE_OR_OCR_ERROR" in r_mf.json()["reasons"]

    # 5. Store capacity protects healthy entries & API quarantines instead of returning CLEAN.
    tiny_store = InMemoryCaseStore(ttl_seconds=900, max_entries=4, max_total_bytes=200)
    rec = AuditRecord(
        action="test",
        tag_category="meta",
        hashed_case_id="h1",
        outcome=PipelineStatus.CLEAN,
        profile_version="vn_strict_v1@1.0.0",
    )
    tiny_store.put_clean("h1", b"a" * 50, [rec])
    with pytest.raises(StoreCapacityError):
        tiny_store.put_clean("h2", b"b" * 500, [rec])
    big_q = evaluate_quarantine_gate(
        "hq",
        load_profile(PROFILE_PATH),
        [QuarantineReason.CORRUPT_INPUT],
    )
    tiny_store.put_quarantine(big_q, [rec, rec, rec])
    assert tiny_store.get_clean("h1") == b"a" * 50

    c_tiny = TestClient(
        create_app(profile_path=PROFILE_PATH, allow_noop_ocr=True, max_store_bytes=100)
    )
    r_tiny = c_tiny.post(
        "/deidentify",
        files={"file": ("tiny.dcm", dup_bytes, "application/dicom")},
    )
    assert r_tiny.status_code == 200
    assert r_tiny.json()["status"] == "QUARANTINE"

    # 6. Timeout race: slow OCR returns QUARANTINE and never later publishes CLEAN.
    class _SlowOcr:
        def detect(self, frame: object) -> list[object]:
            time.sleep(0.25)
            return []

    monkeypatch.setattr(
        "api.app.build_ocr_engine_from_env",
        lambda **_kw: (_SlowOcr(), "slow_stub"),
    )
    c_to = TestClient(
        create_app(profile_path=PROFILE_PATH, allow_noop_ocr=True, ocr_timeout_seconds=0.05)
    )
    r_to = c_to.post(
        "/deidentify",
        files={"file": ("slow.dcm", dup_bytes, "application/dicom")},
    )
    assert r_to.status_code == 200
    assert r_to.json()["status"] == "QUARANTINE"
    time.sleep(0.35)
    m_to = c_to.get("/metrics").json()
    assert m_to["total_processed"] == 1
    assert m_to["by_status"].get("CLEAN", 0) == 0
    assert m_to["store"]["clean_entries"] == 0

    # 7. Missing-key & corrupt-input quarantines produce distinct IDs + non-empty audits.
    audit_app = create_app(profile_path=PROFILE_PATH, allow_noop_ocr=True)
    c_audit = TestClient(audit_app)
    monkeypatch.delenv("MEDDEID_K_PROJECT", raising=False)
    mk1 = c_audit.post(
        "/deidentify",
        files={"file": ("m1.dcm", dup_bytes, "application/dicom")},
    ).json()
    mk2 = c_audit.post(
        "/deidentify",
        files={"file": ("m2.dcm", dup_bytes, "application/dicom")},
    ).json()
    assert mk1["hashed_case_id"] != mk2["hashed_case_id"]
    assert QuarantineReason.MISSING_OR_INVALID_KEY.value in mk1["reasons"]
    assert len(audit_app.state.case_store.get_audits(mk1["hashed_case_id"])) >= 1
    monkeypatch.setenv("MEDDEID_K_PROJECT", TEST_KEY.decode("utf-8"))
    bad_dcm = c_audit.post(
        "/deidentify",
        files={"file": ("bad.dcm", b"not-a-dicom-file", "application/dicom")},
    ).json()
    assert QuarantineReason.CORRUPT_INPUT.value in bad_dcm["reasons"]
    assert len(audit_app.state.case_store.get_audits(bad_dcm["hashed_case_id"])) >= 1

    # 8. Active TTL reaper clears idle store without any access call.
    reap_app = create_app(profile_path=PROFILE_PATH, ttl_seconds=0.05, allow_noop_ocr=True)
    with TestClient(reap_app) as c_reap:
        monkeypatch.setenv("MEDDEID_K_PROJECT", TEST_KEY.decode("utf-8"))
        # restore real builder
        from meddeid_vn.pixel import build_ocr_engine_from_env as _real_builder

        monkeypatch.setattr("api.app.build_ocr_engine_from_env", _real_builder)
        r_ep = c_reap.post(
            "/deidentify",
            files={"file": ("ep.dcm", dup_bytes, "application/dicom")},
        ).json()
        assert r_ep["status"] == "CLEAN"
        time.sleep(0.25)
        assert len(reap_app.state.case_store._meta) == 0


def test_api_batch_atomic_study_zip_linkage_and_token_guard(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import datetime as dt
    import json
    import zipfile

    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    from fastapi.testclient import TestClient

    from api.app import create_app

    monkeypatch.setenv("MEDDEID_K_PROJECT", TEST_KEY.decode("utf-8"))
    monkeypatch.setenv("MEDDEID_OCR_MODE", "noop")
    app = create_app(
        profile_path=PROFILE_PATH,
        allow_noop_ocr=True,
        max_batch_files=3,
        max_batch_upload_bytes=16_384,
    )
    client = TestClient(app)

    # 1. Clean 2-visit batch for the same patient (15-day interval preserved).
    ds_v1 = _make_dicom("CR")
    ds_v1.PatientID = "LONG-BATCH-001"
    ds_v1.StudyDate = "20240110"
    ds_v1.StudyInstanceUID = UID("1.2.826.0.1.3680043.8.498.85010")
    ds_v1.SOPInstanceUID = UID("1.2.826.0.1.3680043.8.498.85011")

    ds_v2 = _make_dicom("CR")
    ds_v2.PatientID = "LONG-BATCH-001"
    ds_v2.StudyDate = "20240125"
    ds_v2.StudyInstanceUID = UID("1.2.826.0.1.3680043.8.498.85020")
    ds_v2.SOPInstanceUID = UID("1.2.826.0.1.3680043.8.498.85021")

    resp = client.post(
        "/deidentify/batch",
        files=[
            ("files", ("secret_visit1_name.dcm", _to_dcm_bytes(ds_v1), "application/dicom")),
            ("files", ("secret_visit2_name.dcm", _to_dcm_bytes(ds_v2), "application/dicom")),
        ],
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "CLEAN"
    assert body["download_ready"] is True
    assert body["batch_token"]
    assert body["linkage_summary"] == {
        "instance_count": 2,
        "unique_patients": 1,
        "unique_studies": 2,
        "multi_visit_patients": 1,
        "delta_days_preserved": True,
    }
    raw_resp = resp.text
    for forbidden in ("secret_visit1_name", "LONG-BATCH-001", "20240110", "20240125"):
        assert forbidden not in raw_resp

    # Wrong, missing, and non-ASCII tokens all return 404 (no oracle / no 422 / no 500).
    bid = body["batch_id"]
    assert client.get(f"/batches/{bid}/download.zip").status_code == 404
    assert (
        client.get(
            f"/batches/{bid}/download.zip",
            headers={"X-Batch-Token": "wrong-token-123"},
        ).status_code
        == 404
    )
    assert len(app.state.case_store.get_audits(bid)) >= 1
    assert app.state.case_store.get_batch(bid, "\u00e9") is None
    assert (
        client.get(
            f"/batches/{bid}/download.zip",
            headers=[(b"x-batch-token", b"\xe9")],
        ).status_code
        == 404
    )

    z_resp = client.get(
        f"/batches/{bid}/download.zip",
        headers={"X-Batch-Token": body["batch_token"]},
    )
    assert z_resp.status_code == 200
    with zipfile.ZipFile(io.BytesIO(z_resp.content), "r") as zf:
        names = sorted(zf.namelist())
        assert names == ["item_01.dcm", "item_02.dcm", "manifest.json"]
        manifest_text = zf.read("manifest.json").decode("utf-8")
        for forbidden in ("secret_visit1_name", "LONG-BATCH-001", "20240110", "20240125"):
            assert forbidden not in manifest_text
        manifest = json.loads(manifest_text)
        assert manifest["linkage_summary"]["delta_days_preserved"] is True
        c1 = dcmread(io.BytesIO(zf.read("item_01.dcm")))
        c2 = dcmread(io.BytesIO(zf.read("item_02.dcm")))
        assert str(c1.PatientID) == str(c2.PatientID)
        d1 = dt.datetime.strptime(str(c1.StudyDate), "%Y%m%d").date()
        d2 = dt.datetime.strptime(str(c2.StudyDate), "%Y%m%d").date()
        assert (d2 - d1).days == 15

    # 2. Study-level atomicity: 1 CR + 1 CT quarantines the ENTIRE batch (no partial ZIP).
    ds_ct = _make_dicom("CT")
    ds_ct.SOPInstanceUID = UID("1.2.826.0.1.3680043.8.498.85031")
    mixed = client.post(
        "/deidentify/batch",
        files=[
            ("files", ("ok.dcm", _to_dcm_bytes(ds_v1), "application/dicom")),
            ("files", ("ct_3d.dcm", _to_dcm_bytes(ds_ct), "application/dicom")),
        ],
    ).json()
    assert mixed["status"] == "QUARANTINE"
    assert mixed["download_ready"] is False
    assert mixed["batch_token"] is None
    assert "UNSUPPORTED_MODALITY" in mixed["reasons"]
    assert mixed["linkage_summary"] is None
    assert (
        client.get(f"/batches/{mixed['batch_id']}/download.zip?token=anything123").status_code
        == 404
    )
    assert len(app.state.case_store.get_audits(mixed["batch_id"])) >= 1

    # 3. Duplicate or missing SOPInstanceUID inside one batch fails closed atomically.
    dup = client.post(
        "/deidentify/batch",
        files=[
            ("files", ("a.dcm", _to_dcm_bytes(ds_v1), "application/dicom")),
            ("files", ("b.dcm", _to_dcm_bytes(ds_v1), "application/dicom")),
        ],
    ).json()
    assert dup["status"] == "QUARANTINE"
    assert dup["download_ready"] is False

    ds_no_sop = _make_dicom("CR")
    del ds_no_sop["SOPInstanceUID"]
    no_sop = client.post(
        "/deidentify/batch",
        files=[
            ("files", ("n1.dcm", _to_dcm_bytes(ds_no_sop), "application/dicom")),
            ("files", ("n2.dcm", _to_dcm_bytes(ds_no_sop), "application/dicom")),
        ],
    ).json()
    assert no_sop["status"] == "QUARANTINE"
    assert no_sop["download_ready"] is False

    # 3b. Unrestricted Modality is sanitized; StudyDate=00010101 quarantines cleanly (no 500).
    ds_mod = _make_dicom("CR")
    ds_mod.Modality = "SECRET_ID_MOD"
    ds_mod.SOPInstanceUID = UID("1.2.826.0.1.3680043.8.498.85041")
    bad_mod = client.post(
        "/deidentify/batch",
        files=[("files", ("m.dcm", _to_dcm_bytes(ds_mod), "application/dicom"))],
    ).json()
    assert bad_mod["status"] == "QUARANTINE"
    assert "SECRET_ID_MOD" not in str(bad_mod)

    ds_old = _make_dicom("CR")
    ds_old.StudyDate = "00010101"
    ds_old.SOPInstanceUID = UID("1.2.826.0.1.3680043.8.498.85051")
    old_resp = client.post(
        "/deidentify/batch",
        files=[("files", ("o.dcm", _to_dcm_bytes(ds_old), "application/dicom"))],
    )
    assert old_resp.status_code == 200
    assert old_resp.json()["status"] == "QUARANTINE"

    # 3c. Single-visit clean batch reports delta_days_preserved = None (not unverified True).
    one = client.post(
        "/deidentify/batch",
        files=[("files", ("one.dcm", _to_dcm_bytes(ds_v1), "application/dicom"))],
    ).json()
    assert one["status"] == "CLEAN"
    assert one["linkage_summary"]["multi_visit_patients"] == 0
    assert one["linkage_summary"]["delta_days_preserved"] is None

    # 4. File-count cap (400) and pre-multipart total-byte cap (413).
    too_many = client.post(
        "/deidentify/batch",
        files=[
            ("files", (f"f{i}.dcm", _to_dcm_bytes(ds_v1), "application/dicom")) for i in range(4)
        ],
    )
    assert too_many.status_code == 400

    too_big = client.post(
        "/deidentify/batch",
        files=[("files", ("big.dcm", b"x" * 20_000, "application/dicom"))],
    )
    assert too_big.status_code == 413
