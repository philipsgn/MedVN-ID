"""pynetdicom C-STORE receiver enforcing Stages 1-6 fail-closed audit-before-emit."""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from pydicom import dcmwrite
from pydicom.dataset import Dataset, FileMetaDataset

from meddeid_vn.audit import AuditSink, build_audit_sink_from_env
from meddeid_vn.config import ProfileConfig, load_profile
from meddeid_vn.crypto import load_project_key
from meddeid_vn.models import PipelineStatus
from meddeid_vn.pixel import (
    OcrDetection,
    OcrEngine,
    OcrEngineConfigError,
    OcrMode,
    build_ocr_engine_from_env,
)
from meddeid_vn.quarantine import run_deid_pipeline

CSTORE_STATUS_SUCCESS = 0x0000
CSTORE_STATUS_FAILURE = 0xC000


class _FailingOcrEngine:
    """Propagates OCR initialization errors into Stage 3 fail-closed quarantine."""

    def __init__(self, exc: Exception) -> None:
        self._exc = exc

    def detect(self, frame: object) -> list[OcrDetection]:
        raise self._exc


def resolve_listener_ocr_engine(
    modality: str | None = None,
    env: Mapping[str, str] | None = None,
) -> tuple[OcrEngine, OcrMode]:
    """Resolve modality-aware OCR engine for C-STORE listener; always forbids noop."""
    mapping = env if env is not None else os.environ
    raw_mode = mapping.get("MEDDEID_OCR_MODE", "rapidocr").strip().lower() or "rapidocr"
    if raw_mode == "noop":
        raise OcrEngineConfigError("noop OCR mode is disabled for C-STORE listener")
    return build_ocr_engine_from_env(modality=modality, env=mapping)


def handle_cstore_dataset(
    ds: Dataset,
    file_meta: FileMetaDataset,
    output_dir: Path | str,
    quarantine_dir: Path | str,
    audit_sink: AuditSink,
    key: bytes,
    profile: ProfileConfig,
    ocr_engine: OcrEngine,
    strict_full_image: bool = False,
) -> int:
    """Process one received C-STORE dataset fail-closed; returns DIMSE status code."""
    ds.file_meta = file_meta
    clean_ds, result, audits = run_deid_pipeline(
        ds,
        key,
        profile,
        ocr_engine,
        strict_full_image=strict_full_image,
    )

    try:
        audit_sink.write_records(audits)
    except Exception:
        return CSTORE_STATUS_FAILURE

    if result.status is PipelineStatus.QUARANTINE or clean_ds is None:
        q_dir = Path(quarantine_dir)
        q_dir.mkdir(parents=True, exist_ok=True)
        (q_dir / f"{result.hashed_case_id}.quarantine.json").write_text(
            result.model_dump_json(indent=2),
            encoding="utf-8",
        )
        return CSTORE_STATUS_SUCCESS

    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    dcmwrite(out_dir / f"{result.hashed_case_id}.dcm", clean_ds, enforce_file_format=True)
    return CSTORE_STATUS_SUCCESS


def start_listener(
    host: str = "0.0.0.0",
    port: int = 11112,
    ae_title: str = "MEDDEID_VN",
    profile_path: Path | str = "profiles/vn_strict_v1.yaml",
    output_dir: Path | str = "data/output/clean",
    quarantine_dir: Path | str = "data/quarantine",
    audit_log: Path | str = "logs/cstore_audit.jsonl",
) -> None:
    """Start blocking pynetdicom C-STORE SCP listener."""
    from pynetdicom import AE, StoragePresentationContexts, evt

    profile = load_profile(profile_path)
    key = load_project_key()
    sink = build_audit_sink_from_env(Path(audit_log))
    # Fail fast on startup if listener is configured with noop or invalid OCR config.
    resolve_listener_ocr_engine(modality="CR")

    def _on_store(event: Any) -> int:
        modality = str(event.dataset.get("Modality", "")).strip().upper()
        ocr_engine: OcrEngine
        try:
            ocr_engine, _ = resolve_listener_ocr_engine(modality=modality)
        except OcrEngineConfigError as exc:
            ocr_engine = _FailingOcrEngine(exc)
        return handle_cstore_dataset(
            ds=event.dataset,
            file_meta=event.file_meta,
            output_dir=output_dir,
            quarantine_dir=quarantine_dir,
            audit_sink=sink,
            key=key,
            profile=profile,
            ocr_engine=ocr_engine,
        )

    ae = AE(ae_title=ae_title)
    ae.supported_contexts = StoragePresentationContexts
    ae.start_server((host, port), block=True, evt_handlers=[(evt.EVT_C_STORE, _on_store)])


if __name__ == "__main__":
    start_listener(
        host=os.environ.get("MEDDEID_LISTEN_HOST", "0.0.0.0"),
        port=int(os.environ.get("MEDDEID_LISTEN_PORT", "11112")),
    )
