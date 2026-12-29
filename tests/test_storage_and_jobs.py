"""Tests for Track 3 isolated storage, PG quarantine store, object worker, and async job API."""

from __future__ import annotations

import io
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from fastapi.testclient import TestClient
from pydicom import dcmread, dcmwrite

from api.app import create_app
from benchmarks.synthetic_burnin import generate_burnin_dicom
from meddeid_vn.audit import AuditWriteError, PostgresQuarantineStore
from meddeid_vn.models import AuditRecord, PipelineResult, PipelineStatus, QuarantineReason
from meddeid_vn.storage import (
    LocalStorageSink,
    MinioStorageSink,
    StorageWriteError,
    build_storage_sink_from_env,
    validate_object_key,
)
from worker.tasks import execute_deid_object_job

_TEST_KEY = "test-project-secret-key-for-unit-tests-0123456789"


def _make_dicom_bytes(patient_id: str = "SYN-T3-001") -> bytes:
    ds, _ = generate_burnin_dicom(
        np.full((128, 128), 32, dtype=np.uint8),
        "tuning",
        seed=42,
        spans_per_image=0,
    )
    ds.PatientID = patient_id
    buf = io.BytesIO()
    dcmwrite(buf, ds, enforce_file_format=True)
    return buf.getvalue()


class _RecordingAuditSink:
    def __init__(self, fail_on_call: int | None = None) -> None:
        self.events: list[str] = []
        self.records: list[AuditRecord] = []
        self._fail_on_call = fail_on_call
        self._calls = 0

    def write_records(self, records: Sequence[AuditRecord]) -> None:
        self._calls += 1
        self.events.append("audit_write")
        if self._fail_on_call == self._calls:
            raise AuditWriteError("simulated audit failure")
        self.records.extend(records)


class _RecordingQuarantineStore:
    def __init__(self) -> None:
        self.items: list[PipelineResult] = []

    def put_quarantine(self, result: PipelineResult) -> None:
        self.items.append(result)


class _SpyStorageSink:
    def __init__(
        self,
        inner: LocalStorageSink,
        events: list[str],
        *,
        fail_clean_put: bool = False,
    ) -> None:
        self._inner = inner
        self._events = events
        self._fail_clean_put = fail_clean_put

    def put_object(
        self,
        zone: Any,
        object_key: str,
        data: bytes,
        content_type: str = "application/octet-stream",
    ) -> str:
        self._events.append(f"put:{zone}")
        if zone == "clean" and self._fail_clean_put:
            raise StorageWriteError("simulated clean write failure")
        return self._inner.put_object(zone, object_key, data, content_type)

    def get_object(
        self,
        zone: Any,
        object_key: str,
        *,
        max_bytes: int = 50 * 1024 * 1024,
    ) -> bytes:
        self._events.append(f"get:{zone}")
        return self._inner.get_object(zone, object_key, max_bytes=max_bytes)

    def delete_object(self, zone: Any, object_key: str) -> None:
        self._events.append(f"delete:{zone}")
        self._inner.delete_object(zone, object_key)


class _FakeMinioClient:
    def __init__(self, *, fail_put: bool = False, secret_leak: str = "") -> None:
        self.buckets: set[str] = set()
        self.objects: dict[tuple[str, str], bytes] = {}
        self.fail_put = fail_put
        self.secret_leak = secret_leak

    def bucket_exists(self, bucket: str) -> bool:
        return bucket in self.buckets

    def make_bucket(self, bucket: str) -> None:
        self.buckets.add(bucket)

    def put_object(
        self,
        bucket: str,
        key: str,
        data: io.BytesIO,
        length: int,
        content_type: str = "application/octet-stream",
    ) -> None:
        del content_type
        if self.fail_put:
            raise RuntimeError(f"auth failed secret={self.secret_leak}")
        raw = data.read()
        assert len(raw) == length
        self.objects[(bucket, key)] = raw

    def get_object(self, bucket: str, key: str) -> Any:
        payload = self.objects[(bucket, key)]

        class _Resp:
            def read(self, size: int = -1) -> bytes:
                return payload if size < 0 else payload[:size]

            def close(self) -> None:
                pass

            def release_conn(self) -> None:
                pass

        return _Resp()

    def remove_object(self, bucket: str, key: str) -> None:
        self.objects.pop((bucket, key), None)


class _FakeCursor:
    def __init__(self, store: dict[str, dict[str, Any]], sql_log: list[str]) -> None:
        self._store = store
        self._sql_log = sql_log
        self._rows: list[tuple[Any, ...]] = []

    def __enter__(self) -> _FakeCursor:
        return self

    def __exit__(self, *args: object) -> None:
        pass

    def execute(self, sql: str, params: tuple[Any, ...] = ()) -> None:
        self._sql_log.append(sql)
        if sql.startswith("CREATE TABLE"):
            return
        if sql.startswith("INSERT INTO meddeid_quarantine_queue"):
            case_id, profile_version, reasons_json, status, created_at = params
            self._store[str(case_id)] = {
                "hashed_case_id": str(case_id),
                "profile_version": str(profile_version),
                "reasons_json": str(reasons_json),
                "status": str(status),
                "created_at": created_at,
                "review_decision": None,
                "review_reason_code": None,
            }
            return
        if sql.startswith("SELECT hashed_case_id"):
            self._rows = [
                (v["hashed_case_id"], v["profile_version"], v["reasons_json"])
                for v in self._store.values()
                if v["status"] == "QUARANTINE"
            ]
            return
        if sql.startswith("UPDATE meddeid_quarantine_queue"):
            decision, reason_code, _resolved_at, case_id = params
            row = self._store.get(str(case_id))
            if row is not None and row["status"] == "QUARANTINE":
                row["status"] = "RESOLVED"
                row["review_decision"] = str(decision)
                row["review_reason_code"] = str(reason_code)
                self._rows = [
                    (row["hashed_case_id"], row["profile_version"], row["reasons_json"])
                ]
            else:
                self._rows = []

    def fetchall(self) -> list[tuple[Any, ...]]:
        return list(self._rows)

    def fetchone(self) -> tuple[Any, ...] | None:
        return self._rows[0] if self._rows else None


class _FakeConn:
    def __init__(self, store: dict[str, dict[str, Any]], sql_log: list[str]) -> None:
        self._store = store
        self._sql_log = sql_log
        self.committed = False

    def __enter__(self) -> _FakeConn:
        return self

    def __exit__(self, *args: object) -> None:
        pass

    def cursor(self) -> _FakeCursor:
        return _FakeCursor(self._store, self._sql_log)

    def commit(self) -> None:
        self.committed = True


def test_local_storage_sink_isolation_and_traversal_guards(tmp_path: Path) -> None:
    sink = LocalStorageSink(tmp_path / "storage")
    for bad in ("", "../evil", "a/b.dcm", "a\\b.dcm", "has space.dcm", "..dcm"):
        with pytest.raises(ValueError):
            validate_object_key(bad)
        with pytest.raises(ValueError):
            sink.put_object("raw", bad, b"x")

    assert sink.put_object("raw", "case1.dcm", b"raw-bytes") == "raw/case1.dcm"
    assert sink.put_object("clean", "case1.dcm", b"clean-bytes") == "clean/case1.dcm"
    assert sink.get_object("raw", "case1.dcm") == b"raw-bytes"
    assert sink.get_object("clean", "case1.dcm") == b"clean-bytes"
    sink.delete_object("raw", "case1.dcm")
    with pytest.raises(StorageWriteError):
        sink.get_object("raw", "case1.dcm")
    assert sink.get_object("clean", "case1.dcm") == b"clean-bytes"


def test_minio_storage_sink_buckets_and_credential_redaction(tmp_path: Path) -> None:
    secret = "SUPER-SECRET-MINIO-KEY"
    fake = _FakeMinioClient(fail_put=False, secret_leak=secret)
    sink = MinioStorageSink(
        endpoint="minio:9000",
        access_key="minioadmin",
        secret_key=secret,
        bucket_prefix="meddeid",
        client_factory=lambda *a, **kw: fake,
    )
    assert sink.put_object("raw", "r1.dcm", b"abc") == "raw/r1.dcm"
    assert sink.put_object("clean", "c1.dcm", b"xyz") == "clean/c1.dcm"
    assert sink.put_object("quarantine", "q1.json", b"{}") == "quarantine/q1.json"
    assert fake.buckets == {"meddeid-raw", "meddeid-clean", "meddeid-quarantine"}
    assert sink.get_object("clean", "c1.dcm") == b"xyz"
    sink.delete_object("raw", "r1.dcm")
    assert ("meddeid-raw", "r1.dcm") not in fake.objects

    # Oversized read rejected by max_bytes guard.
    with pytest.raises(StorageWriteError):
        sink.get_object("clean", "c1.dcm", max_bytes=1)

    fake.fail_put = True
    with pytest.raises(StorageWriteError) as exc_info:
        sink.put_object("clean", "c2.dcm", b"data")
    assert secret not in str(exc_info.value)

    assert isinstance(build_storage_sink_from_env(tmp_path, env={}), LocalStorageSink)
    minio_sink = build_storage_sink_from_env(
        tmp_path,
        env={
            "MEDDEID_MINIO_ENDPOINT": "minio:9000",
            "MEDDEID_MINIO_ACCESS_KEY": "ak",
            "MEDDEID_MINIO_SECRET_KEY": "sk",
        },
    )
    assert isinstance(minio_sink, MinioStorageSink)
    assert minio_sink._secure is True
    with pytest.raises(ValueError, match="MEDDEID_MINIO_SECURE"):
        build_storage_sink_from_env(
            tmp_path,
            env={
                "MEDDEID_MINIO_ENDPOINT": "minio:9000",
                "MEDDEID_MINIO_ACCESS_KEY": "ak",
                "MEDDEID_MINIO_SECRET_KEY": "sk",
                "MEDDEID_MINIO_SECURE": "maybe",
            },
        )


def test_postgres_quarantine_store_lifecycle_and_dsn_redaction() -> None:
    db_rows: dict[str, dict[str, Any]] = {}
    sql_log: list[str] = []
    dsn = "postgresql://meddeid:TOPSECRET@db:5432/meddeid"
    store = PostgresQuarantineStore(
        dsn=dsn,
        connection_factory=lambda _d: _FakeConn(db_rows, sql_log),
    )

    clean = PipelineResult(
        hashed_case_id="case_clean",
        profile_version="vn_strict_v1@1.0.0",
        status=PipelineStatus.CLEAN,
    )
    with pytest.raises(ValueError):
        store.put_quarantine(clean)

    q = PipelineResult(
        hashed_case_id="case_q1",
        profile_version="vn_strict_v1@1.0.0",
        status=PipelineStatus.QUARANTINE,
        reasons=[QuarantineReason.LOW_OCR_CONFIDENCE],
    )
    store.put_quarantine(q)
    assert any(s.startswith("CREATE TABLE") for s in sql_log)
    assert any("WHERE meddeid_quarantine_queue.status = 'QUARANTINE'" in s for s in sql_log)
    pending = store.list_pending()
    assert len(pending) == 1
    assert pending[0].hashed_case_id == "case_q1"
    with pytest.raises(ValueError, match="limit"):
        store.list_pending(limit=0)
    with pytest.raises(ValueError, match="decision"):
        store.resolve("case_q1", "arbitrary", "manual_reject_phi")
    with pytest.raises(ValueError, match="reason"):
        store.resolve("case_q1", "reject", "PATIENT_NAME_LEAK")
    resolved = store.resolve("case_q1", "reject", "manual_reject_phi")
    assert resolved is not None and resolved.hashed_case_id == "case_q1"
    assert store.list_pending() == []
    assert store.resolve("case_q1", "approve", "manual_review_approved") is None

    def _boom(_d: str) -> Any:
        raise RuntimeError(f"conn failed dsn={dsn}")

    broken = PostgresQuarantineStore(dsn=dsn, connection_factory=_boom)
    with pytest.raises(AuditWriteError) as exc_info:
        broken.put_quarantine(q)
    assert "TOPSECRET" not in str(exc_info.value)


def test_object_worker_audit_before_emit_and_raw_cleanup(tmp_path: Path) -> None:
    local = LocalStorageSink(tmp_path / "store")
    raw_bytes = _make_dicom_bytes()
    local.put_object("raw", "raw_clean.dcm", raw_bytes, "application/dicom")

    events: list[str] = []
    audit = _RecordingAuditSink()
    spy = _SpyStorageSink(local, events)
    # Track audit ordering together with storage events.
    orig_write = audit.write_records

    def _ordered_write(records: Sequence[AuditRecord]) -> None:
        events.append("audit_write")
        orig_write(records)

    audit.write_records = _ordered_write  # type: ignore[method-assign]
    q_store = _RecordingQuarantineStore()

    out = execute_deid_object_job(
        "raw_clean.dcm",
        ocr_mode="noop",
        allow_noop_ocr=True,
        env={"MEDDEID_K_PROJECT": _TEST_KEY},
        storage_sink=spy,
        audit_sink=audit,
        quarantine_store=q_store,
    )
    assert out["status"] == "CLEAN"
    assert out["raw_deleted"] is True
    assert events.index("audit_write") < events.index("put:clean")
    assert events[-1] == "delete:raw"
    assert q_store.items == []
    clean_bytes = local.get_object("clean", f"{out['hashed_case_id']}.dcm")
    clean_ds = dcmread(io.BytesIO(clean_bytes))
    assert str(clean_ds.PatientID) != "SYN-T3-001"
    with pytest.raises(StorageWriteError):
        local.get_object("raw", "raw_clean.dcm")

    # Audit failure MUST block clean emit and delete raw object.
    local2 = LocalStorageSink(tmp_path / "store_fail_audit")
    local2.put_object("raw", "raw_block.dcm", raw_bytes, "application/dicom")
    q_store2 = _RecordingQuarantineStore()
    out2 = execute_deid_object_job(
        "raw_block.dcm",
        ocr_mode="noop",
        allow_noop_ocr=True,
        env={"MEDDEID_K_PROJECT": _TEST_KEY},
        storage_sink=local2,
        audit_sink=_RecordingAuditSink(fail_on_call=1),
        quarantine_store=q_store2,
    )
    assert out2["status"] == "QUARANTINE"
    assert out2["quarantine_persisted"] is True
    assert "AUDIT_WRITE_FAILED" in out2["reasons"]  # type: ignore[operator]
    assert not list((tmp_path / "store_fail_audit" / "clean").glob("*"))
    assert len(q_store2.items) == 1
    with pytest.raises(StorageWriteError):
        local2.get_object("raw", "raw_block.dcm")

    # Clean write failure MUST downgrade to QUARANTINE and record audit.
    local3 = LocalStorageSink(tmp_path / "store_fail_clean")
    local3.put_object("raw", "raw_cw.dcm", raw_bytes, "application/dicom")
    audit3 = _RecordingAuditSink()
    q_store3 = _RecordingQuarantineStore()
    out3 = execute_deid_object_job(
        "raw_cw.dcm",
        ocr_mode="noop",
        allow_noop_ocr=True,
        env={"MEDDEID_K_PROJECT": _TEST_KEY},
        storage_sink=_SpyStorageSink(local3, [], fail_clean_put=True),
        audit_sink=audit3,
        quarantine_store=q_store3,
    )
    assert out3["status"] == "QUARANTINE"
    assert "VALIDATION_FAILED" in out3["reasons"]  # type: ignore[operator]
    assert len(q_store3.items) == 1
    assert any(r.action == "clean_object_write" for r in audit3.records)
    with pytest.raises(StorageWriteError):
        local3.get_object("raw", "raw_cw.dcm")

    # Corrupt object input quarantines cleanly and removes raw object.
    local4 = LocalStorageSink(tmp_path / "store_corrupt")
    local4.put_object("raw", "raw_bad.dcm", b"not-a-dicom", "application/dicom")
    out4 = execute_deid_object_job(
        "raw_bad.dcm",
        ocr_mode="noop",
        allow_noop_ocr=True,
        env={"MEDDEID_K_PROJECT": _TEST_KEY},
        storage_sink=local4,
        audit_sink=_RecordingAuditSink(),
    )
    assert out4["status"] == "QUARANTINE"
    assert "CORRUPT_INPUT" in out4["reasons"]  # type: ignore[operator]
    with pytest.raises(StorageWriteError):
        local4.get_object("raw", "raw_bad.dcm")

    # Env MEDDEID_OCR_MODE=noop WITHOUT MEDDEID_ALLOW_NOOP_OCR MUST fail closed in worker.
    local5 = LocalStorageSink(tmp_path / "store_noop_blocked")
    local5.put_object("raw", "raw_noop.dcm", raw_bytes, "application/dicom")
    out5 = execute_deid_object_job(
        "raw_noop.dcm",
        env={"MEDDEID_K_PROJECT": _TEST_KEY, "MEDDEID_OCR_MODE": "noop"},
        storage_sink=local5,
        audit_sink=_RecordingAuditSink(),
    )
    assert out5["status"] == "QUARANTINE"

    # MEDDEID_PERSISTENCE_MODE=postgres WITHOUT MEDDEID_DATABASE_URL MUST NOT fall back to JSONL.
    local6 = LocalStorageSink(tmp_path / "store_pg_missing")
    local6.put_object("raw", "raw_pg.dcm", raw_bytes, "application/dicom")
    out6 = execute_deid_object_job(
        "raw_pg.dcm",
        ocr_mode="noop",
        allow_noop_ocr=True,
        env={"MEDDEID_K_PROJECT": _TEST_KEY, "MEDDEID_PERSISTENCE_MODE": "postgres"},
        storage_sink=local6,
    )
    assert out6["status"] == "QUARANTINE"
    assert "AUDIT_WRITE_FAILED" in out6["reasons"]  # type: ignore[operator]
    assert not list((tmp_path / "store_pg_missing" / "clean").glob("*"))

    with pytest.raises(ValueError):
        execute_deid_object_job("../escape.dcm", storage_sink=local4)


def test_api_persistence_boundary_and_async_jobs(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MEDDEID_K_PROJECT", _TEST_KEY)
    monkeypatch.setenv("MEDDEID_OCR_MODE", "noop")
    raw_bytes = _make_dicom_bytes()

    # Default memory mode MUST refuse /jobs/deidentify and /jobs/{id} with 403.
    mem_app = create_app(allow_noop_ocr=True, persistence_mode="memory")
    with TestClient(mem_app) as client:
        h = client.get("/health").json()
        assert h["persistence_mode"] == "memory"
        assert h["in_memory_only"] is True
        res = client.post(
            "/jobs/deidentify",
            files={"file": ("patient_secret.dcm", raw_bytes, "application/dicom")},
        )
        assert res.status_code == 403
        assert client.get("/jobs/job_missing").status_code == 403

    # Postgres mode queues ONLY opaque raw_object_key, deduplicates Idempotency-Key, caps size.
    storage = LocalStorageSink(tmp_path / "api_storage")
    dispatched_calls: list[dict[str, Any]] = []

    def _dispatcher(**kwargs: Any) -> dict[str, Any]:
        dispatched_calls.append(kwargs)
        return {"task_id": f"task_{len(dispatched_calls)}"}

    pg_app = create_app(
        allow_noop_ocr=True,
        persistence_mode="postgres",
        storage_sink=storage,
        job_dispatcher=_dispatcher,
        max_upload_bytes=len(raw_bytes) + 4096,
    )
    with TestClient(pg_app) as client:
        h = client.get("/health").json()
        assert h["persistence_mode"] == "postgres"
        assert h["in_memory_only"] is False

        r1 = client.post(
            "/jobs/deidentify",
            files={"file": ("NGUYEN_VAN_A.dcm", raw_bytes, "application/dicom")},
            headers={"Idempotency-Key": "req-001"},
        )
        assert r1.status_code == 200
        body1 = r1.json()
        assert body1["status"] == "PENDING"
        assert body1["idempotent_replay"] is False
        assert "NGUYEN_VAN_A" not in json.dumps(body1)
        assert set(dispatched_calls[0].keys()) == {
            "raw_object_key",
            "ocr_mode",
            "strict_full_image",
        }
        assert storage.get_object("raw", body1["raw_object_key"]) == raw_bytes

        # Replay with same Idempotency-Key and same payload does not re-dispatch.
        r2 = client.post(
            "/jobs/deidentify",
            files={"file": ("NGUYEN_VAN_A.dcm", raw_bytes, "application/dicom")},
            headers={"Idempotency-Key": "req-001"},
        )
        assert r2.status_code == 200
        assert r2.json()["job_id"] == body1["job_id"]
        assert r2.json()["idempotent_replay"] is True
        assert len(dispatched_calls) == 1

        # Reusing Idempotency-Key with DIFFERENT strict_full_image returns 409 Conflict.
        r_strict = client.post(
            "/jobs/deidentify?strict_full_image=true",
            files={"file": ("NGUYEN_VAN_A.dcm", raw_bytes, "application/dicom")},
            headers={"Idempotency-Key": "req-001"},
        )
        assert r_strict.status_code == 409

        # Client ocr_mode override MUST be rejected with 400 (query & multipart).
        assert (
            client.post(
                "/jobs/deidentify?ocr_mode=noop",
                files={"file": ("NGUYEN_VAN_A.dcm", raw_bytes, "application/dicom")},
            ).status_code
            == 400
        )
        for field_name, field_val in (("ocr_mode", "noop"), ("OCR_MODE", "rapidocr")):
            r_job_form = client.post(
                "/jobs/deidentify",
                files={"file": ("NGUYEN_VAN_A.dcm", raw_bytes, "application/dicom")},
                data={field_name: field_val},
            )
            assert r_job_form.status_code == 400
            assert "server-side" in r_job_form.json()["detail"]

        # Reusing Idempotency-Key with DIFFERENT payload returns 409 Conflict.
        other_bytes = _make_dicom_bytes(patient_id="SYN-T3-OTHER")
        r_conflict = client.post(
            "/jobs/deidentify",
            files={"file": ("OTHER.dcm", other_bytes, "application/dicom")},
            headers={"Idempotency-Key": "req-001"},
        )
        assert r_conflict.status_code == 409

        got = client.get(f"/jobs/{body1['job_id']}")
        assert got.status_code == 200
        assert got.json()["status"] == "PENDING"
        assert client.get("/jobs/job_unknown").status_code == 404

        # Invalid multipart returns 400.
        bad = client.post(
            "/jobs/deidentify",
            content=b"not multipart",
            headers={"Content-Type": "multipart/form-data; boundary=xyz"},
        )
        assert bad.status_code == 400

        # Oversized upload rejected pre-multipart with 413.
        too_big = client.post(
            "/jobs/deidentify",
            files={"file": ("big.dcm", b"0" * (len(raw_bytes) + 8192), "application/dicom")},
        )
        assert too_big.status_code == 413

    # Env MEDDEID_OCR_MODE=noop without permission MUST return 400 on /jobs/deidentify.
    monkeypatch.setenv("MEDDEID_OCR_MODE", "noop")
    monkeypatch.delenv("MEDDEID_ALLOW_NOOP_OCR", raising=False)
    strict_app = create_app(
        allow_noop_ocr=False,
        persistence_mode="postgres",
        storage_sink=storage,
        job_dispatcher=_dispatcher,
    )
    with TestClient(strict_app) as client:
        blocked = client.post(
            "/jobs/deidentify",
            files={"file": ("x.dcm", raw_bytes, "application/dicom")},
        )
        assert blocked.status_code == 400
    monkeypatch.delenv("MEDDEID_OCR_MODE", raising=False)

    # Postgres mode without MinIO or MEDDEID_ALLOW_LOCAL_STORAGE refuses /jobs/deidentify (503).
    monkeypatch.delenv("MEDDEID_MINIO_ENDPOINT", raising=False)
    monkeypatch.delenv("MEDDEID_ALLOW_LOCAL_STORAGE", raising=False)
    no_storage_app = create_app(allow_noop_ocr=True, persistence_mode="postgres")
    with TestClient(no_storage_app) as client:
        assert client.get("/health").json()["shared_storage_configured"] is False
        res = client.post(
            "/jobs/deidentify",
            files={"file": ("x.dcm", raw_bytes, "application/dicom")},
        )
        assert res.status_code == 503

    # Dispatch result extra keys MUST be stripped by PHI-free PipelineResult schema.
    def _noisy_dispatcher(**kwargs: Any) -> dict[str, Any]:
        del kwargs
        return {
            "hashed_case_id": "case_abc123",
            "profile_version": "vn_strict_v1@1.0.0",
            "status": "CLEAN",
            "reasons": [],
            "raw_deleted": True,
            "patient_name_leak": "MUST_NOT_APPEAR",
        }

    noisy_app = create_app(
        allow_noop_ocr=True,
        persistence_mode="postgres",
        storage_sink=storage,
        job_dispatcher=_noisy_dispatcher,
    )
    with TestClient(noisy_app) as client:
        res = client.post(
            "/jobs/deidentify",
            files={"file": ("x.dcm", raw_bytes, "application/dicom")},
        )
        assert res.status_code == 200
        assert "MUST_NOT_APPEAR" not in json.dumps(res.json())
        assert res.json()["status"] == "CLEAN"
        assert res.json()["result"]["raw_deleted"] is True

    # Invalid/PHI-like dispatcher payload MUST fail closed to FAILED (never CLEAN).
    for bad_payload in (
        {"status": "CLEAN"},
        {
            "hashed_case_id": "free text phi",
            "profile_version": "vn_strict_v1@1.0.0",
            "status": "CLEAN",
            "reasons": [],
        },
        {
            "hashed_case_id": "case_ok",
            "profile_version": "free text",
            "status": "CLEAN",
            "reasons": [],
        },
    ):
        bad_app = create_app(
            allow_noop_ocr=True,
            persistence_mode="postgres",
            storage_sink=storage,
            job_dispatcher=lambda _p=bad_payload, **kw: _p,
        )
        with TestClient(bad_app) as client:
            res = client.post(
                "/jobs/deidentify",
                files={"file": ("x.dcm", raw_bytes, "application/dicom")},
            )
            assert res.status_code == 200
            assert res.json()["status"] == "FAILED"
            assert res.json()["result"] is None

    # Dispatch failure cleans up staged raw object and returns 503.
    def _failing_dispatcher(**kwargs: Any) -> dict[str, Any]:
        del kwargs
        raise RuntimeError("redis down")

    fail_storage = LocalStorageSink(tmp_path / "fail_dispatch")
    fail_app = create_app(
        allow_noop_ocr=True,
        persistence_mode="postgres",
        storage_sink=fail_storage,
        job_dispatcher=_failing_dispatcher,
    )
    with TestClient(fail_app) as client:
        res = client.post(
            "/jobs/deidentify",
            files={"file": ("x.dcm", raw_bytes, "application/dicom")},
        )
        assert res.status_code == 503
        assert not list((tmp_path / "fail_dispatch" / "raw").glob("*"))


def test_raw_cleanup_failure_quarantine_persist_failure_and_symlink_guard(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    raw_bytes = _make_dicom_bytes()

    # Delete failure MUST surface raw_deleted=False and emit audit record.
    class _FailDeleteSink:
        def __init__(self, inner: LocalStorageSink) -> None:
            self._inner = inner

        def put_object(
            self,
            zone: Any,
            object_key: str,
            data: bytes,
            content_type: str = "application/octet-stream",
        ) -> str:
            return self._inner.put_object(zone, object_key, data, content_type)

        def get_object(
            self,
            zone: Any,
            object_key: str,
            *,
            max_bytes: int = 50 * 1024 * 1024,
        ) -> bytes:
            return self._inner.get_object(zone, object_key, max_bytes=max_bytes)

        def delete_object(self, zone: Any, object_key: str) -> None:
            del zone, object_key
            raise StorageWriteError("delete failed")

    s1 = LocalStorageSink(tmp_path / "del_fail")
    s1.put_object("raw", "raw_del.dcm", raw_bytes, "application/dicom")
    a1 = _RecordingAuditSink()
    out1 = execute_deid_object_job(
        "raw_del.dcm",
        ocr_mode="noop",
        allow_noop_ocr=True,
        env={"MEDDEID_K_PROJECT": _TEST_KEY},
        storage_sink=_FailDeleteSink(s1),
        audit_sink=a1,
    )
    assert out1["raw_deleted"] is False
    assert any(r.action == "raw_object_delete" for r in a1.records)

    # If BOTH quarantine manifest and PG queue fail, keep raw object.
    class _FailQuarantinePutSink:
        def __init__(self, inner: LocalStorageSink) -> None:
            self._inner = inner

        def put_object(
            self,
            zone: Any,
            object_key: str,
            data: bytes,
            content_type: str = "application/octet-stream",
        ) -> str:
            if zone == "quarantine":
                raise StorageWriteError("q write fail")
            return self._inner.put_object(zone, object_key, data, content_type)

        def get_object(
            self,
            zone: Any,
            object_key: str,
            *,
            max_bytes: int = 50 * 1024 * 1024,
        ) -> bytes:
            return self._inner.get_object(zone, object_key, max_bytes=max_bytes)

        def delete_object(self, zone: Any, object_key: str) -> None:
            self._inner.delete_object(zone, object_key)

    class _FailQueue:
        def put_quarantine(self, result: PipelineResult) -> None:
            del result
            raise AuditWriteError("pg down")

    s2 = LocalStorageSink(tmp_path / "q_persist_fail")
    s2.put_object("raw", "raw_keep.dcm", b"corrupt", "application/dicom")
    out2 = execute_deid_object_job(
        "raw_keep.dcm",
        ocr_mode="noop",
        allow_noop_ocr=True,
        env={"MEDDEID_K_PROJECT": _TEST_KEY},
        storage_sink=_FailQuarantinePutSink(s2),
        audit_sink=_RecordingAuditSink(),
        quarantine_store=_FailQueue(),
    )
    assert out2["status"] == "QUARANTINE"
    assert out2["quarantine_persisted"] is False
    assert out2["raw_deleted"] is False
    assert s2.get_object("raw", "raw_keep.dcm") == b"corrupt"

    class _ZeroRowQueue:
        def put_quarantine(self, result: PipelineResult) -> bool:
            del result
            return False

    s2b = LocalStorageSink(tmp_path / "q_zero_row")
    s2b.put_object("raw", "raw_zero.dcm", b"corrupt", "application/dicom")
    out2b = execute_deid_object_job(
        "raw_zero.dcm",
        ocr_mode="noop",
        allow_noop_ocr=True,
        env={"MEDDEID_K_PROJECT": _TEST_KEY},
        storage_sink=_FailQuarantinePutSink(s2b),
        audit_sink=_RecordingAuditSink(),
        quarantine_store=_ZeroRowQueue(),
    )
    assert out2b["quarantine_persisted"] is False
    assert out2b["raw_deleted"] is False
    assert s2b.get_object("raw", "raw_zero.dcm") == b"corrupt"

    # Symlinked zone directory MUST be rejected.
    orig_is_symlink = Path.is_symlink

    def _fake_symlink(self: Path) -> bool:
        return self.name == "raw" or orig_is_symlink(self)

    monkeypatch.setattr(Path, "is_symlink", _fake_symlink)
    s3 = LocalStorageSink(tmp_path / "sym_guard")
    with pytest.raises(ValueError, match="symlink"):
        s3.put_object("raw", "case1.dcm", b"x")
