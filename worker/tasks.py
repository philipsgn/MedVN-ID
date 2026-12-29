"""Celery + Redis tasks running fail-closed MedDeID-VN Stages 1-6."""

from __future__ import annotations

import io
import os
from collections.abc import Mapping
from contextlib import suppress
from pathlib import Path
from typing import Protocol

from celery import Celery  # type: ignore[import-untyped]
from pydicom import dcmread, dcmwrite

from meddeid_vn.audit import (
    AuditSink,
    build_audit_sink_from_env,
    build_quarantine_store_from_env,
    process_dicom_file,
)
from meddeid_vn.config import load_profile
from meddeid_vn.crypto import InvalidProjectKeyError, hash_case_id, validate_project_key
from meddeid_vn.models import AuditRecord, PipelineResult, PipelineStatus, QuarantineReason
from meddeid_vn.pixel import (
    OcrDetection,
    OcrEngine,
    OcrEngineConfigError,
    OcrMode,
    build_ocr_engine_from_env,
)
from meddeid_vn.quarantine import evaluate_quarantine_gate, run_deid_pipeline
from meddeid_vn.storage import (
    StorageSink,
    build_storage_sink_from_env,
    validate_object_key,
)

DEFAULT_REDIS_URL = "redis://redis:6379/0"


class QuarantineQueueSink(Protocol):
    """Minimal PHI-free quarantine persistence interface for async workers."""

    def put_quarantine(self, result: PipelineResult) -> bool | None: ...


class _FailingOcrEngine:
    """Propagates OCR initialization errors into Stage 3 fail-closed quarantine."""

    def __init__(self, exc: Exception) -> None:
        self._exc = exc

    def detect(self, frame: object) -> list[OcrDetection]:
        raise self._exc


def _build_celery_app() -> Celery:
    broker_url = os.environ.get("MEDDEID_REDIS_URL", DEFAULT_REDIS_URL).strip() or DEFAULT_REDIS_URL
    app = Celery("meddeid_vn", broker=broker_url, backend=broker_url)
    app.conf.update(
        task_serializer="json",
        result_serializer="json",
        accept_content=["json"],
        task_acks_late=True,
        worker_prefetch_multiplier=1,
    )
    return app


celery_app = _build_celery_app()


def execute_deid_job(
    input_path: str,
    output_dir: str,
    quarantine_dir: str,
    profile_path: str = "profiles/vn_strict_v1.yaml",
    audit_log_path: str = "data/output/audit.jsonl",
    ocr_mode: OcrMode | None = None,
    strict_full_image: bool = False,
    run_dciodvfy: bool = False,
    env: Mapping[str, str] | None = None,
    onnx_model_path: str | None = None,
) -> dict[str, object]:
    """Execute one fail-closed DICOM de-identification job and return PHI-free JSON."""
    mapping = env if env is not None else os.environ
    profile = load_profile(Path(profile_path))

    raw_key = mapping.get("MEDDEID_K_PROJECT", "").strip()
    try:
        key = validate_project_key(raw_key.encode("utf-8"))
    except InvalidProjectKeyError:
        key = b""

    modality: str | None = None
    try:
        hdr = dcmread(Path(input_path), stop_before_pixels=True)
        modality = str(hdr.get("Modality", "")).strip().upper() or None
    except Exception:
        modality = None

    env_ocr_mode = mapping.get("MEDDEID_OCR_MODE", "").strip().lower()
    engine: OcrEngine
    if ocr_mode is None and env_ocr_mode == "noop" and not _is_noop_allowed(mapping, False):
        engine = _FailingOcrEngine(OcrEngineConfigError("noop OCR mode is disabled in worker"))
    else:
        try:
            engine, _ = build_ocr_engine_from_env(
                mode=ocr_mode,
                onnx_model_path=onnx_model_path,
                env=mapping,
                modality=modality,
            )
        except OcrEngineConfigError as exc:
            engine = _FailingOcrEngine(exc)
    require_pg = mapping.get("MEDDEID_PERSISTENCE_MODE", "").strip().lower() == "postgres"
    sink = build_audit_sink_from_env(
        Path(audit_log_path),
        env=mapping,
        require_postgres=require_pg,
    )

    result = process_dicom_file(
        input_path=Path(input_path),
        output_dir=Path(output_dir),
        quarantine_dir=Path(quarantine_dir),
        audit_sink=sink,
        key=key,
        profile=profile,
        ocr_engine=engine,
        strict_full_image=strict_full_image,
        run_dciodvfy=run_dciodvfy,
    )
    return dict(result.model_dump(mode="json"))


@celery_app.task(name="meddeid_vn.deidentify_file")  # type: ignore[untyped-decorator]
def deidentify_file_task(
    input_path: str,
    output_dir: str,
    quarantine_dir: str,
    profile_path: str = "profiles/vn_strict_v1.yaml",
    audit_log_path: str = "data/output/audit.jsonl",
    ocr_mode: OcrMode | None = None,
    strict_full_image: bool = False,
    run_dciodvfy: bool = False,
    onnx_model_path: str | None = None,
) -> dict[str, object]:
    """Celery task wrapper around execute_deid_job (JSON-only, PHI-free output)."""
    return execute_deid_job(
        input_path=input_path,
        output_dir=output_dir,
        quarantine_dir=quarantine_dir,
        profile_path=profile_path,
        audit_log_path=audit_log_path,
        ocr_mode=ocr_mode,
        strict_full_image=strict_full_image,
        run_dciodvfy=run_dciodvfy,
        onnx_model_path=onnx_model_path,
    )


def _safe_case_id_for_object(key: bytes, safe_key: str) -> str:
    try:
        valid_key = validate_project_key(key)
    except InvalidProjectKeyError:
        return "case_corrupt_unkeyed"
    return hash_case_id(valid_key, f"corrupt:{safe_key}")


def _write_manifest_to_storage(storage_sink: StorageSink, result: PipelineResult) -> bool:
    try:
        storage_sink.put_object(
            "quarantine",
            f"{result.hashed_case_id}.quarantine.json",
            result.model_dump_json(indent=2).encode("utf-8"),
            content_type="application/json",
        )
        return True
    except Exception:
        return False


def _enqueue_quarantine(
    quarantine_store: QuarantineQueueSink | None,
    result: PipelineResult,
) -> bool:
    if quarantine_store is None:
        return False
    try:
        outcome = quarantine_store.put_quarantine(result)
        return outcome is not False
    except Exception:
        return False


def _is_noop_allowed(mapping: Mapping[str, str], allow_noop_ocr: bool) -> bool:
    if allow_noop_ocr:
        return True
    return mapping.get("MEDDEID_ALLOW_NOOP_OCR", "").strip().lower() in {"1", "true", "yes"}


def execute_deid_object_job(
    raw_object_key: str,
    *,
    profile_path: str = "profiles/vn_strict_v1.yaml",
    audit_log_path: str = "data/output/audit.jsonl",
    storage_root: str = "data/storage",
    ocr_mode: OcrMode | None = None,
    strict_full_image: bool = False,
    run_dciodvfy: bool = False,
    allow_noop_ocr: bool = False,
    env: Mapping[str, str] | None = None,
    storage_sink: StorageSink | None = None,
    audit_sink: AuditSink | None = None,
    quarantine_store: QuarantineQueueSink | None = None,
    onnx_model_path: str | None = None,
) -> dict[str, object]:
    """Process one opaque raw object key with strict audit-before-emit and raw deletion."""
    safe_key = validate_object_key(raw_object_key)
    mapping = env if env is not None else os.environ
    eff_storage = (
        storage_sink
        if storage_sink is not None
        else build_storage_sink_from_env(storage_root, env=mapping)
    )
    raw_key = mapping.get("MEDDEID_K_PROJECT", "").strip()
    try:
        key = validate_project_key(raw_key.encode("utf-8"))
    except InvalidProjectKeyError:
        key = b""

    raw_deleted = False
    delete_raw = True
    eff_audit: AuditSink | None = audit_sink
    eff_profile_version = Path(profile_path).stem

    def _finish_quarantine(
        result: PipelineResult,
        q_store: QuarantineQueueSink | None,
    ) -> dict[str, object]:
        nonlocal delete_raw
        manifest_ok = _write_manifest_to_storage(eff_storage, result)
        queue_ok = _enqueue_quarantine(q_store, result)
        persisted = manifest_ok or queue_ok
        if not persisted:
            delete_raw = False
        payload = dict(result.model_dump(mode="json"))
        payload["quarantine_persisted"] = persisted
        return payload

    def _finalize_outcome(payload: dict[str, object]) -> dict[str, object]:
        nonlocal raw_deleted
        if delete_raw:
            try:
                eff_storage.delete_object("raw", safe_key)
                raw_deleted = True
            except Exception:
                raw_deleted = False
                if eff_audit is not None:
                    with suppress(Exception):
                        eff_audit.write_records(
                            [
                                AuditRecord(
                                    action="raw_object_delete",
                                    tag_category="object",
                                    hashed_case_id=str(
                                        payload.get(
                                            "hashed_case_id",
                                            _safe_case_id_for_object(key, safe_key),
                                        )
                                    ),
                                    outcome=PipelineStatus.QUARANTINE,
                                    quarantine_reason=QuarantineReason.VALIDATION_FAILED,
                                    profile_version=eff_profile_version,
                                )
                            ]
                        )
        payload["raw_deleted"] = raw_deleted
        return payload

    eff_q_store: QuarantineQueueSink | None = quarantine_store
    try:
        profile = load_profile(Path(profile_path))
        eff_profile_version = f"{profile.profile_id}@{profile.version}"
        require_pg = mapping.get("MEDDEID_PERSISTENCE_MODE", "").strip().lower() == "postgres"
        if eff_audit is None:
            try:
                eff_audit = build_audit_sink_from_env(
                    Path(audit_log_path),
                    env=mapping,
                    require_postgres=require_pg,
                )
            except Exception:
                hashed_id = _safe_case_id_for_object(key, safe_key)
                result = evaluate_quarantine_gate(
                    hashed_id,
                    profile,
                    [QuarantineReason.AUDIT_WRITE_FAILED],
                )
                return _finalize_outcome(_finish_quarantine(result, eff_q_store))

        if eff_q_store is None:
            eff_q_store = build_quarantine_store_from_env(env=mapping)

        def _quarantine_corrupt() -> dict[str, object]:
            hashed_id = _safe_case_id_for_object(key, safe_key)
            reasons = [QuarantineReason.CORRUPT_INPUT]
            result = evaluate_quarantine_gate(hashed_id, profile, reasons)
            audit = [
                AuditRecord(
                    action="ingest_object_read",
                    tag_category="object",
                    hashed_case_id=hashed_id,
                    outcome=PipelineStatus.QUARANTINE,
                    quarantine_reason=QuarantineReason.CORRUPT_INPUT,
                    profile_version=eff_profile_version,
                )
            ]
            try:
                assert eff_audit is not None
                eff_audit.write_records(audit)
            except Exception:
                result = evaluate_quarantine_gate(
                    hashed_id,
                    profile,
                    [*reasons, QuarantineReason.AUDIT_WRITE_FAILED],
                )
            return _finish_quarantine(result, eff_q_store)

        try:
            raw_bytes = eff_storage.get_object("raw", safe_key)
        except Exception:
            return _finalize_outcome(_quarantine_corrupt())

        modality: str | None = None
        try:
            hdr = dcmread(io.BytesIO(raw_bytes), stop_before_pixels=True)
            modality = str(hdr.get("Modality", "")).strip().upper() or None
            ds = dcmread(io.BytesIO(raw_bytes))
        except Exception:
            return _finalize_outcome(_quarantine_corrupt())

        resolved_req = (
            ocr_mode if ocr_mode is not None else mapping.get("MEDDEID_OCR_MODE", "rapidocr")
        ).strip().lower()
        engine: OcrEngine
        if resolved_req == "noop" and not _is_noop_allowed(mapping, allow_noop_ocr):
            engine = _FailingOcrEngine(OcrEngineConfigError("noop OCR mode is disabled in worker"))
        else:
            try:
                engine, _ = build_ocr_engine_from_env(
                    mode=ocr_mode,
                    onnx_model_path=onnx_model_path,
                    env=mapping,
                    modality=modality,
                )
            except OcrEngineConfigError as exc:
                engine = _FailingOcrEngine(exc)

        clean_ds, result, audits = run_deid_pipeline(
            ds,
            key,
            profile,
            engine,
            strict_full_image=strict_full_image,
            run_dciodvfy=run_dciodvfy,
        )

        # Audit-Before-Emit: if audit persistence fails, block clean emission.
        try:
            eff_audit.write_records(audits)
        except Exception:
            updated_reasons = [*result.reasons, QuarantineReason.AUDIT_WRITE_FAILED]
            result = evaluate_quarantine_gate(result.hashed_case_id, profile, updated_reasons)
            return _finalize_outcome(_finish_quarantine(result, eff_q_store))

        if result.status is PipelineStatus.QUARANTINE or clean_ds is None:
            return _finalize_outcome(_finish_quarantine(result, eff_q_store))

        try:
            buf = io.BytesIO()
            dcmwrite(buf, clean_ds, enforce_file_format=True)
            eff_storage.put_object(
                "clean",
                f"{result.hashed_case_id}.dcm",
                buf.getvalue(),
                content_type="application/dicom",
            )
        except Exception:
            result = evaluate_quarantine_gate(
                result.hashed_case_id,
                profile,
                [QuarantineReason.VALIDATION_FAILED],
            )
            try:
                eff_audit.write_records(
                    [
                        AuditRecord(
                            action="clean_object_write",
                            tag_category="object",
                            hashed_case_id=result.hashed_case_id,
                            outcome=PipelineStatus.QUARANTINE,
                            quarantine_reason=QuarantineReason.VALIDATION_FAILED,
                            profile_version=eff_profile_version,
                        )
                    ]
                )
            except Exception:
                result = evaluate_quarantine_gate(
                    result.hashed_case_id,
                    profile,
                    [QuarantineReason.VALIDATION_FAILED, QuarantineReason.AUDIT_WRITE_FAILED],
                )
            return _finalize_outcome(_finish_quarantine(result, eff_q_store))

        return _finalize_outcome(dict(result.model_dump(mode="json")))
    except Exception:
        # Preserve raw object on unexpected failure when quarantine was not persisted.
        raise


@celery_app.task(name="meddeid_vn.deidentify_object")  # type: ignore[untyped-decorator]
def deidentify_object_task(
    raw_object_key: str,
    profile_path: str = "profiles/vn_strict_v1.yaml",
    audit_log_path: str = "data/output/audit.jsonl",
    storage_root: str = "data/storage",
    ocr_mode: OcrMode | None = None,
    strict_full_image: bool = False,
    run_dciodvfy: bool = False,
    onnx_model_path: str | None = None,
) -> dict[str, object]:
    """Celery task wrapper accepting only an opaque raw object key (never DICOM bytes)."""
    return execute_deid_object_job(
        raw_object_key=raw_object_key,
        profile_path=profile_path,
        audit_log_path=audit_log_path,
        storage_root=storage_root,
        ocr_mode=ocr_mode,
        strict_full_image=strict_full_image,
        run_dciodvfy=run_dciodvfy,
        onnx_model_path=onnx_model_path,
    )
