"""Celery + Redis tasks running fail-closed MedDeID-VN Stages 1-6."""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path
from typing import Literal

from celery import Celery  # type: ignore[import-untyped]

from meddeid_vn.audit import build_audit_sink_from_env, process_dicom_file
from meddeid_vn.config import load_profile
from meddeid_vn.crypto import InvalidProjectKeyError, validate_project_key
from meddeid_vn.pixel import OcrDetection, OcrEngine, RapidOcrAdapter

DEFAULT_REDIS_URL = "redis://redis:6379/0"


class _NoOpOcrEngine:
    def detect(self, frame: object) -> list[OcrDetection]:
        return []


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
    ocr_mode: Literal["rapidocr", "noop"] = "rapidocr",
    strict_full_image: bool = False,
    run_dciodvfy: bool = False,
    env: Mapping[str, str] | None = None,
) -> dict[str, object]:
    """Execute one fail-closed DICOM de-identification job and return PHI-free JSON."""
    mapping = env if env is not None else os.environ
    profile = load_profile(Path(profile_path))

    raw_key = mapping.get("MEDDEID_K_PROJECT", "").strip()
    try:
        key = validate_project_key(raw_key.encode("utf-8"))
    except InvalidProjectKeyError:
        key = b""

    engine: OcrEngine = RapidOcrAdapter() if ocr_mode == "rapidocr" else _NoOpOcrEngine()
    sink = build_audit_sink_from_env(Path(audit_log_path), env=mapping)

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
    ocr_mode: Literal["rapidocr", "noop"] = "rapidocr",
    strict_full_image: bool = False,
    run_dciodvfy: bool = False,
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
    )
