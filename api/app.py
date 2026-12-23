"""FastAPI backend with strict in-memory 15-minute auto-delete TTL (synthetic demo only)."""

from __future__ import annotations

import io
import json
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, File, HTTPException, Query, Response, UploadFile
from pydantic import BaseModel, ConfigDict, Field
from pydicom import dcmread, dcmwrite

from meddeid_vn.config import DISCLAIMER_BANNER, load_profile
from meddeid_vn.crypto import InvalidProjectKeyError, hash_case_id, load_project_key
from meddeid_vn.models import AuditRecord, PipelineResult, PipelineStatus, QuarantineReason
from meddeid_vn.pixel import OcrDetection, OcrEngine, RapidOcrAdapter
from meddeid_vn.quarantine import evaluate_quarantine_gate, run_deid_pipeline

DEFAULT_TTL_SECONDS = 900
DEFAULT_PROFILE_PATH = Path("profiles/vn_strict_v1.yaml")
DEFAULT_BENCHMARK_JSON = Path("data/output/benchmarks/latest_report.json")


class _NoOpOcrEngine:
    def detect(self, frame: object) -> list[OcrDetection]:
        return []


class ReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["approve", "reject"]
    reason_code: str = Field(min_length=1, max_length=64)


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
        self._quarantine: dict[str, tuple[float, PipelineResult]] = {}
        self._audits: list[tuple[float, AuditRecord]] = []

    def _evict_expired(self) -> None:
        now = self._clock()
        self._clean = {k: v for k, v in self._clean.items() if (now - v[0]) < self._ttl}
        self._quarantine = {
            k: v for k, v in self._quarantine.items() if (now - v[0]) < self._ttl
        }
        self._audits = [item for item in self._audits if (now - item[0]) < self._ttl]

    def put_clean(self, case_id: str, dcm_bytes: bytes, audits: list[AuditRecord]) -> None:
        self._evict_expired()
        now = self._clock()
        self._clean[case_id] = (now, dcm_bytes)
        self._quarantine.pop(case_id, None)
        self._audits.extend((now, rec) for rec in audits)

    def put_quarantine(self, result: PipelineResult, audits: list[AuditRecord]) -> None:
        self._evict_expired()
        now = self._clock()
        self._quarantine[result.hashed_case_id] = (now, result)
        self._clean.pop(result.hashed_case_id, None)
        self._audits.extend((now, rec) for rec in audits)

    def get_clean(self, case_id: str) -> bytes | None:
        self._evict_expired()
        entry = self._clean.get(case_id)
        return entry[1] if entry is not None else None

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


def create_app(
    profile_path: Path | str = DEFAULT_PROFILE_PATH,
    ttl_seconds: int = DEFAULT_TTL_SECONDS,
    clock: Callable[[], float] = time.monotonic,
    benchmark_json_path: Path | str = DEFAULT_BENCHMARK_JSON,
) -> FastAPI:
    app = FastAPI(
        title="MedDeID-VN Demo API",
        version="0.1.0",
        description=DISCLAIMER_BANNER,
    )
    store = InMemoryCaseStore(ttl_seconds=ttl_seconds, clock=clock)
    profile = load_profile(profile_path)
    profile_version = f"{profile.profile_id}@{profile.version}"
    bench_path = Path(benchmark_json_path)

    @app.get("/health")
    def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "profile_version": profile_version,
            "ttl_seconds": ttl_seconds,
            "in_memory_only": True,
            "banner": DISCLAIMER_BANNER,
        }

    @app.post("/deidentify")
    async def deidentify(
        file: UploadFile = File(...),  # noqa: B008
        ocr_mode: Literal["rapidocr", "noop"] = Query(default="rapidocr"),
        strict_full_image: bool = Query(default=False),
    ) -> dict[str, Any]:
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
            return {**held.model_dump(), "ttl_seconds": ttl_seconds, "banner": DISCLAIMER_BANNER}

        try:
            ds = dcmread(io.BytesIO(raw_bytes))
        except Exception:
            case_id = hash_case_id(key, f"corrupt:{len(raw_bytes)}")
            held = evaluate_quarantine_gate(case_id, profile, [QuarantineReason.CORRUPT_INPUT])
            store.put_quarantine(held, [])
            return {**held.model_dump(), "ttl_seconds": ttl_seconds, "banner": DISCLAIMER_BANNER}

        ocr_engine: OcrEngine = RapidOcrAdapter() if ocr_mode == "rapidocr" else _NoOpOcrEngine()
        clean_ds, result, audits = run_deid_pipeline(
            ds,
            key,
            profile,
            ocr_engine,
            strict_full_image=strict_full_image,
        )
        if result.status is PipelineStatus.QUARANTINE or clean_ds is None:
            store.put_quarantine(result, audits)
            return {**result.model_dump(), "ttl_seconds": ttl_seconds, "banner": DISCLAIMER_BANNER}

        buf = io.BytesIO()
        dcmwrite(buf, clean_ds, enforce_file_format=True)
        store.put_clean(result.hashed_case_id, buf.getvalue(), audits)
        return {**result.model_dump(), "ttl_seconds": ttl_seconds, "banner": DISCLAIMER_BANNER}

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
        data: dict[str, Any] = json.loads(bench_path.read_text(encoding="utf-8"))
        return {"executed": True, "report": data, "banner": DISCLAIMER_BANNER}

    return app


app = create_app()
