"""Stage 6: PHI-free audit sinks, fail-closed file emission, and batch summary reporting."""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from pathlib import Path
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field
from pydicom import dcmread, dcmwrite

from meddeid_vn.config import ProfileConfig
from meddeid_vn.crypto import InvalidProjectKeyError, hash_case_id, validate_project_key
from meddeid_vn.models import AuditRecord, PipelineResult, PipelineStatus, QuarantineReason
from meddeid_vn.pixel import OcrEngine
from meddeid_vn.quarantine import evaluate_quarantine_gate, run_deid_pipeline


class AuditWriteError(RuntimeError):
    """Raised when emitting PHI-free audit records fails."""


class AuditSink(Protocol):
    """Protocol for PHI-free audit sinks (JSONL locally, PostgreSQL in service stack)."""

    def write_records(self, records: Sequence[AuditRecord]) -> None: ...


class JsonlAuditSink:
    """Append-only JSONL audit sink writing structured PHI-free AuditRecord rows."""

    def __init__(self, path: Path | str) -> None:
        self._path = Path(path)

    def write_records(self, records: Sequence[AuditRecord]) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with self._path.open("a", encoding="utf-8") as handle:
            for record in records:
                handle.write(record.model_dump_json() + "\n")


class BatchSummary(BaseModel):
    """Aggregate PHI-free batch processing report."""

    model_config = ConfigDict(extra="forbid")

    profile_version: str
    total_files: int = Field(ge=0)
    clean_count: int = Field(ge=0)
    quarantine_count: int = Field(ge=0)
    reason_counts: dict[str, int] = Field(default_factory=dict)


def _write_quarantine_manifest(quarantine_dir: Path, result: PipelineResult) -> None:
    quarantine_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = quarantine_dir / f"{result.hashed_case_id}.quarantine.json"
    manifest_path.write_text(result.model_dump_json(indent=2), encoding="utf-8")


def _safe_case_id_for_corrupt(key: bytes, input_path: Path) -> str:
    try:
        valid_key = validate_project_key(key)
    except InvalidProjectKeyError:
        return "case_corrupt_unkeyed"
    return hash_case_id(valid_key, f"corrupt:{input_path.name}")


def process_dicom_file(
    input_path: Path | str,
    output_dir: Path | str,
    quarantine_dir: Path | str,
    audit_sink: AuditSink,
    key: bytes,
    profile: ProfileConfig,
    ocr_engine: OcrEngine,
    strict_full_image: bool = False,
    run_dciodvfy: bool = False,
) -> PipelineResult:
    """Process one DICOM file fail-closed: audit write MUST succeed before clean emit."""
    src = Path(input_path)
    clean_dir = Path(output_dir)
    q_dir = Path(quarantine_dir)
    profile_version = f"{profile.profile_id}@{profile.version}"

    try:
        ds = dcmread(src)
    except Exception:
        hashed_id = _safe_case_id_for_corrupt(key, src)
        result = evaluate_quarantine_gate(hashed_id, profile, [QuarantineReason.CORRUPT_INPUT])
        corrupt_audit = [
            AuditRecord(
                action="ingest_read",
                tag_category="file",
                hashed_case_id=hashed_id,
                outcome=PipelineStatus.QUARANTINE,
                quarantine_reason=QuarantineReason.CORRUPT_INPUT,
                profile_version=profile_version,
            )
        ]
        try:
            audit_sink.write_records(corrupt_audit)
        except Exception:
            result = evaluate_quarantine_gate(
                hashed_id,
                profile,
                [QuarantineReason.CORRUPT_INPUT, QuarantineReason.AUDIT_WRITE_FAILED],
            )
        _write_quarantine_manifest(q_dir, result)
        return result

    clean_ds, result, audits = run_deid_pipeline(
        ds,
        key,
        profile,
        ocr_engine,
        strict_full_image=strict_full_image,
        run_dciodvfy=run_dciodvfy,
    )

    try:
        audit_sink.write_records(audits)
    except Exception:
        updated_reasons = [*result.reasons, QuarantineReason.AUDIT_WRITE_FAILED]
        result = evaluate_quarantine_gate(result.hashed_case_id, profile, updated_reasons)
        _write_quarantine_manifest(q_dir, result)
        return result

    if result.status is PipelineStatus.QUARANTINE or clean_ds is None:
        _write_quarantine_manifest(q_dir, result)
        return result

    clean_dir.mkdir(parents=True, exist_ok=True)
    clean_path = clean_dir / f"{result.hashed_case_id}.dcm"
    dcmwrite(clean_path, clean_ds, enforce_file_format=True)
    return result


def export_batch_report(
    results: Sequence[PipelineResult],
    output_path: Path | str,
    profile_version: str,
) -> BatchSummary:
    """Summarize batch outcomes into a PHI-free JSON report."""
    reason_counter: Counter[str] = Counter()
    clean_count = 0
    quarantine_count = 0
    for item in results:
        if item.status is PipelineStatus.CLEAN:
            clean_count += 1
        else:
            quarantine_count += 1
            for reason in item.reasons:
                reason_counter[reason.value] += 1

    summary = BatchSummary(
        profile_version=profile_version,
        total_files=len(results),
        clean_count=clean_count,
        quarantine_count=quarantine_count,
        reason_counts=dict(sorted(reason_counter.items())),
    )
    out_path = Path(output_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(summary.model_dump_json(indent=2), encoding="utf-8")
    return summary
