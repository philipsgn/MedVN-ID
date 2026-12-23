"""Stage 3: ROI selection, Vietnamese burn-in OCR/regex, safe-mode redaction, and 2nd-pass check."""

from __future__ import annotations

import copy
import importlib
import re
from typing import Any, Protocol

import numpy as np
from numpy.typing import NDArray
from pydantic import BaseModel, ConfigDict, Field, model_validator
from pydicom.dataset import Dataset
from pydicom.tag import Tag

from meddeid_vn.config import ProfileConfig
from meddeid_vn.models import QuarantineReason

BURNED_IN_ANNOTATION_TAG = Tag(0x0028, 0x0301)
DEFAULT_BORDER_FRACTION = 0.12

_VN_PHI_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "vn_label",
        re.compile(
            r"\b(?:họ\s*(?:và\s*)?tên|ngày\s*sinh|mã\s*(?:bn|bệnh\s*nhân)|cccd|cmnd|bhyt)\b",
            re.IGNORECASE,
        ),
    ),
    ("cccd", re.compile(r"\b\d{12}\b")),
    ("bhyt", re.compile(r"\b[A-Z]{2}\d{13}\b")),
    ("dob", re.compile(r"\b\d{1,2}[/-]\d{1,2}[/-](?:19|20)\d{2}\b")),
)


class BoundingBox(BaseModel):
    """Axis-aligned pixel box [x0, x1) x [y0, y1)."""

    model_config = ConfigDict(extra="forbid")

    x0: int = Field(ge=0)
    y0: int = Field(ge=0)
    x1: int = Field(ge=0)
    y1: int = Field(ge=0)

    @model_validator(mode="after")
    def validate_bounds(self) -> BoundingBox:
        if self.x0 > self.x1 or self.y0 > self.y1:
            raise ValueError("BoundingBox coordinates must satisfy x0 <= x1 and y0 <= y1")
        return self


class OcrDetection(BaseModel):
    """Single OCR detection span (used transiently in memory; never logged)."""

    model_config = ConfigDict(extra="forbid")

    box: BoundingBox
    text: str
    confidence: float = Field(ge=0.0, le=1.0)


class PixelReport(BaseModel):
    """PHI-free summary of Stage 3 pixel burn-in detection and redaction."""

    model_config = ConfigDict(extra="forbid")

    frames_processed: int = 0
    rois_checked: int = 0
    boxes_redacted: int = 0
    matched_phi_categories: list[str] = Field(default_factory=list)
    second_pass_executed: bool = False
    burned_in_annotation: str = "YES"
    quarantine_reasons: list[QuarantineReason] = Field(default_factory=list)


class OcrEngine(Protocol):
    """Minimal protocol for pluggable CPU OCR engines (RapidOCR/PaddleOCR/stubs)."""

    def detect(self, frame: NDArray[Any]) -> list[OcrDetection]: ...


def _to_uint8_ocr_frame(frame: NDArray[Any]) -> NDArray[np.uint8]:
    """Normalize arbitrary DICOM frame dtypes safely to uint8 [0, 255] for OCR."""
    if frame.dtype == np.uint8:
        return frame
    arr = frame.astype(np.float32, copy=False)
    min_val = float(np.min(arr))
    max_val = float(np.max(arr))
    if max_val <= min_val:
        return np.zeros(arr.shape, dtype=np.uint8)
    scaled = (arr - min_val) * (255.0 / (max_val - min_val))
    return np.clip(scaled, 0.0, 255.0).astype(np.uint8)


class RapidOcrAdapter:
    """Lazy wrapper around rapidocr-onnxruntime to keep core installs lightweight."""

    def __init__(self, scan_border_strips: bool = True) -> None:
        module = importlib.import_module("rapidocr_onnxruntime")
        self._engine: Any = module.RapidOCR()
        self._scan_border_strips = scan_border_strips

    def _run_raw(self, frame_u8: NDArray[np.uint8], y_offset: int = 0) -> list[OcrDetection]:
        result, _ = self._engine(frame_u8)
        if not result:
            return []
        detections: list[OcrDetection] = []
        for item in result:
            quad, text, score = item[0], str(item[1]), float(item[2])
            xs = [int(pt[0]) for pt in quad]
            ys = [int(pt[1]) + y_offset for pt in quad]
            detections.append(
                OcrDetection(
                    box=BoundingBox(
                        x0=max(0, min(xs)),
                        y0=max(0, min(ys)),
                        x1=max(0, max(xs)),
                        y1=max(0, max(ys)),
                    ),
                    text=text,
                    confidence=max(0.0, min(1.0, score)),
                )
            )
        return detections

    def detect(self, frame: NDArray[Any]) -> list[OcrDetection]:
        frame_u8 = _to_uint8_ocr_frame(frame)
        detections = self._run_raw(frame_u8, y_offset=0)
        height = int(frame_u8.shape[0])
        if self._scan_border_strips and height >= 256:
            band_y = max(32, int(height * DEFAULT_BORDER_FRACTION))
            gap = 32
            width = int(frame_u8.shape[1])
            # Pad to >= min(width, 736) so RapidOCR runs at 1:1 scale instead of upscaling 96px.
            canvas_h = max(2 * band_y + gap, min(width, 736))
            canvas = np.zeros((canvas_h, *frame_u8.shape[1:]), dtype=np.uint8)
            canvas[0:band_y] = frame_u8[0:band_y]
            bottom_start = band_y + gap
            bottom_end = bottom_start + band_y
            canvas[bottom_start:bottom_end] = frame_u8[height - band_y : height]

            shift = height - band_y - bottom_start
            for det in self._run_raw(canvas, y_offset=0):
                mid_y = (det.box.y0 + det.box.y1) // 2
                if mid_y < band_y + gap // 2:
                    y0 = max(0, min(band_y, det.box.y0))
                    y1 = max(y0, min(band_y, det.box.y1))
                elif det.box.y0 < bottom_end:
                    y0 = max(height - band_y, det.box.y0 + shift)
                    y1 = min(height, det.box.y1 + shift)
                else:
                    continue
                if y1 > y0:
                    detections.append(
                        OcrDetection(
                            box=BoundingBox(x0=det.box.x0, y0=y0, x1=det.box.x1, y1=y1),
                            text=det.text,
                            confidence=det.confidence,
                        )
                    )
        return detections


def match_vietnamese_phi_patterns(text: str) -> list[str]:
    """Return matched Vietnamese PHI pattern categories only (never raw matched text)."""
    return [name for name, pattern in _VN_PHI_PATTERNS if pattern.search(text)]


def _clamp_box(x0: int, y0: int, x1: int, y1: int, width: int, height: int) -> BoundingBox | None:
    cx0 = max(0, min(width, x0))
    cy0 = max(0, min(height, y0))
    cx1 = max(0, min(width, x1))
    cy1 = max(0, min(height, y1))
    if cx1 <= cx0 or cy1 <= cy0:
        return None
    return BoundingBox(x0=cx0, y0=cy0, x1=cx1, y1=cy1)


def compute_active_rois(
    ds: Dataset,
    height: int,
    width: int,
    strict_full_image: bool = False,
) -> list[BoundingBox]:
    """Compute active burn-in scan ROIs for ultrasound (0018,6011) or 2D X-ray images."""
    if height <= 0 or width <= 0:
        return []
    if strict_full_image:
        return [BoundingBox(x0=0, y0=0, x1=width, y1=height)]

    modality = str(ds.get("Modality", "")).strip().upper()
    if modality == "US" and "SequenceOfUltrasoundRegions" in ds:
        regions = ds.SequenceOfUltrasoundRegions
        xs0: list[int] = []
        ys0: list[int] = []
        xs1: list[int] = []
        ys1: list[int] = []
        for item in regions:
            if all(
                k in item
                for k in (
                    "RegionLocationMinX0",
                    "RegionLocationMinY0",
                    "RegionLocationMaxX1",
                    "RegionLocationMaxY1",
                )
            ):
                xs0.append(int(item.RegionLocationMinX0))
                ys0.append(int(item.RegionLocationMinY0))
                xs1.append(int(item.RegionLocationMaxX1))
                ys1.append(int(item.RegionLocationMaxY1))
        if xs0 and ys0 and xs1 and ys1:
            ux0 = max(0, min(width, min(xs0)))
            uy0 = max(0, min(height, min(ys0)))
            ux1 = max(0, min(width, max(xs1)))
            uy1 = max(0, min(height, max(ys1)))
            candidates = (
                _clamp_box(0, 0, width, uy0, width, height),
                _clamp_box(0, uy1, width, height, width, height),
                _clamp_box(0, uy0, ux0, uy1, width, height),
                _clamp_box(ux1, uy0, width, uy1, width, height),
            )
            return [box for box in candidates if box is not None]

    band_y = max(1, int(height * DEFAULT_BORDER_FRACTION))
    band_x = max(1, int(width * DEFAULT_BORDER_FRACTION))
    border_candidates = (
        _clamp_box(0, 0, width, band_y, width, height),
        _clamp_box(0, height - band_y, width, height, width, height),
        _clamp_box(0, band_y, band_x, height - band_y, width, height),
        _clamp_box(width - band_x, band_y, width, height - band_y, width, height),
    )
    return [box for box in border_candidates if box is not None]


def _boxes_intersect(a: BoundingBox, b: BoundingBox) -> bool:
    return a.x0 < b.x1 and b.x0 < a.x1 and a.y0 < b.y1 and b.y0 < a.y1


def _append_unique(target: list[QuarantineReason], reason: QuarantineReason) -> None:
    if reason not in target:
        target.append(reason)


def _split_frames(arr: NDArray[Any], samples_per_pixel: int) -> tuple[list[NDArray[Any]], bool]:
    if arr.ndim == 2:
        return [arr], False
    if arr.ndim == 3 and samples_per_pixel > 1:
        return [arr], False
    if arr.ndim in (3, 4):
        return [arr[i] for i in range(arr.shape[0])], True
    raise ValueError(f"Unsupported pixel array rank: {arr.ndim}")


def redact_burned_in_text(
    ds: Dataset,
    profile: ProfileConfig,
    ocr_engine: OcrEngine,
    strict_full_image: bool = False,
) -> tuple[Dataset, PixelReport]:
    """Redact all OCR-detected text spans in active ROIs and run mandatory 2nd-pass OCR."""
    out = copy.deepcopy(ds)
    report = PixelReport()

    try:
        raw_arr = np.array(out.pixel_array, copy=True)
        samples_per_pixel = int(out.get("SamplesPerPixel", 1))
        frames, is_multiframe = _split_frames(raw_arr, samples_per_pixel)
    except Exception:
        _append_unique(report.quarantine_reasons, QuarantineReason.PIXEL_DECODE_OR_OCR_ERROR)
        out.add_new(BURNED_IN_ANNOTATION_TAG, "CS", "YES")
        report.burned_in_annotation = "YES"
        return out, report

    height, width = int(frames[0].shape[0]), int(frames[0].shape[1])
    rois = compute_active_rois(out, height=height, width=width, strict_full_image=strict_full_image)
    report.rois_checked = len(rois)
    threshold = profile.quarantine.ocr_confidence_threshold
    pad = profile.quarantine.redaction_padding_px
    matched_categories: set[str] = set()

    for frame in frames:
        report.frames_processed += 1
        try:
            detections = ocr_engine.detect(frame)
        except Exception:
            _append_unique(report.quarantine_reasons, QuarantineReason.PIXEL_DECODE_OR_OCR_ERROR)
            break

        for det in detections:
            if not any(_boxes_intersect(det.box, roi) for roi in rois):
                continue
            matched_categories.update(match_vietnamese_phi_patterns(det.text))
            if det.confidence < threshold:
                _append_unique(report.quarantine_reasons, QuarantineReason.LOW_OCR_CONFIDENCE)
            clipped = _clamp_box(
                det.box.x0 - pad,
                det.box.y0 - pad,
                det.box.x1 + pad,
                det.box.y1 + pad,
                width,
                height,
            )
            if clipped is not None:
                frame[clipped.y0 : clipped.y1, clipped.x0 : clipped.x1] = 0
                report.boxes_redacted += 1

        if profile.quarantine.require_second_pass_ocr:
            report.second_pass_executed = True
            try:
                residual = ocr_engine.detect(frame)
            except Exception:
                _append_unique(
                    report.quarantine_reasons,
                    QuarantineReason.PIXEL_DECODE_OR_OCR_ERROR,
                )
                break
            if any(_boxes_intersect(det.box, roi) for det in residual for roi in rois):
                _append_unique(
                    report.quarantine_reasons,
                    QuarantineReason.RESIDUAL_TEXT_SECOND_PASS,
                )

    modified = np.stack(frames, axis=0) if is_multiframe else frames[0]
    out.PixelData = modified.astype(raw_arr.dtype, copy=False).tobytes()
    report.matched_phi_categories = sorted(matched_categories)

    status_flag = "YES" if report.quarantine_reasons else "NO"
    out.add_new(BURNED_IN_ANNOTATION_TAG, "CS", status_flag)
    report.burned_in_annotation = status_flag
    return out, report
