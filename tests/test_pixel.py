"""Unit tests for Stage 3 pixel burn-in detection, redaction, and 2nd-pass check."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray
from pydicom.dataset import Dataset, FileMetaDataset
from pydicom.sequence import Sequence
from pydicom.uid import UID, ExplicitVRLittleEndian

from meddeid_vn.config import load_profile
from meddeid_vn.models import QuarantineReason
from meddeid_vn.pixel import (
    BoundingBox,
    OcrDetection,
    RapidOcrAdapter,
    compute_active_rois,
    match_vietnamese_phi_patterns,
    redact_burned_in_text,
)

PROFILE_PATH = Path("profiles/vn_strict_v1.yaml")


class _StubOcrEngine:
    """Deterministic in-memory OCR stub for unit tests."""

    def __init__(self, pass1: list[OcrDetection], pass2: list[OcrDetection]) -> None:
        self._pass1 = pass1
        self._pass2 = pass2
        self.calls = 0

    def detect(self, frame: NDArray[Any]) -> list[OcrDetection]:
        self.calls += 1
        return list(self._pass1) if self.calls == 1 else list(self._pass2)


def _make_2d_dicom(
    modality: str = "CR",
    array: NDArray[Any] | None = None,
) -> Dataset:
    meta = FileMetaDataset()
    meta.MediaStorageSOPClassUID = UID("1.2.840.10008.5.1.4.1.1.1")
    meta.MediaStorageSOPInstanceUID = UID("1.2.826.0.1.3680043.8.498.30001")
    meta.TransferSyntaxUID = ExplicitVRLittleEndian

    pixels = array if array is not None else np.full((64, 64), 200, dtype=np.uint8)
    ds = Dataset()
    ds.file_meta = meta
    ds.Modality = modality
    ds.SOPClassUID = UID("1.2.840.10008.5.1.4.1.1.1")
    ds.SOPInstanceUID = UID("1.2.826.0.1.3680043.8.498.30001")
    ds.StudyInstanceUID = UID("1.2.826.0.1.3680043.8.498.30002")
    ds.SeriesInstanceUID = UID("1.2.826.0.1.3680043.8.498.30003")
    ds.PhotometricInterpretation = "MONOCHROME2"
    ds.SamplesPerPixel = 1
    ds.PixelRepresentation = 0

    if pixels.ndim == 3:
        ds.NumberOfFrames = pixels.shape[0]
        ds.Rows = pixels.shape[1]
        ds.Columns = pixels.shape[2]
    else:
        ds.Rows = pixels.shape[0]
        ds.Columns = pixels.shape[1]

    bits = pixels.dtype.itemsize * 8
    ds.BitsAllocated = bits
    ds.BitsStored = bits
    ds.HighBit = bits - 1
    ds.PixelData = pixels.tobytes()
    return ds


def test_vietnamese_phi_regex_matches_cccd_bhyt_dob_and_labels() -> None:
    sample = "Họ và tên: NGUYEN SYNTH | CCCD 079099001234 | BHYT DN4790123456789 | 15/08/1985"
    categories = match_vietnamese_phi_patterns(sample)
    assert "vn_label" in categories
    assert "cccd" in categories
    assert "bhyt" in categories
    assert "dob" in categories
    joined = " ".join(categories)
    assert "079099001234" not in joined
    assert "DN4790123456789" not in joined
    assert "NGUYEN SYNTH" not in joined


def test_ultrasound_roi_uses_sequence_0018_6011() -> None:
    ds = _make_2d_dicom(modality="US", array=np.full((100, 120), 150, dtype=np.uint8))
    region = Dataset()
    region.RegionLocationMinX0 = 20
    region.RegionLocationMinY0 = 15
    region.RegionLocationMaxX1 = 100
    region.RegionLocationMaxY1 = 85
    ds.SequenceOfUltrasoundRegions = Sequence([region])

    rois = compute_active_rois(ds, height=100, width=120)
    assert len(rois) == 4
    # Diagnostic interior box should NOT be fully covered by peripheral ROIs.
    center_covered = any(
        r.x0 <= 60 < r.x1 and r.y0 <= 50 < r.y1
        for r in rois
    )
    assert center_covered is False
    # Top header strip above Y0=15 must be included.
    assert any(r.y0 == 0 and r.y1 == 15 for r in rois)


def test_safe_mode_redacts_all_text_in_roi_and_passes_second_pass() -> None:
    profile = load_profile(PROFILE_PATH)
    ds = _make_2d_dicom(modality="CR", array=np.full((100, 100), 200, dtype=np.uint8))
    # Non-regex text inside top border strip (y=2..10, x=5..30) must STILL be redacted in safe mode.
    detection = OcrDetection(
        box=BoundingBox(x0=5, y0=2, x1=30, y1=10),
        text="ROOM 04 PORTABLE",
        confidence=0.95,
    )
    engine = _StubOcrEngine(pass1=[detection], pass2=[])

    out, report = redact_burned_in_text(ds, profile, engine)

    arr = out.pixel_array
    assert np.all(arr[2:10, 5:30] == 0)
    assert arr[50, 50] == 200
    assert report.boxes_redacted == 1
    assert report.second_pass_executed is True
    assert report.quarantine_reasons == []
    assert str(out.BurnedInAnnotation) == "NO"
    assert "ROOM 04 PORTABLE" not in report.model_dump_json()


def test_low_ocr_confidence_triggers_quarantine() -> None:
    profile = load_profile(PROFILE_PATH)
    ds = _make_2d_dicom(modality="CR", array=np.full((100, 100), 200, dtype=np.uint8))
    low_conf = OcrDetection(
        box=BoundingBox(x0=5, y0=2, x1=25, y1=10),
        text="SYNTH BLUR",
        confidence=0.40,
    )
    engine = _StubOcrEngine(pass1=[low_conf], pass2=[])

    out, report = redact_burned_in_text(ds, profile, engine)

    assert QuarantineReason.LOW_OCR_CONFIDENCE in report.quarantine_reasons
    assert str(out.BurnedInAnnotation) == "YES"


def test_second_pass_residual_text_triggers_quarantine() -> None:
    profile = load_profile(PROFILE_PATH)
    ds = _make_2d_dicom(modality="CR", array=np.full((100, 100), 200, dtype=np.uint8))
    det = OcrDetection(
        box=BoundingBox(x0=5, y0=2, x1=25, y1=10),
        text="SYNTH RESIDUAL",
        confidence=0.92,
    )
    engine = _StubOcrEngine(pass1=[det], pass2=[det])

    out, report = redact_burned_in_text(ds, profile, engine)

    assert QuarantineReason.RESIDUAL_TEXT_SECOND_PASS in report.quarantine_reasons
    assert str(out.BurnedInAnnotation) == "YES"


def test_multiframe_pixel_redaction_preserves_shape_and_dtype() -> None:
    profile = load_profile(PROFILE_PATH)
    frames = np.full((2, 32, 32), 1000, dtype=np.uint16)
    ds = _make_2d_dicom(modality="US", array=frames)

    class _PerFrameStub:
        def __init__(self) -> None:
            self.calls = 0

        def detect(self, frame: NDArray[Any]) -> list[OcrDetection]:
            self.calls += 1
            if self.calls in (1, 3):
                return [
                    OcrDetection(
                        box=BoundingBox(x0=1, y0=0, x1=10, y1=3),
                        text="US HEADER",
                        confidence=0.95,
                    )
                ]
            return []

    out, report = redact_burned_in_text(ds, profile, _PerFrameStub())

    out_arr = out.pixel_array
    assert out_arr.shape == (2, 32, 32)
    assert out_arr.dtype == np.uint16
    assert str(out.PhotometricInterpretation) == "MONOCHROME2"
    assert np.all(out_arr[:, 0:3, 1:10] == 0)
    assert out_arr[0, 16, 16] == 1000
    assert report.frames_processed == 2
    assert report.boxes_redacted == 2
    assert report.quarantine_reasons == []


def test_redaction_padding_expands_box_for_diacritics() -> None:
    profile = load_profile(PROFILE_PATH)
    ds = _make_2d_dicom(modality="CR", array=np.full((100, 100), 200, dtype=np.uint8))
    det = OcrDetection(
        box=BoundingBox(x0=20, y0=6, x1=30, y1=10),
        text="SYNTH DIACRITIC",
        confidence=0.95,
    )
    out, report = redact_burned_in_text(ds, profile, _StubOcrEngine([det], []))
    arr = out.pixel_array
    pad = profile.quarantine.redaction_padding_px
    assert pad == 6
    # Expanded vertically by +-6 px (clamped at 0..16) and horizontally 14..36.
    assert np.all(arr[0 : 10 + pad, 20 - pad : 30 + pad] == 0)
    assert arr[50, 50] == 200
    assert report.quarantine_reasons == []


def test_rapidocr_adapter_border_strip_y_offset_mapping() -> None:
    calls: list[tuple[int, int]] = []
    band_y = max(32, int(400 * 0.12))
    bottom_start = band_y + 32

    def _fake_engine(img: NDArray[Any]) -> tuple[list[Any], None]:
        shape = (int(img.shape[0]), int(img.shape[1]))
        calls.append(shape)
        if shape == (400, 300):
            return ([([[10, 5], [50, 5], [50, 15], [10, 15]], "FULL", 0.9)], None)
        return (
            [
                ([[10, 5], [50, 5], [50, 15], [10, 15]], "TOP", 0.9),
                (
                    [
                        [10, bottom_start + 5],
                        [50, bottom_start + 5],
                        [50, bottom_start + 15],
                        [10, bottom_start + 15],
                    ],
                    "BOT",
                    0.9,
                ),
                ([[10, 250], [50, 250], [50, 270], [10, 270]], "PAD_NOISE", 0.9),
            ],
            None,
        )

    adapter = object.__new__(RapidOcrAdapter)
    adapter._engine = _fake_engine
    adapter._scan_border_strips = True

    frame = np.zeros((400, 300), dtype=np.uint8)
    dets = adapter.detect(frame)

    expected_canvas_h = max(2 * band_y + 32, min(300, 736))
    assert calls == [(400, 300), (expected_canvas_h, 300)]
    assert [d.text for d in dets] == ["FULL", "TOP", "BOT"]
    assert (dets[0].box.y0, dets[0].box.y1) == (5, 15)
    assert (dets[1].box.y0, dets[1].box.y1) == (5, 15)
    assert (dets[2].box.y0, dets[2].box.y1) == (400 - band_y + 5, 400 - band_y + 15)

    calls.clear()
    adapter._scan_border_strips = False
    dets_off = adapter.detect(frame)
    assert calls == [(400, 300)]
    assert [d.text for d in dets_off] == ["FULL"]
