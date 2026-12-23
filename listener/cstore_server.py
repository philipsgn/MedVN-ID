"""pynetdicom C-STORE receiver enforcing Stages 1-6 fail-closed audit-before-emit."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from pydicom import dcmwrite
from pydicom.dataset import Dataset, FileMetaDataset

from meddeid_vn.audit import AuditSink, JsonlAuditSink
from meddeid_vn.config import ProfileConfig, load_profile
from meddeid_vn.crypto import load_project_key
from meddeid_vn.models import PipelineStatus
from meddeid_vn.pixel import OcrEngine, RapidOcrAdapter
from meddeid_vn.quarantine import run_deid_pipeline

CSTORE_STATUS_SUCCESS = 0x0000
CSTORE_STATUS_FAILURE = 0xC000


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
    sink = JsonlAuditSink(audit_log)
    ocr_engine = RapidOcrAdapter()

    def _on_store(event: Any) -> int:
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
