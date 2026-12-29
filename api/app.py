"""FastAPI backend with strict in-memory 15-minute auto-delete TTL (synthetic demo only)."""

from __future__ import annotations

import io
import json
import math
import os
import time
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any, Literal

import numpy as np
from fastapi import FastAPI, File, HTTPException, Query, Response, UploadFile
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

DEFAULT_TTL_SECONDS = 900
DEFAULT_PROFILE_PATH = Path("profiles/vn_strict_v1.yaml")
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


class InMemoryCaseStore:
    """In-memory ephemeral store enforcing automatic TTL eviction on every access."""

    def __init__(
        self,
        ttl_seconds: int = DEFAULT_TTL_SECONDS,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._ttl = ttl_seconds
        self._clock = clock
        self._clean: dict[str, tuple[float, bytes]] = {}
        self._previews: dict[str, tuple[float, bytes, bytes]] = {}
        self._diffs: dict[str, tuple[float, dict[str, Any]]] = {}
        self._quarantine: dict[str, tuple[float, PipelineResult]] = {}
        self._audits: list[tuple[float, AuditRecord]] = []

    def _evict_expired(self) -> None:
        now = self._clock()
        self._clean = {k: v for k, v in self._clean.items() if (now - v[0]) < self._ttl}
        self._previews = {k: v for k, v in self._previews.items() if (now - v[0]) < self._ttl}
        self._diffs = {k: v for k, v in self._diffs.items() if (now - v[0]) < self._ttl}
        self._quarantine = {
            k: v for k, v in self._quarantine.items() if (now - v[0]) < self._ttl
        }
        self._audits = [item for item in self._audits if (now - item[0]) < self._ttl]

    def put_clean(
        self,
        case_id: str,
        dcm_bytes: bytes,
        audits: list[AuditRecord],
        before_png: bytes | None = None,
        after_png: bytes | None = None,
        diff_summary: dict[str, Any] | None = None,
    ) -> None:
        self._evict_expired()
        now = self._clock()
        self._clean[case_id] = (now, dcm_bytes)
        if before_png is not None and after_png is not None:
            self._previews[case_id] = (now, before_png, after_png)
        if diff_summary is not None:
            self._diffs[case_id] = (now, diff_summary)
        self._quarantine.pop(case_id, None)
        self._audits.extend((now, rec) for rec in audits)

    def put_quarantine(
        self,
        result: PipelineResult,
        audits: list[AuditRecord],
        diff_summary: dict[str, Any] | None = None,
    ) -> None:
        self._evict_expired()
        now = self._clock()
        self._quarantine[result.hashed_case_id] = (now, result)
        self._clean.pop(result.hashed_case_id, None)
        self._previews.pop(result.hashed_case_id, None)
        if diff_summary is not None:
            self._diffs[result.hashed_case_id] = (now, diff_summary)
        self._audits.extend((now, rec) for rec in audits)

    def get_clean(self, case_id: str) -> bytes | None:
        self._evict_expired()
        entry = self._clean.get(case_id)
        return entry[1] if entry is not None else None

    def get_preview(self, case_id: str, stage: Literal["before", "after"]) -> bytes | None:
        self._evict_expired()
        entry = self._previews.get(case_id)
        if entry is None:
            return None
        return entry[1] if stage == "before" else entry[2]

    def list_quarantined(self) -> list[PipelineResult]:
        self._evict_expired()
        return [item[1] for item in self._quarantine.values()]

    def resolve_quarantined(
        self,
        case_id: str,
        decision: str,
        reason_code: str,
    ) -> PipelineResult | None:
        self._evict_expired()
        entry = self._quarantine.pop(case_id, None)
        if entry is None:
            return None
        now = self._clock()
        self._audits.append(
            (
                now,
                AuditRecord(
                    action=f"manual_review_{decision}",
                    tag_category=reason_code,
                    hashed_case_id=case_id,
                    outcome=PipelineStatus.QUARANTINE,
                    quarantine_reason=entry[1].reasons[0] if entry[1].reasons else None,
                    profile_version=entry[1].profile_version,
                ),
            )
        )
        return entry[1]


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

    rows = int(orig_ds.get("Rows", 0))
    cols = int(orig_ds.get("Columns", 0))
    frames = int(orig_ds.get("NumberOfFrames", 1))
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


def _cors_origins() -> list[str]:
    extra = os.environ.get("MEDDEID_CORS_ORIGINS", "").strip()
    origins = list(DEFAULT_CORS_ORIGINS)
    if extra:
        origins.extend(item.strip() for item in extra.split(",") if item.strip())
    return list(dict.fromkeys(origins))


def create_app(
    profile_path: Path | str = DEFAULT_PROFILE_PATH,
    ttl_seconds: int = DEFAULT_TTL_SECONDS,
    clock: Callable[[], float] = time.monotonic,
    benchmark_json_path: Path | str = DEFAULT_BENCHMARK_JSON,
    risk_json_path: Path | str = DEFAULT_RISK_JSON,
    tcia_2d_json_path: Path | str = DEFAULT_TCIA_2D_JSON,
    allow_noop_ocr: bool = False,
) -> FastAPI:
    app = FastAPI(
        title="MedDeID-VN Platform API",
        version="0.2.0",
        description=DISCLAIMER_BANNER,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_cors_origins(),
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["*"],
    )
    store = InMemoryCaseStore(ttl_seconds=ttl_seconds, clock=clock)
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
        if raw_onnx and Path(raw_onnx).is_file():
            return (
                "hybrid_onnx"
                if _is_onnx_ready(raw_onnx, parsed_conf)
                else "hybrid_onnx_misconfigured"
            )
        return "rapidocr"

    def _process_dataset(
        ds: Dataset,
        ocr_mode: OcrMode | None,
        strict_full_image: bool,
    ) -> dict[str, Any]:
        requested_mode = (
            ocr_mode if ocr_mode is not None else os.environ.get("MEDDEID_OCR_MODE", "rapidocr")
        ).strip().lower() or "rapidocr"
        if requested_mode == "noop" and not noop_allowed:
            raise HTTPException(status_code=400, detail="noop OCR mode is disabled")

        try:
            key = load_project_key()
        except InvalidProjectKeyError:
            held = evaluate_quarantine_gate(
                "case_unkeyed",
                profile,
                [QuarantineReason.MISSING_OR_INVALID_KEY],
            )
            store.put_quarantine(held, [])
            return {
                **held.model_dump(),
                "has_preview": False,
                "diff_summary": None,
                "ttl_seconds": ttl_seconds,
                "banner": DISCLAIMER_BANNER,
            }

        try:
            ocr_engine, _ = build_ocr_engine_from_env(mode=ocr_mode)
        except OcrEngineConfigError:
            sop_uid = str(ds.get("SOPInstanceUID", "")).strip()
            study_token = sop_uid if sop_uid else f"anon:{uuid.uuid4().hex}"
            case_id = hash_case_id(key, f"ocr_cfg:{study_token}:{ocr_mode or 'env'}")
            held = evaluate_quarantine_gate(
                case_id,
                profile,
                [QuarantineReason.PIXEL_DECODE_OR_OCR_ERROR],
            )
            audit = AuditRecord(
                action="pixel_ocr_init",
                tag_category="pixel_ocr",
                hashed_case_id=case_id,
                outcome=PipelineStatus.QUARANTINE,
                quarantine_reason=QuarantineReason.PIXEL_DECODE_OR_OCR_ERROR,
                profile_version=profile_version,
            )
            store.put_quarantine(held, [audit])
            return {
                **held.model_dump(),
                "has_preview": False,
                "diff_summary": None,
                "ttl_seconds": ttl_seconds,
                "banner": DISCLAIMER_BANNER,
            }
        before_arr: np.ndarray[Any, Any] | None = None
        try:
            before_arr = np.asarray(ds.pixel_array).copy()
        except Exception:
            before_arr = None

        clean_ds, result, audits = run_deid_pipeline(
            ds,
            key,
            profile,
            ocr_engine,
            strict_full_image=strict_full_image,
        )
        if result.status is PipelineStatus.QUARANTINE or clean_ds is None:
            diff_summary = _build_diff_summary(ds, None, key, profile)
            store.put_quarantine(result, audits, diff_summary=diff_summary)
            return {
                **result.model_dump(),
                "has_preview": False,
                "diff_summary": diff_summary,
                "ttl_seconds": ttl_seconds,
                "banner": DISCLAIMER_BANNER,
            }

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
        store.put_clean(
            result.hashed_case_id,
            buf.getvalue(),
            audits,
            before_png=before_png,
            after_png=after_png,
            diff_summary=diff_summary,
        )
        return {
            **result.model_dump(),
            "has_preview": before_png is not None and after_png is not None,
            "diff_summary": diff_summary,
            "ttl_seconds": ttl_seconds,
            "banner": DISCLAIMER_BANNER,
        }

    @app.get("/health")
    def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "profile_version": profile_version,
            "ocr_engine_mode": _default_ocr_mode(),
            "ttl_seconds": ttl_seconds,
            "in_memory_only": True,
            "banner": DISCLAIMER_BANNER,
        }

    @app.post("/deidentify")
    async def deidentify(
        file: UploadFile = File(...),  # noqa: B008
        ocr_mode: OcrMode | None = Query(default=None),  # noqa: B008
        strict_full_image: bool = Query(default=False),
    ) -> dict[str, Any]:
        requested_mode = (
            ocr_mode if ocr_mode is not None else os.environ.get("MEDDEID_OCR_MODE", "rapidocr")
        ).strip().lower() or "rapidocr"
        if requested_mode == "noop" and not noop_allowed:
            raise HTTPException(status_code=400, detail="noop OCR mode is disabled")
        raw_bytes = await file.read()
        try:
            key = load_project_key()
        except InvalidProjectKeyError:
            held = evaluate_quarantine_gate(
                "case_unkeyed",
                profile,
                [QuarantineReason.MISSING_OR_INVALID_KEY],
            )
            store.put_quarantine(held, [])
            return {
                **held.model_dump(),
                "has_preview": False,
                "diff_summary": None,
                "ttl_seconds": ttl_seconds,
                "banner": DISCLAIMER_BANNER,
            }

        try:
            ds = dcmread(io.BytesIO(raw_bytes))
        except Exception:
            case_id = hash_case_id(key, f"corrupt:{len(raw_bytes)}")
            held = evaluate_quarantine_gate(case_id, profile, [QuarantineReason.CORRUPT_INPUT])
            store.put_quarantine(held, [])
            return {
                **held.model_dump(),
                "has_preview": False,
                "diff_summary": None,
                "ttl_seconds": ttl_seconds,
                "banner": DISCLAIMER_BANNER,
            }

        return _process_dataset(ds, ocr_mode=ocr_mode, strict_full_image=strict_full_image)

    @app.post("/demo/synthetic")
    def demo_synthetic(
        ocr_mode: OcrMode | None = Query(default=None),  # noqa: B008
        strict_full_image: bool = Query(default=False),
    ) -> dict[str, Any]:
        ds = _make_synthetic_demo_dicom()
        return _process_dataset(ds, ocr_mode=ocr_mode, strict_full_image=strict_full_image)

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
