"""Stage 6: PHI-free audit sinks, fail-closed file emission, and batch summary reporting."""

from __future__ import annotations

import importlib
import os
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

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


AUDIT_TABLE_DDL = """
CREATE TABLE IF NOT EXISTS meddeid_audit_log (
    id BIGSERIAL PRIMARY KEY,
    timestamp_utc TIMESTAMPTZ NOT NULL,
    action TEXT NOT NULL,
    tag_category TEXT NOT NULL,
    hashed_case_id TEXT NOT NULL,
    outcome TEXT NOT NULL,
    quarantine_reason TEXT,
    profile_version TEXT NOT NULL
)
""".strip()

_AUDIT_INSERT_SQL = """
INSERT INTO meddeid_audit_log (
    timestamp_utc,
    action,
    tag_category,
    hashed_case_id,
    outcome,
    quarantine_reason,
    profile_version
) VALUES (%s, %s, %s, %s, %s, %s, %s)
""".strip()


class JsonlAuditSink:
    """Append-only JSONL audit sink writing structured PHI-free AuditRecord rows."""

    def __init__(self, path: Path | str) -> None:
        self._path = Path(path)

    def write_records(self, records: Sequence[AuditRecord]) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with self._path.open("a", encoding="utf-8") as handle:
            for record in records:
                handle.write(record.model_dump_json() + "\n")


class PostgresAuditSink:
    """PostgreSQL audit sink storing strictly PHI-free AuditRecord rows."""

    def __init__(
        self,
        dsn: str,
        connection_factory: Callable[[str], Any] | None = None,
        auto_ensure_schema: bool = True,
    ) -> None:
        clean_dsn = dsn.strip()
        if not clean_dsn:
            raise ValueError("PostgreSQL DSN must not be empty")
        self._dsn = clean_dsn
        self._connection_factory = connection_factory
        self._auto_ensure_schema = auto_ensure_schema
        self._schema_ready = False

    def _connect(self) -> Any:
        if self._connection_factory is not None:
            return self._connection_factory(self._dsn)
        psycopg_mod = importlib.import_module("psycopg")
        return psycopg_mod.connect(self._dsn)

    def write_records(self, records: Sequence[AuditRecord]) -> None:
        if not records:
            return
        now_utc = datetime.now(UTC)
        try:
            with self._connect() as conn:
                ensure_now = self._auto_ensure_schema and not self._schema_ready
                with conn.cursor() as cur:
                    if ensure_now:
                        cur.execute(AUDIT_TABLE_DDL)
                    for record in records:
                        reason_val = (
                            record.quarantine_reason.value
                            if record.quarantine_reason is not None
                            else None
                        )
                        cur.execute(
                            _AUDIT_INSERT_SQL,
                            (
                                now_utc,
                                record.action,
                                record.tag_category,
                                record.hashed_case_id,
                                record.outcome.value,
                                reason_val,
                                record.profile_version,
                            ),
                        )
                conn.commit()
                if ensure_now:
                    self._schema_ready = True
        except Exception:
            # Never echo DSN credentials or exception payloads carrying connection info.
            raise AuditWriteError("PostgreSQL audit write failed") from None


def build_audit_sink_from_env(
    fallback_jsonl_path: Path | str,
    env: Mapping[str, str] | None = None,
) -> AuditSink:
    """Return PostgresAuditSink when MEDDEID_DATABASE_URL is set, else JsonlAuditSink."""
    mapping = env if env is not None else os.environ
    dsn = mapping.get("MEDDEID_DATABASE_URL", "").strip()
    if dsn:
        return PostgresAuditSink(dsn)
    return JsonlAuditSink(fallback_jsonl_path)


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
