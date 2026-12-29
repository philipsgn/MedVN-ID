"""FastAPI backend with strict in-memory 15-minute auto-delete TTL (synthetic demo only)."""

from __future__ import annotations

import asyncio
import datetime as dt
import hashlib
import hmac
import io
import json
import math
import os
import re
import secrets
import threading
import time
import uuid
import zipfile
from collections import Counter, OrderedDict, deque
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager, suppress
from email.parser import BytesParser
from email.policy import default as email_default_policy
from pathlib import Path
from typing import Any, Literal

import anyio
import numpy as np
from fastapi import FastAPI, File, HTTPException, Query, Request, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from PIL import Image
from pydantic import BaseModel, ConfigDict
from pydicom import dcmread, dcmwrite
from pydicom.dataset import Dataset

from benchmarks.synthetic_burnin import generate_burnin_dicom
from meddeid_vn.config import DISCLAIMER_BANNER, ProfileConfig, load_profile
from meddeid_vn.crypto import (
    InvalidProjectKeyError,
    derive_date_shift_days,
    hash_case_id,
    load_project_key,
)
from meddeid_vn.models import AuditRecord, PipelineResult, PipelineStatus, QuarantineReason
from meddeid_vn.pixel import (
    DEFAULT_ONNX_CONF_THRESHOLD,
    OcrEngineConfigError,
    OcrMode,
    build_ocr_engine,
    build_ocr_engine_from_env,
)
from meddeid_vn.quarantine import evaluate_quarantine_gate, run_deid_pipeline
from meddeid_vn.storage import StorageSink, StorageWriteError, build_storage_sink_from_env

DEFAULT_TTL_SECONDS = 900
DEFAULT_MAX_UPLOAD_MB = 50
DEFAULT_MAX_BATCH_FILES = 16
DEFAULT_MAX_BATCH_UPLOAD_MB = 100
DEFAULT_MAX_STORE_ENTRIES = 64
DEFAULT_MAX_STORE_MB = 256
DEFAULT_MAX_JOB_RECORDS = 256
DEFAULT_MAX_DECODED_PIXELS = 25_000_000
DEFAULT_MAX_DECODED_FRAMES = 256
DEFAULT_MAX_CONCURRENT_OCR = 2
DEFAULT_OCR_TIMEOUT_SECONDS = 120.0
UPLOAD_CHUNK_BYTES = 65_536
DEFAULT_PROFILE_PATH = Path("profiles/vn_strict_v1.yaml")
DEFAULT_STORAGE_ROOT = Path("data/storage")
DEFAULT_BENCHMARK_JSON = Path("data/output/benchmarks/latest_report.json")
DEFAULT_RISK_JSON = Path("data/output/benchmarks/risk_verification.json")
DEFAULT_TCIA_2D_JSON = Path("data/output/benchmarks/tcia_2d_e2e.json")
DEFAULT_CORS_ORIGINS = (
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:4173",
    "http://127.0.0.1:4173",
    "http://localhost:8000",
)


ReviewReasonCode = Literal[
    "manual_review_verified",
    "manual_review_approved",
    "manual_review_rejected",
    "manual_reject_3d",
    "manual_reject_phi",
    "manual_review",
]


class ReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["approve", "reject"]
    reason_code: ReviewReasonCode


def _env_int(name: str, default: int, *, minimum: int = 1) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        return default
    return max(minimum, value)


def _env_float(name: str, default: float, *, minimum: float = 0.1) -> float:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        value = float(raw)
    except ValueError:
        return default
    return value if math.isfinite(value) and value >= minimum else default


def _estimate_json_bytes(obj: Any) -> int:
    try:
        return len(json.dumps(obj, separators=(",", ":")).encode("utf-8"))
    except Exception:
        return 0


class StoreCapacityError(ValueError):
    """Raised when a single case payload exceeds the store's maximum byte budget."""


def _safe_dicom_int(value: Any, default: int) -> int:
    if value is None:
        return default
    if isinstance(value, str) and not value.strip():
        return default
    return int(value)


class _UploadSizeLimitMiddleware:
    """ASGI guard rejecting oversized uploads before multipart parsing/spooling."""

    def __init__(
        self,
        app: Any,
        max_upload_bytes: int,
        max_batch_upload_bytes: int | None = None,
    ) -> None:
        self._app = app
        self._limits = {
            "/deidentify": max(1, max_upload_bytes),
            "/jobs/deidentify": max(1, max_upload_bytes),
            "/deidentify/batch": max(
                1,
                max_batch_upload_bytes if max_batch_upload_bytes is not None else max_upload_bytes,
            ),
        }

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope.get("type") != "http" or scope.get("method") != "POST":
            await self._app(scope, receive, send)
            return
        limit = self._limits.get(str(scope.get("path", "")))
        if limit is None:
            await self._app(scope, receive, send)
            return

        for raw_k, raw_v in scope.get("headers", ()):
            if raw_k.lower() == b"content-length":
                try:
                    if int(raw_v.decode("ascii").strip()) > limit:
                        await self._send_413(send)
                        return
                except ValueError:
                    pass

        received_bytes = 0
        buffered_messages: list[dict[str, Any]] = []
        while True:
            msg = await receive()
            if msg.get("type") != "http.request":
                buffered_messages.append(msg)
                break
            body = msg.get("body", b"")
            received_bytes += len(body)
            if received_bytes > limit:
                await self._send_413(send)
                return
            buffered_messages.append(msg)
            if not msg.get("more_body", False):
                break

        idx = 0

        async def _replay_receive() -> dict[str, Any]:
            nonlocal idx
            if idx < len(buffered_messages):
                msg = buffered_messages[idx]
                idx += 1
                return msg
            return {"type": "http.disconnect"}

        await self._app(scope, _replay_receive, send)

    @staticmethod
    async def _send_413(send: Any) -> None:
        payload = json.dumps({"detail": "Upload exceeds maximum allowed size"}).encode("utf-8")
        await send(
            {
                "type": "http.response.start",
                "status": 413,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(payload)).encode("ascii")),
                ],
            }
        )
        await send({"type": "http.response.body", "body": payload})


class InMemoryCaseStore:
    """Thread-safe ephemeral store enforcing active TTL and LRU entry/byte caps."""

    def __init__(
        self,
        ttl_seconds: float = DEFAULT_TTL_SECONDS,
        clock: Callable[[], float] = time.monotonic,
        max_entries: int = DEFAULT_MAX_STORE_ENTRIES,
        max_total_bytes: int = DEFAULT_MAX_STORE_MB * 1024 * 1024,
    ) -> None:
        self._ttl = ttl_seconds
        self._clock = clock
        self._max_entries = max(1, max_entries)
        self._max_total_bytes = max(1, max_total_bytes)
        self._lock = threading.RLock()
        self._meta: OrderedDict[str, tuple[float, int]] = OrderedDict()
        self._clean: dict[str, bytes] = {}
        self._previews: dict[str, tuple[bytes, bytes]] = {}
        self._diffs: dict[str, dict[str, Any]] = {}
        self._quarantine: dict[str, PipelineResult] = {}
        self._case_audits: dict[str, list[AuditRecord]] = {}
        self._batch_audits: dict[str, list[AuditRecord]] = {}
        self._review_audits: deque[tuple[float, int, AuditRecord]] = deque()
        self._batches: OrderedDict[str, tuple[float, int, bytes, str]] = OrderedDict()
        self._batch_bytes = 0
        self._review_bytes = 0
        self._total_bytes = 0

    def _drop_case_locked(self, case_id: str) -> None:
        meta = self._meta.pop(case_id, None)
        if meta is not None:
            self._total_bytes = max(0, self._total_bytes - meta[1])
        self._clean.pop(case_id, None)
        self._previews.pop(case_id, None)
        self._diffs.pop(case_id, None)
        self._quarantine.pop(case_id, None)
        self._case_audits.pop(case_id, None)

    def _used_bytes_locked(self) -> int:
        return self._total_bytes + self._review_bytes + self._batch_bytes

    def _drop_batch_locked(self, batch_id: str) -> None:
        entry = self._batches.pop(batch_id, None)
        if entry is not None:
            self._batch_bytes = max(0, self._batch_bytes - entry[1])
        self._batch_audits.pop(batch_id, None)

    def _evict_expired_locked(self, *, protect_batch_id: str | None = None) -> None:
        now = self._clock()
        expired = [cid for cid, (ts, _) in self._meta.items() if (now - ts) >= self._ttl]
        for cid in expired:
            self._drop_case_locked(cid)
        expired_batches = [
            bid for bid, (ts, _, _, _) in self._batches.items() if (now - ts) >= self._ttl
        ]
        for bid in expired_batches:
            self._drop_batch_locked(bid)
        while self._review_audits and (now - self._review_audits[0][0]) >= self._ttl:
            _, r_bytes, _ = self._review_audits.popleft()
            self._review_bytes = max(0, self._review_bytes - r_bytes)
        max_reviews = self._max_entries * 4
        while len(self._review_audits) > max_reviews:
            _, r_bytes, _ = self._review_audits.popleft()
            self._review_bytes = max(0, self._review_bytes - r_bytes)
        # Shed oldest review audit logs before evicting active clean/quarantine/batch entries.
        while self._review_audits and self._used_bytes_locked() > self._max_total_bytes:
            _, r_bytes, _ = self._review_audits.popleft()
            self._review_bytes = max(0, self._review_bytes - r_bytes)
        # Unified entry cap: len(_meta) + len(_batches) <= _max_entries.
        while (len(self._meta) + len(self._batches)) > self._max_entries or (
            self._used_bytes_locked() > self._max_total_bytes
        ):
            evicted = False
            if self._meta:
                oldest_cid = next(iter(self._meta))
                self._drop_case_locked(oldest_cid)
                evicted = True
            elif self._batches:
                for bid in list(self._batches.keys()):
                    if bid != protect_batch_id:
                        self._drop_batch_locked(bid)
                        evicted = True
                        break
            if not evicted:
                break

    def evict_expired(self) -> None:
        with self._lock:
            self._evict_expired_locked()

    def _record_size(
        self,
        dcm_bytes: bytes | None,
        before_png: bytes | None,
        after_png: bytes | None,
        diff_summary: dict[str, Any] | None,
        result: PipelineResult | None,
        audits: list[AuditRecord],
    ) -> int:
        size = len(dcm_bytes) if dcm_bytes is not None else 0
        if before_png is not None:
            size += len(before_png)
        if after_png is not None:
            size += len(after_png)
        if diff_summary is not None:
            size += _estimate_json_bytes(diff_summary)
        if result is not None:
            size += _estimate_json_bytes(result.model_dump())
        for rec in audits:
            size += _estimate_json_bytes(rec.model_dump())
        return size

    def _touch_locked(self, case_id: str) -> None:
        if case_id in self._meta:
            self._meta.move_to_end(case_id)

    def put_clean(
        self,
        case_id: str,
        dcm_bytes: bytes,
        audits: list[AuditRecord],
        before_png: bytes | None = None,
        after_png: bytes | None = None,
        diff_summary: dict[str, Any] | None = None,
    ) -> None:
        with self._lock:
            has_previews = before_png is not None and after_png is not None
            entry_bytes = self._record_size(
                dcm_bytes,
                before_png if has_previews else None,
                after_png if has_previews else None,
                diff_summary,
                None,
                audits,
            )
            if entry_bytes > self._max_total_bytes:
                raise StoreCapacityError("Clean case exceeds maximum in-memory store byte budget")
            self._drop_case_locked(case_id)
            now = self._clock()
            self._clean[case_id] = dcm_bytes
            if has_previews and before_png is not None and after_png is not None:
                self._previews[case_id] = (before_png, after_png)
            if diff_summary is not None:
                self._diffs[case_id] = diff_summary
            self._case_audits[case_id] = list(audits)
            self._meta[case_id] = (now, entry_bytes)
            self._total_bytes += entry_bytes
            self._evict_expired_locked()

    def put_quarantine(
        self,
        result: PipelineResult,
        audits: list[AuditRecord],
        diff_summary: dict[str, Any] | None = None,
    ) -> None:
        with self._lock:
            case_id = result.hashed_case_id
            entry_bytes = self._record_size(None, None, None, diff_summary, result, audits)
            if entry_bytes > self._max_total_bytes:
                # Keep minimal quarantine metadata without evicting healthy entries.
                diff_summary = None
                entry_bytes = self._record_size(None, None, None, None, result, audits)
            if entry_bytes > self._max_total_bytes:
                return
            self._drop_case_locked(case_id)
            now = self._clock()
            self._quarantine[case_id] = result
            if diff_summary is not None:
                self._diffs[case_id] = diff_summary
            self._case_audits[case_id] = list(audits)
            self._meta[case_id] = (now, entry_bytes)
            self._total_bytes += entry_bytes
            self._evict_expired_locked()

    def get_clean(self, case_id: str) -> bytes | None:
        with self._lock:
            self._evict_expired_locked()
            data = self._clean.get(case_id)
            if data is not None:
                self._touch_locked(case_id)
            return data

    def get_preview(self, case_id: str, stage: Literal["before", "after"]) -> bytes | None:
        with self._lock:
            self._evict_expired_locked()
            entry = self._previews.get(case_id)
            if entry is None:
                return None
            self._touch_locked(case_id)
            return entry[0] if stage == "before" else entry[1]

    def get_audits(self, case_id: str) -> list[AuditRecord]:
        with self._lock:
            self._evict_expired_locked()
            if case_id in self._case_audits:
                return list(self._case_audits[case_id])
            return list(self._batch_audits.get(case_id, ()))

    def list_quarantined(self) -> list[PipelineResult]:
        with self._lock:
            self._evict_expired_locked()
            return list(self._quarantine.values())

    def resolve_quarantined(
        self,
        case_id: str,
        decision: str,
        reason_code: str,
    ) -> PipelineResult | None:
        with self._lock:
            self._evict_expired_locked()
            result = self._quarantine.get(case_id)
            if result is None:
                return None
            self._drop_case_locked(case_id)
            now = self._clock()
            rec = AuditRecord(
                action=f"manual_review_{decision}",
                tag_category=reason_code,
                hashed_case_id=case_id,
                outcome=PipelineStatus.QUARANTINE,
                quarantine_reason=result.reasons[0] if result.reasons else None,
                profile_version=result.profile_version,
            )
            r_bytes = _estimate_json_bytes(rec.model_dump())
            self._review_audits.append((now, r_bytes, rec))
            self._review_bytes += r_bytes
            self._evict_expired_locked()
            return result

    def put_batch(
        self,
        batch_id: str,
        zip_bytes: bytes,
        access_token: str,
        audits: list[AuditRecord] | None = None,
    ) -> None:
        with self._lock:
            batch_audits = list(audits or [])
            audit_bytes = sum(_estimate_json_bytes(rec.model_dump()) for rec in batch_audits)
            entry_bytes = len(zip_bytes) + len(access_token.encode("utf-8")) + audit_bytes
            if entry_bytes > self._max_total_bytes:
                raise StoreCapacityError("Batch ZIP exceeds maximum in-memory store byte budget")
            self._drop_batch_locked(batch_id)
            now = self._clock()
            self._batches[batch_id] = (now, entry_bytes, zip_bytes, access_token)
            self._batch_audits[batch_id] = batch_audits
            self._batch_bytes += entry_bytes
            self._evict_expired_locked(protect_batch_id=batch_id)
            if batch_id not in self._batches:
                raise StoreCapacityError("Batch ZIP could not be retained in store")

    def get_batch(self, batch_id: str, access_token: str) -> bytes | None:
        with self._lock:
            self._evict_expired_locked()
            entry = self._batches.get(batch_id)
            if entry is None or not access_token:
                return None
            if not hmac.compare_digest(
                entry[3].encode("utf-8"),
                access_token.encode("utf-8"),
            ):
                return None
            self._batches.move_to_end(batch_id)
            return entry[2]

    def stats(self) -> dict[str, int]:
        with self._lock:
            self._evict_expired_locked()
            return {
                "entries": len(self._meta) + len(self._batches),
                "bytes": self._used_bytes_locked(),
                "max_entries": self._max_entries,
                "max_total_bytes": self._max_total_bytes,
                "clean_entries": len(self._clean),
                "quarantine_entries": len(self._quarantine),
                "batch_entries": len(self._batches),
            }


class _MetricsCollector:
    """Thread-safe aggregate PHI-free telemetry (zero identifiers, filenames, or OCR text)."""

    def __init__(self, max_samples: int = 512) -> None:
        self._lock = threading.Lock()
        self._total_processed = 0
        self._by_status: Counter[str] = Counter()
        self._by_modality: Counter[str] = Counter()
        self._by_reason: Counter[str] = Counter()
        self._by_ocr_mode: Counter[str] = Counter()
        self._private_tags_dropped = 0
        self._latencies_ms: deque[float] = deque(maxlen=max_samples)

    def record(
        self,
        *,
        status: PipelineStatus,
        modality: str,
        reasons: list[QuarantineReason],
        ocr_mode: str,
        private_tags_dropped: int,
        latency_ms: float,
    ) -> None:
        safe_mod = modality if modality in {"CR", "DX", "US", "XA", "RF", "MG", "SC", "OT"} else (
            "UNKNOWN" if not modality else "OTHER"
        )
        with self._lock:
            self._total_processed += 1
            self._by_status[status.value] += 1
            self._by_modality[safe_mod] += 1
            self._by_ocr_mode[ocr_mode] += 1
            for reason in reasons:
                self._by_reason[reason.value] += 1
            self._private_tags_dropped += max(0, int(private_tags_dropped))
            if math.isfinite(latency_ms) and latency_ms >= 0.0:
                self._latencies_ms.append(round(latency_ms, 2))

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            samples = sorted(self._latencies_ms)
            count = len(samples)
            if count > 0:
                p50 = samples[int(0.50 * (count - 1))]
                p95 = samples[int(0.95 * (count - 1))]
                max_ms = samples[-1]
            else:
                p50 = 0.0
                p95 = 0.0
                max_ms = 0.0
            return {
                "total_processed": self._total_processed,
                "by_status": dict(sorted(self._by_status.items())),
                "by_modality": dict(sorted(self._by_modality.items())),
                "by_quarantine_reason": dict(sorted(self._by_reason.items())),
                "total_private_tags_dropped": self._private_tags_dropped,
                "latency_ms": {
                    "samples": count,
                    "p50": p50,
                    "p95": p95,
                    "max": max_ms,
                },
            }


def _render_png_preview(ds: Dataset, max_side: int = 720) -> bytes | None:
    try:
        arr = np.asarray(ds.pixel_array)
        spp = int(ds.get("SamplesPerPixel", 1))
        frame = arr[0] if arr.ndim == 4 or (arr.ndim == 3 and spp == 1) else arr
        if frame.dtype != np.uint8:
            f32 = frame.astype(np.float32)
            lo = float(np.min(f32))
            hi = float(np.max(f32))
            if hi <= lo:
                u8 = np.zeros(f32.shape, dtype=np.uint8)
            else:
                u8 = np.clip((f32 - lo) * (255.0 / (hi - lo)), 0.0, 255.0).astype(np.uint8)
        else:
            u8 = frame
        img = Image.fromarray(u8, mode="RGB" if u8.ndim == 3 and u8.shape[2] == 3 else "L")
        if max(img.size) > max_side:
            img.thumbnail((max_side, max_side))
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue()
    except Exception:
        return None


def _build_diff_summary(
    orig_ds: Dataset,
    clean_ds: Dataset | None,
    key: bytes,
    profile: ProfileConfig,
    before_arr: np.ndarray[Any, Any] | None = None,
    after_arr: np.ndarray[Any, Any] | None = None,
) -> dict[str, Any]:
    orig_tags = {elem.tag for elem in orig_ds.iterall()}
    orig_private = sum(1 for tag in orig_tags if tag.is_private)
    raw_pid = str(orig_ds.get("PatientID", "")).strip()
    date_shift: int | None = None
    if raw_pid:
        try:
            date_shift = derive_date_shift_days(
                key,
                raw_pid,
                profile.crypto.date_shift_min_days,
                profile.crypto.date_shift_max_days,
            )
        except InvalidProjectKeyError:
            date_shift = None

    rows = _safe_dicom_int(orig_ds.get("Rows"), 0)
    cols = _safe_dicom_int(orig_ds.get("Columns"), 0)
    frames = _safe_dicom_int(orig_ds.get("NumberOfFrames"), 1)
    modality = str(orig_ds.get("Modality", "")).strip().upper() or "UNKNOWN"

    if clean_ds is None:
        return {
            "modality": modality,
            "rows": rows,
            "columns": cols,
            "frames_processed": frames,
            "boxes_redacted": 0,
            "burned_in_annotation": "YES",
            "private_tags_dropped": 0,
            "private_tags_before": orig_private,
            "total_tags_dropped": 0,
            "retained_tags": 0,
            "pseudonymized_patient_id": None,
            "pseudonymized_accession": None,
            "date_shift_days": date_shift,
        }

    clean_tags = {elem.tag for elem in clean_ds.iterall()}
    dropped_tags = orig_tags - clean_tags
    private_dropped = sum(1 for tag in dropped_tags if tag.is_private)
    pixels_zeroed = 0
    if before_arr is not None and after_arr is not None and before_arr.shape == after_arr.shape:
        pixels_zeroed = int(np.count_nonzero((after_arr == 0) & (before_arr != 0)))

    return {
        "modality": modality,
        "rows": rows,
        "columns": cols,
        "frames_processed": frames,
        "pixels_zeroed": pixels_zeroed,
        "burned_in_annotation": str(clean_ds.get("BurnedInAnnotation", "YES")),
        "private_tags_dropped": private_dropped,
        "private_tags_before": orig_private,
        "total_tags_dropped": len(dropped_tags),
        "retained_tags": len(clean_tags),
        "pseudonymized_patient_id": str(clean_ds.get("PatientID", "")),
        "pseudonymized_accession": str(clean_ds.get("AccessionNumber", "")),
        "date_shift_days": date_shift,
    }


def _make_synthetic_demo_dicom() -> Dataset:
    """Create a deterministic 512x512 chest-phantom CR DICOM with synthetic VN burn-in text."""
    size = 512
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    cy, cx = size * 0.50, size * 0.50
    torso = ((xx - cx) / (size * 0.36)) ** 2 + ((yy - cy) / (size * 0.38)) ** 2 <= 1.0
    left_lung = ((xx - size * 0.38) / (size * 0.12)) ** 2 + (
        (yy - size * 0.46) / (size * 0.22)
    ) ** 2 <= 1.0
    right_lung = ((xx - size * 0.62) / (size * 0.12)) ** 2 + (
        (yy - size * 0.46) / (size * 0.22)
    ) ** 2 <= 1.0
    spine = np.abs(xx - cx) < size * 0.035

    phantom = np.full((size, size), 18.0, dtype=np.float32)
    phantom[torso] = 128.0 + 24.0 * np.sin(yy[torso] / 14.0)
    phantom[left_lung | right_lung] = 44.0 + 12.0 * np.sin(yy[left_lung | right_lung] / 10.0)
    phantom[torso & spine] = 178.0
    base = np.clip(phantom, 0.0, 255.0).astype(np.uint8)

    ds, _ = generate_burnin_dicom(
        base,
        split="eval",
        seed=42,
        spans_per_image=6,
        modality="CR",
    )
    # Include synthetic private tags to demonstrate Stage 1 stripping in the web UI.
    ds.add_new((0x0019, 0x0010), "LO", "SYNTH_VENDOR_DEMO")
    ds.add_new((0x0019, 0x1001), "LO", "DEMO_ONLY_PRIVATE_TAG")
    return ds


def _parse_dicom_date(value: Any) -> dt.date | None:
    raw = str(value or "").strip()
    if len(raw) != 8 or not raw.isdigit():
        return None
    try:
        return dt.date(int(raw[0:4]), int(raw[4:6]), int(raw[6:8]))
    except ValueError:
        return None


def _safe_modality_label(modality: str) -> str:
    norm = modality.strip().upper()
    if norm in {"CR", "DX", "US", "XA", "RF", "MG", "SC", "OT"}:
        return norm
    return "UNKNOWN" if not norm else "OTHER"


def _parse_in_memory_multipart_files(
    content_type: str,
    body: bytes,
    *,
    field_name: str = "files",
) -> list[bytes]:
    """Parse multipart/form-data file parts purely in memory (zero disk spooling)."""
    if "multipart/form-data" not in content_type.lower():
        raise ValueError("Expected multipart/form-data content type")
    header_bytes = f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode("latin-1")
    msg = BytesParser(policy=email_default_policy).parsebytes(header_bytes + body)
    if not msg.is_multipart():
        raise ValueError("Invalid multipart payload")
    items: list[bytes] = []
    for part in msg.iter_parts():
        if part.get_content_disposition() != "form-data":
            continue
        part_name = part.get_param("name", header="content-disposition")
        if isinstance(part_name, str) and part_name.lower() == "ocr_mode":
            raise ValueError("Engine selection is managed server-side")
        if part_name != field_name:
            continue
        payload = part.get_payload(decode=True)
        if isinstance(payload, bytes):
            items.append(payload)
    return items


def _compute_linkage_summary(
    pairs: list[tuple[Dataset, Dataset]],
) -> dict[str, Any]:
    """Compute aggregate PHI-free longitudinal linkage proof (no raw dates or hashes)."""
    unique_patients: set[str] = set()
    unique_studies: set[str] = set()
    patient_visits: dict[str, list[tuple[dt.date, dt.date]]] = {}

    for orig_ds, clean_ds in pairs:
        clean_pid = str(clean_ds.get("PatientID", "")).strip()
        clean_study = str(clean_ds.get("StudyInstanceUID", "")).strip()
        if clean_pid:
            unique_patients.add(clean_pid)
        if clean_study:
            unique_studies.add(clean_study)
        orig_dt = _parse_dicom_date(orig_ds.get("StudyDate"))
        clean_dt = _parse_dicom_date(clean_ds.get("StudyDate"))
        if clean_pid and orig_dt is not None and clean_dt is not None:
            patient_visits.setdefault(clean_pid, []).append((orig_dt, clean_dt))

    multi_visit_patients = 0
    delta_preserved: bool | None = None
    for visits in patient_visits.values():
        distinct_orig = {o for o, _ in visits}
        if len(distinct_orig) >= 2:
            multi_visit_patients += 1
            if delta_preserved is None:
                delta_preserved = True
            base_orig, base_clean = visits[0]
            for orig_dt, clean_dt in visits[1:]:
                if (clean_dt - base_clean).days != (orig_dt - base_orig).days:
                    delta_preserved = False
                    break

    return {
        "instance_count": len(pairs),
        "unique_patients": len(unique_patients),
        "unique_studies": len(unique_studies),
        "multi_visit_patients": multi_visit_patients,
        "delta_days_preserved": delta_preserved,
    }


def _cors_origins() -> list[str]:
    extra = os.environ.get("MEDDEID_CORS_ORIGINS", "").strip()
    origins = list(DEFAULT_CORS_ORIGINS)
    if extra:
        origins.extend(item.strip() for item in extra.split(",") if item.strip())
    return list(dict.fromkeys(origins))


def create_app(
    profile_path: Path | str = DEFAULT_PROFILE_PATH,
    ttl_seconds: float = DEFAULT_TTL_SECONDS,
    clock: Callable[[], float] = time.monotonic,
    benchmark_json_path: Path | str = DEFAULT_BENCHMARK_JSON,
    risk_json_path: Path | str = DEFAULT_RISK_JSON,
    tcia_2d_json_path: Path | str = DEFAULT_TCIA_2D_JSON,
    allow_noop_ocr: bool = False,
    max_upload_bytes: int | None = None,
    max_batch_files: int | None = None,
    max_batch_upload_bytes: int | None = None,
    max_store_entries: int | None = None,
    max_store_bytes: int | None = None,
    max_decoded_pixels: int | None = None,
    max_decoded_frames: int | None = None,
    max_concurrent_ocr: int | None = None,
    ocr_timeout_seconds: float | None = None,
    persistence_mode: Literal["memory", "postgres"] | None = None,
    storage_sink: StorageSink | None = None,
    job_dispatcher: Callable[..., dict[str, Any]] | None = None,
) -> FastAPI:
    raw_pm = (
        persistence_mode
        if persistence_mode is not None
        else (os.environ.get("MEDDEID_PERSISTENCE_MODE", "memory").strip().lower() or "memory")
    )
    if raw_pm not in {"memory", "postgres"}:
        raise ValueError("MEDDEID_PERSISTENCE_MODE must be 'memory' or 'postgres'")
    eff_persistence_mode: Literal["memory", "postgres"] = (
        "postgres" if raw_pm == "postgres" else "memory"
    )
    eff_storage_sink: StorageSink | None = storage_sink
    if eff_storage_sink is None and eff_persistence_mode == "postgres":
        has_minio = bool(os.environ.get("MEDDEID_MINIO_ENDPOINT", "").strip())
        allow_local = os.environ.get("MEDDEID_ALLOW_LOCAL_STORAGE", "").strip().lower() in {
            "1",
            "true",
            "yes",
        }
        if has_minio or allow_local:
            eff_storage_sink = build_storage_sink_from_env(DEFAULT_STORAGE_ROOT)
    jobs_lock = threading.Lock()
    jobs_by_id: OrderedDict[str, dict[str, Any]] = OrderedDict()
    jobs_by_idempotency: dict[str, tuple[str, str]] = {}
    jobs_inflight_idem: set[str] = set()
    eff_max_upload_bytes = (
        max(1, max_upload_bytes)
        if max_upload_bytes is not None
        else _env_int("MEDDEID_MAX_UPLOAD_MB", DEFAULT_MAX_UPLOAD_MB) * 1024 * 1024
    )
    eff_max_batch_files = (
        max(1, max_batch_files)
        if max_batch_files is not None
        else _env_int("MEDDEID_MAX_BATCH_FILES", DEFAULT_MAX_BATCH_FILES)
    )
    eff_max_batch_upload_bytes = (
        max(1, max_batch_upload_bytes)
        if max_batch_upload_bytes is not None
        else _env_int("MEDDEID_MAX_BATCH_UPLOAD_MB", DEFAULT_MAX_BATCH_UPLOAD_MB) * 1024 * 1024
    )
    eff_max_store_entries = (
        max(1, max_store_entries)
        if max_store_entries is not None
        else _env_int("MEDDEID_MAX_STORE_ENTRIES", DEFAULT_MAX_STORE_ENTRIES)
    )
    eff_max_store_bytes = (
        max(1, max_store_bytes)
        if max_store_bytes is not None
        else _env_int("MEDDEID_MAX_STORE_MB", DEFAULT_MAX_STORE_MB) * 1024 * 1024
    )
    eff_max_decoded_pixels = (
        max(1, max_decoded_pixels)
        if max_decoded_pixels is not None
        else _env_int("MEDDEID_MAX_DECODED_PIXELS", DEFAULT_MAX_DECODED_PIXELS)
    )
    eff_max_decoded_frames = (
        max(1, max_decoded_frames)
        if max_decoded_frames is not None
        else _env_int("MEDDEID_MAX_DECODED_FRAMES", DEFAULT_MAX_DECODED_FRAMES)
    )
    eff_max_concurrent_ocr = (
        max(1, max_concurrent_ocr)
        if max_concurrent_ocr is not None
        else _env_int("MEDDEID_MAX_CONCURRENT_OCR", DEFAULT_MAX_CONCURRENT_OCR)
    )
    eff_ocr_timeout_seconds = (
        max(0.05, ocr_timeout_seconds)
        if ocr_timeout_seconds is not None
        else _env_float("MEDDEID_OCR_TIMEOUT_SECONDS", DEFAULT_OCR_TIMEOUT_SECONDS)
    )
    store = InMemoryCaseStore(
        ttl_seconds=ttl_seconds,
        clock=clock,
        max_entries=eff_max_store_entries,
        max_total_bytes=eff_max_store_bytes,
    )
    metrics = _MetricsCollector()
    ocr_thread_sem = threading.Semaphore(eff_max_concurrent_ocr)
    reap_interval = min(5.0, max(0.05, ttl_seconds / 2.0))

    @asynccontextmanager
    async def _lifespan(_app: FastAPI) -> AsyncIterator[None]:
        async def _reaper() -> None:
            while True:
                await asyncio.sleep(reap_interval)
                store.evict_expired()

        task = asyncio.create_task(_reaper())
        try:
            yield
        finally:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task

    app = FastAPI(
        title="MedDeID-VN Platform API",
        version="0.2.0",
        description=DISCLAIMER_BANNER,
        lifespan=_lifespan,
    )
    # Add upload limiter inside CORS so oversized uploads are rejected pre-multipart with CORS.
    app.add_middleware(
        _UploadSizeLimitMiddleware,
        max_upload_bytes=eff_max_upload_bytes,
        max_batch_upload_bytes=eff_max_batch_upload_bytes,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_cors_origins(),
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["*"],
    )
    app.state.case_store = store
    profile = load_profile(profile_path)
    profile_version = f"{profile.profile_id}@{profile.version}"
    bench_path = Path(benchmark_json_path)
    risk_path = Path(risk_json_path)
    tcia_2d_path = Path(tcia_2d_json_path)

    noop_allowed = allow_noop_ocr or (
        os.environ.get("MEDDEID_ALLOW_NOOP_OCR", "").strip().lower() in {"1", "true", "yes"}
    )

    onnx_check_cache: dict[tuple[str, int, float], bool] = {}

    def _parse_env_onnx_conf(raw_conf: str) -> float | None:
        if not raw_conf:
            return DEFAULT_ONNX_CONF_THRESHOLD
        try:
            val = float(raw_conf)
        except ValueError:
            return None
        return val if math.isfinite(val) and 0.0 < val <= 1.0 else None

    def _is_onnx_ready(raw_onnx: str, conf_threshold: float) -> bool:
        if not raw_onnx:
            return False
        path = Path(raw_onnx)
        if not path.is_file():
            return False
        try:
            mtime_ns = path.stat().st_mtime_ns
        except OSError:
            return False
        cache_key = (raw_onnx, mtime_ns, conf_threshold)
        cached = onnx_check_cache.get(cache_key)
        if cached is not None:
            return cached
        try:
            build_ocr_engine("hybrid_onnx", path, conf_threshold=conf_threshold)
            ok = True
        except OcrEngineConfigError:
            ok = False
        onnx_check_cache[cache_key] = ok
        return ok

    def _default_ocr_mode() -> str:
        raw_mode = os.environ.get("MEDDEID_OCR_MODE", "rapidocr").strip().lower() or "rapidocr"
        if raw_mode not in {"rapidocr", "hybrid_onnx", "auto", "noop"}:
            return "invalid_ocr_mode"
        raw_conf = os.environ.get("MEDDEID_ONNX_CONF_THRESHOLD", "").strip()
        parsed_conf = _parse_env_onnx_conf(raw_conf)
        if parsed_conf is None:
            return "hybrid_onnx_misconfigured"
        if raw_mode == "noop":
            return "noop" if noop_allowed else "noop_disabled"
        if raw_mode == "rapidocr":
            return "rapidocr"
        raw_onnx = os.environ.get("MEDDEID_ONNX_MODEL_PATH", "").strip()
        if raw_mode == "hybrid_onnx":
            return (
                "hybrid_onnx"
                if _is_onnx_ready(raw_onnx, parsed_conf)
                else "hybrid_onnx_misconfigured"
            )
        if raw_onnx:
            return (
                "hybrid_onnx"
                if _is_onnx_ready(raw_onnx, parsed_conf)
                else "hybrid_onnx_misconfigured"
            )
        return "rapidocr"

    def _new_retrieval_id() -> str:
        return f"case_{uuid.uuid4().hex[:16]}"

    def _study_group_id(ds: Dataset | None, key: bytes | None) -> str | None:
        if ds is None or key is None:
            return None
        study_uid = str(ds.get("StudyInstanceUID", "")).strip()
        if not study_uid:
            return None
        try:
            return hash_case_id(key, f"study:{study_uid}")
        except InvalidProjectKeyError:
            return None

    def _check_decoded_bounds(ds: Dataset) -> bool:
        try:
            rows = _safe_dicom_int(ds.get("Rows"), 0)
            cols = _safe_dicom_int(ds.get("Columns"), 0)
            frames = _safe_dicom_int(ds.get("NumberOfFrames"), 1)
        except (TypeError, ValueError):
            return False
        if rows < 0 or cols < 0 or frames < 1:
            return False
        if frames > eff_max_decoded_frames:
            return False
        return rows * cols * frames <= eff_max_decoded_pixels

    def _array_within_bounds(arr: np.ndarray[Any, Any], ds: Dataset) -> bool:
        try:
            spp = _safe_dicom_int(ds.get("SamplesPerPixel"), 1)
        except (TypeError, ValueError):
            return False
        if arr.ndim == 2 or (arr.ndim == 3 and spp > 1):
            actual_frames = 1
            spatial = int(arr.shape[0] * arr.shape[1])
        elif arr.ndim in (3, 4):
            actual_frames = int(arr.shape[0])
            spatial = int(arr.shape[1] * arr.shape[2])
        else:
            return False
        return (
            actual_frames <= eff_max_decoded_frames
            and actual_frames * spatial <= eff_max_decoded_pixels
        )

    def _settle_quarantine(
        ds: Dataset | None,
        key: bytes | None,
        reason: QuarantineReason,
        action: str,
        tag_category: str,
        modality: str,
        ocr_label: str,
        started_at: float,
        retrieval_id: str | None = None,
        state: dict[str, Any] | None = None,
        state_lock: threading.Lock | None = None,
    ) -> dict[str, Any]:
        case_id = retrieval_id or _new_retrieval_id()
        held = evaluate_quarantine_gate(case_id, profile, [reason])
        audit = AuditRecord(
            action=action,
            tag_category=tag_category,
            hashed_case_id=case_id,
            outcome=PipelineStatus.QUARANTINE,
            quarantine_reason=reason,
            profile_version=profile_version,
        )
        resp: dict[str, Any] = {
            **held.model_dump(),
            "study_group_id": _study_group_id(ds, key),
            "has_preview": False,
            "diff_summary": None,
            "ttl_seconds": ttl_seconds,
            "banner": DISCLAIMER_BANNER,
        }
        if state is not None and state_lock is not None:
            with state_lock:
                if state["settled"]:
                    existing: dict[str, Any] = state["response"]
                    return existing
                store.put_quarantine(held, [audit])
                metrics.record(
                    status=PipelineStatus.QUARANTINE,
                    modality=modality,
                    reasons=held.reasons,
                    ocr_mode=ocr_label,
                    private_tags_dropped=0,
                    latency_ms=(time.monotonic() - started_at) * 1000.0,
                )
                state["settled"] = True
                state["response"] = resp
                return resp
        store.put_quarantine(held, [audit])
        metrics.record(
            status=PipelineStatus.QUARANTINE,
            modality=modality,
            reasons=held.reasons,
            ocr_mode=ocr_label,
            private_tags_dropped=0,
            latency_ms=(time.monotonic() - started_at) * 1000.0,
        )
        return resp

    def _process_dataset(
        ds: Dataset,
        ocr_mode: OcrMode | None,
        strict_full_image: bool,
        *,
        retrieval_id: str,
        started_at: float,
        state: dict[str, Any],
        state_lock: threading.Lock,
    ) -> dict[str, Any]:
        modality = str(ds.get("Modality", "")).strip().upper()
        try:
            key = load_project_key()
        except InvalidProjectKeyError:
            return _settle_quarantine(
                ds=ds,
                key=None,
                reason=QuarantineReason.MISSING_OR_INVALID_KEY,
                action="key_check",
                tag_category="crypto_key",
                modality=modality,
                ocr_label="unkeyed",
                started_at=started_at,
                retrieval_id=retrieval_id,
                state=state,
                state_lock=state_lock,
            )

        study_group_id = _study_group_id(ds, key)
        try:
            ocr_engine, resolved_mode = build_ocr_engine_from_env(
                mode=ocr_mode,
                modality=modality,
            )
        except OcrEngineConfigError:
            return _settle_quarantine(
                ds=ds,
                key=key,
                reason=QuarantineReason.PIXEL_DECODE_OR_OCR_ERROR,
                action="pixel_ocr_init",
                tag_category="pixel_ocr",
                modality=modality,
                ocr_label="misconfigured",
                started_at=started_at,
                retrieval_id=retrieval_id,
                state=state,
                state_lock=state_lock,
            )

        if not _check_decoded_bounds(ds):
            return _settle_quarantine(
                ds=ds,
                key=key,
                reason=QuarantineReason.PIXEL_DECODE_OR_OCR_ERROR,
                action="pixel_bounds_check",
                tag_category="pixel_bounds",
                modality=modality,
                ocr_label=resolved_mode,
                started_at=started_at,
                retrieval_id=retrieval_id,
                state=state,
                state_lock=state_lock,
            )

        try:
            before_arr = np.asarray(ds.pixel_array).copy()
        except Exception:
            return _settle_quarantine(
                ds=ds,
                key=key,
                reason=QuarantineReason.PIXEL_DECODE_OR_OCR_ERROR,
                action="pixel_decode",
                tag_category="pixel_decode",
                modality=modality,
                ocr_label=resolved_mode,
                started_at=started_at,
                retrieval_id=retrieval_id,
                state=state,
                state_lock=state_lock,
            )

        if not _array_within_bounds(before_arr, ds):
            return _settle_quarantine(
                ds=ds,
                key=key,
                reason=QuarantineReason.PIXEL_DECODE_OR_OCR_ERROR,
                action="pixel_bounds_check",
                tag_category="pixel_bounds",
                modality=modality,
                ocr_label=resolved_mode,
                started_at=started_at,
                retrieval_id=retrieval_id,
                state=state,
                state_lock=state_lock,
            )

        clean_ds, raw_result, raw_audits = run_deid_pipeline(
            ds,
            key,
            profile,
            ocr_engine,
            strict_full_image=strict_full_image,
        )
        # Re-key API retrieval ID to opaque per-submission token (never overwrite prior runs).
        result = raw_result.model_copy(update={"hashed_case_id": retrieval_id})
        audits = [rec.model_copy(update={"hashed_case_id": retrieval_id}) for rec in raw_audits]

        if result.status is PipelineStatus.QUARANTINE or clean_ds is None:
            diff_summary = _build_diff_summary(ds, None, key, profile)
            q_resp: dict[str, Any] = {
                **result.model_dump(),
                "study_group_id": study_group_id,
                "has_preview": False,
                "diff_summary": diff_summary,
                "ttl_seconds": ttl_seconds,
                "banner": DISCLAIMER_BANNER,
            }
            with state_lock:
                if state["settled"]:
                    existing_q: dict[str, Any] = state["response"]
                    return existing_q
                store.put_quarantine(result, audits, diff_summary=diff_summary)
                metrics.record(
                    status=result.status,
                    modality=modality,
                    reasons=result.reasons,
                    ocr_mode=resolved_mode,
                    private_tags_dropped=int(diff_summary.get("private_tags_dropped", 0)),
                    latency_ms=(time.monotonic() - started_at) * 1000.0,
                )
                state["settled"] = True
                state["response"] = q_resp
                return q_resp

        after_arr: np.ndarray[Any, Any] | None = None
        try:
            after_arr = np.asarray(clean_ds.pixel_array)
        except Exception:
            after_arr = None

        before_png = _render_png_preview(ds)
        after_png = _render_png_preview(clean_ds)
        diff_summary = _build_diff_summary(
            ds,
            clean_ds,
            key,
            profile,
            before_arr=before_arr,
            after_arr=after_arr,
        )
        buf = io.BytesIO()
        dcmwrite(buf, clean_ds, enforce_file_format=True)
        dcm_bytes = buf.getvalue()

        clean_resp: dict[str, Any] = {
            **result.model_dump(),
            "study_group_id": study_group_id,
            "has_preview": before_png is not None and after_png is not None,
            "diff_summary": diff_summary,
            "ttl_seconds": ttl_seconds,
            "banner": DISCLAIMER_BANNER,
        }
        with state_lock:
            if state["settled"]:
                existing_c: dict[str, Any] = state["response"]
                return existing_c
            try:
                store.put_clean(
                    retrieval_id,
                    dcm_bytes,
                    audits,
                    before_png=before_png,
                    after_png=after_png,
                    diff_summary=diff_summary,
                )
            except StoreCapacityError:
                held = evaluate_quarantine_gate(
                    retrieval_id,
                    profile,
                    [QuarantineReason.PIXEL_DECODE_OR_OCR_ERROR],
                )
                cap_audit = AuditRecord(
                    action="store_capacity_check",
                    tag_category="memory_limit",
                    hashed_case_id=retrieval_id,
                    outcome=PipelineStatus.QUARANTINE,
                    quarantine_reason=QuarantineReason.PIXEL_DECODE_OR_OCR_ERROR,
                    profile_version=profile_version,
                )
                store.put_quarantine(held, [*audits, cap_audit])
                metrics.record(
                    status=PipelineStatus.QUARANTINE,
                    modality=modality,
                    reasons=held.reasons,
                    ocr_mode=resolved_mode,
                    private_tags_dropped=0,
                    latency_ms=(time.monotonic() - started_at) * 1000.0,
                )
                cap_resp: dict[str, Any] = {
                    **held.model_dump(),
                    "study_group_id": study_group_id,
                    "has_preview": False,
                    "diff_summary": None,
                    "ttl_seconds": ttl_seconds,
                    "banner": DISCLAIMER_BANNER,
                }
                state["settled"] = True
                state["response"] = cap_resp
                return cap_resp
            metrics.record(
                status=result.status,
                modality=modality,
                reasons=result.reasons,
                ocr_mode=resolved_mode,
                private_tags_dropped=int(diff_summary.get("private_tags_dropped", 0)),
                latency_ms=(time.monotonic() - started_at) * 1000.0,
            )
            state["settled"] = True
            state["response"] = clean_resp
            return clean_resp

    def _run_with_thread_slot(
        ds: Dataset,
        ocr_mode: OcrMode | None,
        strict_full_image: bool,
        retrieval_id: str,
        started_at: float,
        state: dict[str, Any],
        state_lock: threading.Lock,
    ) -> dict[str, Any]:
        with ocr_thread_sem:
            with state_lock:
                if state["settled"]:
                    settled_early: dict[str, Any] = state["response"]
                    return settled_early
            return _process_dataset(
                ds,
                ocr_mode,
                strict_full_image,
                retrieval_id=retrieval_id,
                started_at=started_at,
                state=state,
                state_lock=state_lock,
            )

    async def _run_guarded(
        ds: Dataset,
        ocr_mode: OcrMode | None,
        strict_full_image: bool,
    ) -> dict[str, Any]:
        started_at = time.monotonic()
        modality = str(ds.get("Modality", "")).strip().upper()
        requested_mode = (
            ocr_mode if ocr_mode is not None else os.environ.get("MEDDEID_OCR_MODE", "rapidocr")
        ).strip().lower() or "rapidocr"
        if requested_mode == "noop" and not noop_allowed:
            raise HTTPException(status_code=400, detail="noop OCR mode is disabled")
        retrieval_id = _new_retrieval_id()
        state: dict[str, Any] = {"settled": False, "response": None}
        state_lock = threading.Lock()
        try:
            return await asyncio.wait_for(
                anyio.to_thread.run_sync(
                    _run_with_thread_slot,
                    ds,
                    ocr_mode,
                    strict_full_image,
                    retrieval_id,
                    started_at,
                    state,
                    state_lock,
                ),
                timeout=eff_ocr_timeout_seconds,
            )
        except TimeoutError:
            try:
                key: bytes | None = load_project_key()
            except InvalidProjectKeyError:
                key = None
            return _settle_quarantine(
                ds=ds,
                key=key,
                reason=QuarantineReason.PIXEL_DECODE_OR_OCR_ERROR,
                action="pixel_ocr_timeout",
                tag_category="pixel_ocr",
                modality=modality,
                ocr_label="timeout",
                started_at=started_at,
                retrieval_id=retrieval_id,
                state=state,
                state_lock=state_lock,
            )

    def _reject_client_ocr_override(request: Request) -> None:
        if any(key.lower() == "ocr_mode" for key in request.query_params):
            raise HTTPException(
                status_code=400,
                detail="Engine selection is managed server-side",
            )

    def _ensure_server_engine_allowed() -> None:
        env_mode = os.environ.get("MEDDEID_OCR_MODE", "rapidocr").strip().lower() or "rapidocr"
        if env_mode == "noop" and not noop_allowed:
            raise HTTPException(
                status_code=400,
                detail="Server engine configuration is invalid",
            )

    @app.get("/health")
    def health() -> dict[str, Any]:
        internal_mode = _default_ocr_mode()
        engine_ready = internal_mode in {"rapidocr", "hybrid_onnx"} or (
            internal_mode == "noop" and noop_allowed
        )
        return {
            "status": "ok" if engine_ready else "degraded",
            "profile_version": profile_version,
            "ttl_seconds": ttl_seconds,
            "persistence_mode": eff_persistence_mode,
            "shared_storage_configured": eff_storage_sink is not None,
            "in_memory_only": eff_persistence_mode == "memory",
            "banner": DISCLAIMER_BANNER,
        }

    @app.get("/metrics")
    def get_metrics() -> dict[str, Any]:
        return {
            **metrics.snapshot(),
            "store": store.stats(),
            "limits": {
                "max_upload_bytes": eff_max_upload_bytes,
                "max_batch_files": eff_max_batch_files,
                "max_batch_upload_bytes": eff_max_batch_upload_bytes,
                "max_decoded_pixels": eff_max_decoded_pixels,
                "max_decoded_frames": eff_max_decoded_frames,
                "max_concurrent_ocr": eff_max_concurrent_ocr,
                "ocr_timeout_seconds": eff_ocr_timeout_seconds,
            },
            "ttl_seconds": ttl_seconds,
            "persistence_mode": eff_persistence_mode,
            "in_memory_only": eff_persistence_mode == "memory",
        }

    @app.post("/deidentify")
    async def deidentify(
        request: Request,
        file: UploadFile = File(...),  # noqa: B008
        strict_full_image: bool = Query(default=False),
    ) -> dict[str, Any]:
        _reject_client_ocr_override(request)
        form = await request.form()
        if any(k.lower() == "ocr_mode" for k in form):
            raise HTTPException(
                status_code=400,
                detail="Engine selection is managed server-side",
            )
        _ensure_server_engine_allowed()

        content_length = request.headers.get("content-length", "").strip()
        if content_length:
            try:
                if int(content_length) > eff_max_upload_bytes:
                    raise HTTPException(
                        status_code=413,
                        detail="Upload exceeds maximum allowed size",
                    )
            except ValueError:
                pass

        buf = bytearray()
        while True:
            chunk = await file.read(UPLOAD_CHUNK_BYTES)
            if not chunk:
                break
            buf.extend(chunk)
            if len(buf) > eff_max_upload_bytes:
                raise HTTPException(
                    status_code=413,
                    detail="Upload exceeds maximum allowed size",
                )
        raw_bytes = bytes(buf)

        try:
            key = load_project_key()
        except InvalidProjectKeyError:
            settled = _settle_quarantine(
                ds=None,
                key=None,
                reason=QuarantineReason.MISSING_OR_INVALID_KEY,
                action="key_check",
                tag_category="crypto_key",
                modality="",
                ocr_label="unkeyed",
                started_at=time.monotonic(),
            )
            if settled is not None:
                return settled
            raise HTTPException(status_code=500, detail="Failed to quarantine request") from None

        try:
            ds = dcmread(io.BytesIO(raw_bytes))
        except Exception:
            settled = _settle_quarantine(
                ds=None,
                key=key,
                reason=QuarantineReason.CORRUPT_INPUT,
                action="ingest",
                tag_category="dicom_parse",
                modality="",
                ocr_label="ingest_error",
                started_at=time.monotonic(),
            )
            if settled is not None:
                return settled
            raise HTTPException(status_code=500, detail="Failed to quarantine request") from None

        return await _run_guarded(ds, ocr_mode=None, strict_full_image=strict_full_image)

    def _run_batch_item(
        raw_bytes: bytes,
        key: bytes,
        ocr_mode: OcrMode | None,
        strict_full_image: bool,
    ) -> tuple[
        Dataset | None,
        Dataset | None,
        PipelineResult,
        list[AuditRecord],
        dict[str, Any],
        str,
    ]:
        """Run Stages 1-5 on one batch member without publishing to downloadable store."""
        started_at = time.monotonic()
        try:
            ds = dcmread(io.BytesIO(raw_bytes))
        except Exception:
            cid = _new_retrieval_id()
            held = evaluate_quarantine_gate(cid, profile, [QuarantineReason.CORRUPT_INPUT])
            audit = AuditRecord(
                action="ingest",
                tag_category="dicom_parse",
                hashed_case_id=cid,
                outcome=PipelineStatus.QUARANTINE,
                quarantine_reason=QuarantineReason.CORRUPT_INPUT,
                profile_version=profile_version,
            )
            return (
                None,
                None,
                held,
                [audit],
                {
                    "modality": "UNKNOWN",
                    "private_tags_dropped": 0,
                    "total_tags_dropped": 0,
                    "retained_tags": 0,
                    "ocr_mode": "ingest_error",
                    "latency_ms": (time.monotonic() - started_at) * 1000.0,
                },
                "UNKNOWN",
            )

        modality = str(ds.get("Modality", "")).strip().upper()
        cid = _new_retrieval_id()
        try:
            ocr_engine, resolved_mode = build_ocr_engine_from_env(
                mode=ocr_mode,
                modality=modality,
            )
        except OcrEngineConfigError:
            held = evaluate_quarantine_gate(
                cid,
                profile,
                [QuarantineReason.PIXEL_DECODE_OR_OCR_ERROR],
            )
            audit = AuditRecord(
                action="pixel_ocr_init",
                tag_category="pixel_ocr",
                hashed_case_id=cid,
                outcome=PipelineStatus.QUARANTINE,
                quarantine_reason=QuarantineReason.PIXEL_DECODE_OR_OCR_ERROR,
                profile_version=profile_version,
            )
            return (
                ds,
                None,
                held,
                [audit],
                {
                    "modality": modality or "UNKNOWN",
                    "private_tags_dropped": 0,
                    "total_tags_dropped": 0,
                    "retained_tags": 0,
                    "ocr_mode": "misconfigured",
                    "latency_ms": (time.monotonic() - started_at) * 1000.0,
                },
                modality,
            )

        if not _check_decoded_bounds(ds):
            held = evaluate_quarantine_gate(
                cid,
                profile,
                [QuarantineReason.PIXEL_DECODE_OR_OCR_ERROR],
            )
            audit = AuditRecord(
                action="pixel_bounds_check",
                tag_category="pixel_bounds",
                hashed_case_id=cid,
                outcome=PipelineStatus.QUARANTINE,
                quarantine_reason=QuarantineReason.PIXEL_DECODE_OR_OCR_ERROR,
                profile_version=profile_version,
            )
            return (
                ds,
                None,
                held,
                [audit],
                {
                    "modality": modality or "UNKNOWN",
                    "private_tags_dropped": 0,
                    "total_tags_dropped": 0,
                    "retained_tags": 0,
                    "ocr_mode": resolved_mode,
                    "latency_ms": (time.monotonic() - started_at) * 1000.0,
                },
                modality,
            )

        try:
            before_arr = np.asarray(ds.pixel_array).copy()
        except Exception:
            held = evaluate_quarantine_gate(
                cid,
                profile,
                [QuarantineReason.PIXEL_DECODE_OR_OCR_ERROR],
            )
            audit = AuditRecord(
                action="pixel_decode",
                tag_category="pixel_decode",
                hashed_case_id=cid,
                outcome=PipelineStatus.QUARANTINE,
                quarantine_reason=QuarantineReason.PIXEL_DECODE_OR_OCR_ERROR,
                profile_version=profile_version,
            )
            return (
                ds,
                None,
                held,
                [audit],
                {
                    "modality": modality or "UNKNOWN",
                    "private_tags_dropped": 0,
                    "total_tags_dropped": 0,
                    "retained_tags": 0,
                    "ocr_mode": resolved_mode,
                    "latency_ms": (time.monotonic() - started_at) * 1000.0,
                },
                modality,
            )

        if not _array_within_bounds(before_arr, ds):
            held = evaluate_quarantine_gate(
                cid,
                profile,
                [QuarantineReason.PIXEL_DECODE_OR_OCR_ERROR],
            )
            audit = AuditRecord(
                action="pixel_bounds_check",
                tag_category="pixel_bounds",
                hashed_case_id=cid,
                outcome=PipelineStatus.QUARANTINE,
                quarantine_reason=QuarantineReason.PIXEL_DECODE_OR_OCR_ERROR,
                profile_version=profile_version,
            )
            return (
                ds,
                None,
                held,
                [audit],
                {
                    "modality": modality or "UNKNOWN",
                    "private_tags_dropped": 0,
                    "total_tags_dropped": 0,
                    "retained_tags": 0,
                    "ocr_mode": resolved_mode,
                    "latency_ms": (time.monotonic() - started_at) * 1000.0,
                },
                modality,
            )

        with ocr_thread_sem:
            clean_ds, raw_res, raw_audits = run_deid_pipeline(
                ds,
                key,
                profile,
                ocr_engine,
                strict_full_image=strict_full_image,
            )
        result = raw_res.model_copy(update={"hashed_case_id": cid})
        audits = [rec.model_copy(update={"hashed_case_id": cid}) for rec in raw_audits]
        diff = _build_diff_summary(ds, clean_ds, key, profile)
        return (
            ds,
            clean_ds,
            result,
            audits,
            {
                "modality": modality or "UNKNOWN",
                "private_tags_dropped": int(diff.get("private_tags_dropped", 0)),
                "total_tags_dropped": int(diff.get("total_tags_dropped", 0)),
                "retained_tags": int(diff.get("retained_tags", 0)),
                "ocr_mode": resolved_mode,
                "latency_ms": (time.monotonic() - started_at) * 1000.0,
            },
            modality,
        )

    @app.post("/deidentify/batch")
    async def deidentify_batch(
        request: Request,
        strict_full_image: bool = Query(default=False),
    ) -> dict[str, Any]:
        _reject_client_ocr_override(request)
        _ensure_server_engine_allowed()

        # Pure in-memory multipart parse (body already capped by _UploadSizeLimitMiddleware).
        body_bytes = await request.body()
        if len(body_bytes) > eff_max_batch_upload_bytes:
            raise HTTPException(status_code=413, detail="Upload exceeds maximum allowed size")
        try:
            raw_items = _parse_in_memory_multipart_files(
                request.headers.get("content-type", ""),
                body_bytes,
            )
        except ValueError as exc:
            if "server-side" in str(exc):
                raise HTTPException(
                    status_code=400,
                    detail="Engine selection is managed server-side",
                ) from None
            raise HTTPException(status_code=400, detail="Invalid multipart batch upload") from None

        if not raw_items:
            raise HTTPException(status_code=400, detail="Batch requires at least one file")
        if len(raw_items) > eff_max_batch_files:
            raise HTTPException(status_code=400, detail="Batch exceeds maximum file count")

        batch_id = f"batch_{uuid.uuid4().hex[:16]}"
        try:
            key = load_project_key()
        except InvalidProjectKeyError:
            held = evaluate_quarantine_gate(
                batch_id,
                profile,
                [QuarantineReason.MISSING_OR_INVALID_KEY],
            )
            audit = AuditRecord(
                action="batch_study_gate",
                tag_category="crypto_key",
                hashed_case_id=batch_id,
                outcome=PipelineStatus.QUARANTINE,
                quarantine_reason=QuarantineReason.MISSING_OR_INVALID_KEY,
                profile_version=profile_version,
            )
            store.put_quarantine(held, [audit])
            metrics.record(
                status=PipelineStatus.QUARANTINE,
                modality="",
                reasons=held.reasons,
                ocr_mode="unkeyed",
                private_tags_dropped=0,
                latency_ms=0.0,
            )
            return {
                "batch_id": batch_id,
                "batch_token": None,
                "profile_version": profile_version,
                "status": PipelineStatus.QUARANTINE.value,
                "download_ready": False,
                "item_count": len(raw_items),
                "clean_count": 0,
                "quarantined_count": len(raw_items),
                "reasons": [r.value for r in held.reasons],
                "items": [],
                "linkage_summary": None,
                "ttl_seconds": ttl_seconds,
                "banner": DISCLAIMER_BANNER,
            }

        item_summaries: list[dict[str, Any]] = []
        clean_pairs: list[tuple[Dataset, Dataset]] = []
        clean_blobs: list[tuple[str, bytes]] = []
        all_reasons: list[QuarantineReason] = []
        all_audits: list[AuditRecord] = []
        clean_count = 0
        quarantined_count = 0
        seen_sop_uids: set[str] = set()

        for idx, raw_bytes in enumerate(raw_items, start=1):
            filename = f"item_{idx:02d}.dcm"
            try:
                orig_ds, clean_ds, res, item_audits, meta, modality = await asyncio.wait_for(
                    anyio.to_thread.run_sync(
                        _run_batch_item,
                        raw_bytes,
                        key,
                        None,
                        strict_full_image,
                    ),
                    timeout=eff_ocr_timeout_seconds,
                )
            except TimeoutError:
                tid = _new_retrieval_id()
                res = evaluate_quarantine_gate(
                    tid,
                    profile,
                    [QuarantineReason.PIXEL_DECODE_OR_OCR_ERROR],
                )
                item_audits = [
                    AuditRecord(
                        action="batch_item_timeout",
                        tag_category="pixel_ocr",
                        hashed_case_id=tid,
                        outcome=PipelineStatus.QUARANTINE,
                        quarantine_reason=QuarantineReason.PIXEL_DECODE_OR_OCR_ERROR,
                        profile_version=profile_version,
                    )
                ]
                orig_ds = None
                clean_ds = None
                modality = ""
                meta = {
                    "modality": "UNKNOWN",
                    "private_tags_dropped": 0,
                    "total_tags_dropped": 0,
                    "retained_tags": 0,
                    "ocr_mode": "timeout",
                    "latency_ms": eff_ocr_timeout_seconds * 1000.0,
                }
            except Exception:
                eid = _new_retrieval_id()
                res = evaluate_quarantine_gate(
                    eid,
                    profile,
                    [QuarantineReason.CORRUPT_INPUT],
                )
                item_audits = [
                    AuditRecord(
                        action="batch_item_error",
                        tag_category="pipeline_error",
                        hashed_case_id=eid,
                        outcome=PipelineStatus.QUARANTINE,
                        quarantine_reason=QuarantineReason.CORRUPT_INPUT,
                        profile_version=profile_version,
                    )
                ]
                orig_ds = None
                clean_ds = None
                modality = ""
                meta = {
                    "modality": "UNKNOWN",
                    "private_tags_dropped": 0,
                    "total_tags_dropped": 0,
                    "retained_tags": 0,
                    "ocr_mode": "error",
                    "latency_ms": 0.0,
                }
            # Missing or duplicate SOPInstanceUID inside a study fails closed (no silent overwrite).
            bad_sop = False
            if orig_ds is not None:
                sop_uid = str(orig_ds.get("SOPInstanceUID", "")).strip()
                if not sop_uid or sop_uid in seen_sop_uids:
                    bad_sop = True
                else:
                    seen_sop_uids.add(sop_uid)

            if bad_sop:
                res = evaluate_quarantine_gate(
                    res.hashed_case_id,
                    profile,
                    [*res.reasons, QuarantineReason.CORRUPT_INPUT],
                )
                clean_ds = None

            safe_mod = _safe_modality_label(str(meta["modality"]))
            all_audits.extend(item_audits)
            metrics.record(
                status=res.status,
                modality=modality,
                reasons=res.reasons,
                ocr_mode=str(meta["ocr_mode"]),
                private_tags_dropped=int(meta["private_tags_dropped"]),
                latency_ms=float(meta["latency_ms"]),
            )
            item_summaries.append(
                {
                    "filename": filename,
                    "modality": safe_mod,
                    "status": res.status.value,
                    "reasons": [r.value for r in res.reasons],
                    "private_tags_dropped": int(meta["private_tags_dropped"]),
                    "total_tags_dropped": int(meta["total_tags_dropped"]),
                    "retained_tags": int(meta["retained_tags"]),
                }
            )
            if res.status is PipelineStatus.CLEAN and orig_ds is not None and clean_ds is not None:
                clean_count += 1
                dcm_buf = io.BytesIO()
                dcmwrite(dcm_buf, clean_ds, enforce_file_format=True)
                clean_blobs.append((filename, dcm_buf.getvalue()))
                clean_pairs.append((orig_ds, clean_ds))
            else:
                quarantined_count += 1
                all_reasons.extend(res.reasons)

        # Study-level atomicity: any single member failure quarantines the entire batch (no ZIP).
        if quarantined_count > 0:
            batch_result = evaluate_quarantine_gate(batch_id, profile, all_reasons)
            gate_audit = AuditRecord(
                action="batch_study_gate",
                tag_category="study_atomicity",
                hashed_case_id=batch_id,
                outcome=PipelineStatus.QUARANTINE,
                quarantine_reason=batch_result.reasons[0],
                profile_version=profile_version,
            )
            store.put_quarantine(batch_result, [*all_audits, gate_audit])
            return {
                "batch_id": batch_id,
                "batch_token": None,
                "profile_version": profile_version,
                "status": PipelineStatus.QUARANTINE.value,
                "download_ready": False,
                "item_count": len(raw_items),
                "clean_count": clean_count,
                "quarantined_count": quarantined_count,
                "reasons": [r.value for r in batch_result.reasons],
                "items": item_summaries,
                "linkage_summary": None,
                "ttl_seconds": ttl_seconds,
                "banner": DISCLAIMER_BANNER,
            }

        linkage_summary = _compute_linkage_summary(clean_pairs)
        manifest = {
            "batch_id": batch_id,
            "profile_version": profile_version,
            "status": PipelineStatus.CLEAN.value,
            "linkage_summary": linkage_summary,
            "items": item_summaries,
        }
        zip_buf = io.BytesIO()
        with zipfile.ZipFile(zip_buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
            for member_name, blob in clean_blobs:
                zf.writestr(member_name, blob)
            zf.writestr("manifest.json", json.dumps(manifest, indent=2))
        zip_bytes = zip_buf.getvalue()
        batch_token = secrets.token_urlsafe(24)
        clean_gate_audit = AuditRecord(
            action="batch_study_gate",
            tag_category="study_atomicity",
            hashed_case_id=batch_id,
            outcome=PipelineStatus.CLEAN,
            profile_version=profile_version,
        )
        try:
            store.put_batch(
                batch_id,
                zip_bytes,
                batch_token,
                audits=[*all_audits, clean_gate_audit],
            )
        except StoreCapacityError:
            held = evaluate_quarantine_gate(
                batch_id,
                profile,
                [QuarantineReason.PIXEL_DECODE_OR_OCR_ERROR],
            )
            cap_audit = AuditRecord(
                action="batch_capacity_check",
                tag_category="memory_limit",
                hashed_case_id=batch_id,
                outcome=PipelineStatus.QUARANTINE,
                quarantine_reason=QuarantineReason.PIXEL_DECODE_OR_OCR_ERROR,
                profile_version=profile_version,
            )
            store.put_quarantine(held, [*all_audits, cap_audit])
            return {
                "batch_id": batch_id,
                "batch_token": None,
                "profile_version": profile_version,
                "status": PipelineStatus.QUARANTINE.value,
                "download_ready": False,
                "item_count": len(raw_items),
                "clean_count": clean_count,
                "quarantined_count": quarantined_count,
                "reasons": [r.value for r in held.reasons],
                "items": item_summaries,
                "linkage_summary": None,
                "ttl_seconds": ttl_seconds,
                "banner": DISCLAIMER_BANNER,
            }

        return {
            "batch_id": batch_id,
            "batch_token": batch_token,
            "profile_version": profile_version,
            "status": PipelineStatus.CLEAN.value,
            "download_ready": True,
            "item_count": len(raw_items),
            "clean_count": clean_count,
            "quarantined_count": 0,
            "reasons": [],
            "items": item_summaries,
            "linkage_summary": linkage_summary,
            "ttl_seconds": ttl_seconds,
            "banner": DISCLAIMER_BANNER,
        }

    @app.get("/batches/{batch_id}/download.zip")
    def download_batch_zip(
        batch_id: str,
        request: Request,
    ) -> Response:
        token = request.headers.get("x-batch-token", "").strip()
        if not token:
            raise HTTPException(status_code=404, detail="Batch not found or expired")
        data = store.get_batch(batch_id, token)
        if data is None:
            raise HTTPException(status_code=404, detail="Batch not found or expired")
        return Response(
            content=data,
            media_type="application/zip",
            headers={"Content-Disposition": f'attachment; filename="{batch_id}.zip"'},
        )

    def _default_job_dispatcher(
        *,
        raw_object_key: str,
        ocr_mode: OcrMode | None,
        strict_full_image: bool,
    ) -> dict[str, Any]:
        from worker.tasks import deidentify_object_task

        async_res = deidentify_object_task.delay(
            raw_object_key=raw_object_key,
            profile_path=str(profile_path),
            ocr_mode=ocr_mode,
            strict_full_image=strict_full_image,
        )
        return {"task_id": str(async_res.id)}

    _safe_case_id_re = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
    _safe_profile_ver_re = re.compile(r"^[A-Za-z0-9_.-]+@[A-Za-z0-9_.-]+$")
    _safe_task_id_re = re.compile(r"^[A-Za-z0-9_.:-]{1,128}$")

    def _sanitize_job_result(raw: dict[str, Any]) -> dict[str, Any] | None:
        if "hashed_case_id" not in raw or "status" not in raw:
            return None
        raw_cid = str(raw["hashed_case_id"])
        raw_pv = str(raw.get("profile_version", profile_version))
        if not _safe_case_id_re.fullmatch(raw_cid) or not _safe_profile_ver_re.fullmatch(raw_pv):
            return None
        candidate = {
            "hashed_case_id": raw_cid,
            "profile_version": raw_pv,
            "status": raw["status"],
            "reasons": raw.get("reasons", []),
        }
        try:
            validated = PipelineResult.model_validate(candidate)
        except Exception:
            return None
        cleaned = dict(validated.model_dump(mode="json"))
        for flag in ("raw_deleted", "quarantine_persisted"):
            if isinstance(raw.get(flag), bool):
                cleaned[flag] = raw[flag]
        return cleaned

    def _sanitize_task_id(raw_value: Any) -> str | None:
        if raw_value is None:
            return None
        candidate = str(raw_value).strip()
        return candidate if _safe_task_id_re.fullmatch(candidate) else None

    def _validate_idempotency_key(raw: str) -> str | None:
        key = raw.strip()
        if not key:
            return None
        if len(key) > 128 or not all(33 <= ord(ch) <= 126 for ch in key):
            raise HTTPException(status_code=400, detail="Invalid Idempotency-Key header")
        return key

    @app.post("/jobs/deidentify")
    async def submit_deid_job(
        request: Request,
        strict_full_image: bool = Query(default=False),
    ) -> dict[str, Any]:
        _reject_client_ocr_override(request)
        if eff_persistence_mode != "postgres":
            raise HTTPException(
                status_code=403,
                detail="Async persistent jobs are disabled in in-memory demo mode",
            )
        if eff_storage_sink is None:
            raise HTTPException(
                status_code=503,
                detail="Shared object storage is not configured for async jobs",
            )
        _ensure_server_engine_allowed()
        idem_key = _validate_idempotency_key(request.headers.get("idempotency-key", ""))

        body = await request.body()
        if len(body) > eff_max_upload_bytes:
            raise HTTPException(status_code=413, detail="Upload exceeds maximum allowed size")
        content_type = request.headers.get("content-type", "")
        try:
            raw_items = _parse_in_memory_multipart_files(
                content_type,
                body,
                field_name="file",
            )
        except ValueError as exc:
            if "server-side" in str(exc):
                raise HTTPException(
                    status_code=400,
                    detail="Engine selection is managed server-side",
                ) from None
            raise HTTPException(status_code=400, detail="Invalid multipart upload") from None
        if len(raw_items) != 1:
            raise HTTPException(
                status_code=400,
                detail="Expected exactly one DICOM file in multipart upload",
            )
        raw_bytes = raw_items[0]
        if not raw_bytes:
            raise HTTPException(status_code=400, detail="Uploaded file is empty")
        if len(raw_bytes) > eff_max_upload_bytes:
            raise HTTPException(status_code=413, detail="Upload exceeds maximum allowed size")

        raw_bytes_sha256 = hashlib.sha256(raw_bytes).hexdigest()
        req_fingerprint = hashlib.sha256(
            f"{raw_bytes_sha256}|{int(strict_full_image)}".encode()
        ).hexdigest()
        reserved_idem = False
        if idem_key is not None:
            with jobs_lock:
                if idem_key in jobs_inflight_idem:
                    raise HTTPException(
                        status_code=409,
                        detail="Duplicate Idempotency-Key request already in progress",
                    )
                prior = jobs_by_idempotency.get(idem_key)
                if prior is not None:
                    prior_id, prior_fp = prior
                    existing = jobs_by_id.get(prior_id)
                    if existing is not None:
                        if not hmac.compare_digest(prior_fp, req_fingerprint):
                            raise HTTPException(
                                status_code=409,
                                detail="Idempotency-Key reused with different request parameters",
                            )
                        return {
                            **existing,
                            "idempotent_replay": True,
                            "banner": DISCLAIMER_BANNER,
                        }
                    jobs_by_idempotency.pop(idem_key, None)
                jobs_inflight_idem.add(idem_key)
                reserved_idem = True

        job_id = f"job_{uuid.uuid4().hex}"
        raw_object_key = f"raw_{uuid.uuid4().hex}.dcm"
        try:
            try:
                eff_storage_sink.put_object(
                    "raw",
                    raw_object_key,
                    raw_bytes,
                    content_type="application/dicom",
                )
            except StorageWriteError:
                raise HTTPException(
                    status_code=503,
                    detail="Raw staging storage unavailable",
                ) from None

            dispatcher = job_dispatcher if job_dispatcher is not None else _default_job_dispatcher
            try:
                dispatched = dispatcher(
                    raw_object_key=raw_object_key,
                    ocr_mode=None,
                    strict_full_image=strict_full_image,
                )
            except Exception:
                cleanup_ok = True
                try:
                    eff_storage_sink.delete_object("raw", raw_object_key)
                except Exception:
                    cleanup_ok = False
                detail = (
                    "Job queue unavailable"
                    if cleanup_ok
                    else "Job queue unavailable; raw staging cleanup failed"
                )
                raise HTTPException(status_code=503, detail=detail) from None

            task_id = _sanitize_task_id(dispatched.get("task_id"))
            result_payload = _sanitize_job_result(dispatched)
            if result_payload is not None:
                job_status = str(result_payload["status"])
            elif task_id is not None:
                job_status = "PENDING"
            else:
                job_status = "FAILED"
            record: dict[str, Any] = {
                "job_id": job_id,
                "status": job_status,
                "raw_object_key": raw_object_key,
                "task_id": task_id,
                "result": result_payload,
                "profile_version": profile_version,
            }
            with jobs_lock:
                jobs_by_id[job_id] = record
                if idem_key is not None:
                    jobs_by_idempotency[idem_key] = (job_id, req_fingerprint)
                while len(jobs_by_id) > DEFAULT_MAX_JOB_RECORDS:
                    evicted_id, _ = jobs_by_id.popitem(last=False)
                    stale_idem = [
                        k for k, (jid, _sha) in jobs_by_idempotency.items() if jid == evicted_id
                    ]
                    for k in stale_idem:
                        jobs_by_idempotency.pop(k, None)
            return {**record, "idempotent_replay": False, "banner": DISCLAIMER_BANNER}
        finally:
            if reserved_idem and idem_key is not None:
                with jobs_lock:
                    jobs_inflight_idem.discard(idem_key)

    @app.get("/jobs/{job_id}")
    def get_deid_job(job_id: str) -> dict[str, Any]:
        if eff_persistence_mode != "postgres":
            raise HTTPException(
                status_code=403,
                detail="Async persistent jobs are disabled in in-memory demo mode",
            )
        with jobs_lock:
            record = dict(jobs_by_id[job_id]) if job_id in jobs_by_id else None
        if record is None:
            raise HTTPException(status_code=404, detail="Job not found")
        if (
            record["status"] == "PENDING"
            and record.get("task_id")
            and job_dispatcher is None
        ):
            with suppress(Exception):
                from worker.tasks import celery_app

                async_res = celery_app.AsyncResult(str(record["task_id"]))
                if async_res.ready():
                    if async_res.successful() and isinstance(async_res.result, dict):
                        sanitized = _sanitize_job_result(async_res.result)
                        if sanitized is not None:
                            record["result"] = sanitized
                            record["status"] = str(sanitized["status"])
                        else:
                            record["status"] = "FAILED"
                    else:
                        record["status"] = "FAILED"
                    with jobs_lock:
                        if job_id in jobs_by_id:
                            jobs_by_id[job_id] = dict(record)
        return {**record, "banner": DISCLAIMER_BANNER}

    @app.post("/demo/synthetic")
    async def demo_synthetic(
        request: Request,
        strict_full_image: bool = Query(default=False),
    ) -> dict[str, Any]:
        _reject_client_ocr_override(request)
        _ensure_server_engine_allowed()
        ds = _make_synthetic_demo_dicom()
        return await _run_guarded(ds, ocr_mode=None, strict_full_image=strict_full_image)

    @app.get("/cases/{hashed_case_id}/download")
    def download_clean(hashed_case_id: str) -> Response:
        data = store.get_clean(hashed_case_id)
        if data is None:
            raise HTTPException(status_code=404, detail="Case not found or expired")
        return Response(
            content=data,
            media_type="application/dicom",
            headers={"Content-Disposition": f'attachment; filename="{hashed_case_id}.dcm"'},
        )

    @app.get("/cases/{hashed_case_id}/preview/{stage}")
    def preview_case(hashed_case_id: str, stage: Literal["before", "after"]) -> Response:
        png = store.get_preview(hashed_case_id, stage)
        if png is None:
            raise HTTPException(status_code=404, detail="Preview not found or expired")
        return Response(content=png, media_type="image/png")

    @app.get("/quarantine")
    def list_quarantine() -> dict[str, Any]:
        items = [item.model_dump() for item in store.list_quarantined()]
        return {"items": items, "ttl_seconds": ttl_seconds, "banner": DISCLAIMER_BANNER}

    @app.post("/quarantine/{hashed_case_id}/review")
    def review_quarantine(hashed_case_id: str, req: ReviewRequest) -> dict[str, Any]:
        resolved = store.resolve_quarantined(hashed_case_id, req.decision, req.reason_code)
        if resolved is None:
            raise HTTPException(status_code=404, detail="Quarantined case not found or expired")
        return {
            "status": "resolved",
            "hashed_case_id": hashed_case_id,
            "decision": req.decision,
            "reason_code": req.reason_code,
        }

    @app.get("/benchmark/latest")
    def benchmark_latest() -> dict[str, Any]:
        if not bench_path.exists():
            return {"executed": False, "banner": DISCLAIMER_BANNER}
        report: dict[str, Any] = json.loads(bench_path.read_text(encoding="utf-8"))
        risk: dict[str, Any] | None = None
        if risk_path.exists():
            risk = json.loads(risk_path.read_text(encoding="utf-8"))
        tcia_2d: dict[str, Any] | None = None
        if tcia_2d_path.exists():
            tcia_2d = json.loads(tcia_2d_path.read_text(encoding="utf-8"))
        return {
            "executed": True,
            "report": report,
            "risk_verification": risk,
            "tcia_2d_e2e": tcia_2d,
            "banner": DISCLAIMER_BANNER,
        }

    return app


app = create_app()
