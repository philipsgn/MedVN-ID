"""Unit tests for Stage 3 ONNX burn-in detector, Hybrid engine, and YOLO dataset builder."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pytest
import yaml
from numpy.typing import NDArray
from pydicom.dataset import Dataset, FileMetaDataset
from pydicom.uid import UID, ExplicitVRLittleEndian

from meddeid_vn.config import load_profile
from meddeid_vn.models import QuarantineReason
from meddeid_vn.pixel import (
    BoundingBox,
    HybridBurnInOcrEngine,
    NoOpOcrEngine,
    OcrDetection,
    OcrEngineConfigError,
    OnnxBurnInDetector,
    RapidOcrAdapter,
    build_ocr_engine,
    build_ocr_engine_from_env,
    redact_burned_in_text,
)
from ml.dataset_builder import build_yolo_burnin_dataset

PROFILE_PATH = Path("profiles/vn_strict_v1.yaml")


class _FakeInput:
    name = "images"


class _FakeOnnxSession:
    def __init__(self, output: NDArray[np.float32]) -> None:
        self._output = output
        self.calls = 0

    def get_inputs(self) -> list[_FakeInput]:
        return [_FakeInput()]

    def run(self, _outputs: Any, feeds: dict[str, Any]) -> list[NDArray[np.float32]]:
        self.calls += 1
        assert "images" in feeds
        assert feeds["images"].shape == (1, 3, 200, 200)
        return [self._output]


def _make_cr_dicom(arr: NDArray[np.uint8]) -> Dataset:
    meta = FileMetaDataset()
    meta.MediaStorageSOPClassUID = UID("1.2.840.10008.5.1.4.1.1.1")
    meta.MediaStorageSOPInstanceUID = UID("1.2.826.0.1.3680043.8.498.99001")
    meta.TransferSyntaxUID = ExplicitVRLittleEndian
    ds = Dataset()
    ds.file_meta = meta
    ds.Modality = "CR"
    ds.SOPClassUID = meta.MediaStorageSOPClassUID
    ds.SOPInstanceUID = meta.MediaStorageSOPInstanceUID
    ds.StudyInstanceUID = UID("1.2.826.0.1.3680043.8.498.99002")
    ds.SeriesInstanceUID = UID("1.2.826.0.1.3680043.8.498.99003")
    ds.Rows = int(arr.shape[0])
    ds.Columns = int(arr.shape[1])
    ds.BitsAllocated = 8
    ds.BitsStored = 8
    ds.HighBit = 7
    ds.PixelRepresentation = 0
    ds.PhotometricInterpretation = "MONOCHROME2"
    ds.SamplesPerPixel = 1
    ds.PixelData = arr.tobytes()
    return ds


def test_build_yolo_burnin_dataset_creates_valid_splits_and_labels(tmp_path: Path) -> None:
    yaml_path = build_yolo_burnin_dataset(
        output_dir=tmp_path / "yolo",
        n_train=4,
        n_val=2,
        image_size=320,
        spans_per_image=6,
        seed=7,
    )
    assert yaml_path.exists()
    cfg = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))
    assert cfg["names"] == {0: "burned_in_phi"}
    assert len(list((tmp_path / "yolo" / "images" / "train").glob("*.png"))) == 4
    assert len(list((tmp_path / "yolo" / "images" / "val").glob("*.png"))) == 2

    label_files = list((tmp_path / "yolo" / "labels" / "train").glob("*.txt"))
    assert len(label_files) == 4
    rows = label_files[0].read_text(encoding="utf-8").strip().splitlines()
    assert len(rows) == 6
    for row in rows:
        parts = row.split()
        assert parts[0] == "0"
        vals = [float(v) for v in parts[1:]]
        assert all(0.0 <= v <= 1.0 for v in vals)

    # Strict leakage guard: training dataset builder must never reference eval PHI pool.
    builder_src = Path("ml/dataset_builder.py").read_text(encoding="utf-8")
    assert "EVAL_PHI_VALUES" not in builder_src

    from benchmarks.synthetic_burnin import EVAL_SIZES
    from ml.dataset_builder import _TRAIN_SIZES

    assert set(_TRAIN_SIZES).isdisjoint(set(EVAL_SIZES))
    with pytest.raises(ValueError, match="max_tuning_cxrs"):
        build_yolo_burnin_dataset(output_dir=tmp_path / "bad_hi", max_tuning_cxrs=14)
    with pytest.raises(ValueError, match="max_tuning_cxrs"):
        build_yolo_burnin_dataset(output_dir=tmp_path / "bad_neg", max_tuning_cxrs=-1)


def test_onnx_burnin_detector_letterbox_unscale_and_nms() -> None:
    # Frame 100x200 -> input 200x200 => scale=1.0, pad_x=0, pad_y=50.
    # Two overlapping boxes near top-right (cx=160, cy=58 => y=8 in original) + 1 low-conf box.
    raw = np.array(
        [
            [
                [160.0, 161.0, 40.0],  # cx
                [58.0, 58.0, 58.0],    # cy
                [40.0, 40.0, 30.0],    # w
                [12.0, 12.0, 10.0],    # h
                [0.92, 0.80, 0.10],    # score
            ]
        ],
        dtype=np.float32,
    )
    detector = OnnxBurnInDetector(
        model_path="unused.onnx",
        conf_threshold=0.25,
        iou_threshold=0.45,
        input_size=200,
        session=_FakeOnnxSession(raw),
    )

    dets = detector.detect(np.full((100, 200), 180, dtype=np.uint8))
    assert len(dets) == 1
    assert dets[0].text == "[ONNX_BURNIN_BOX]"
    assert (dets[0].box.x0, dets[0].box.y0, dets[0].box.x1, dets[0].box.y1) == (140, 2, 180, 14)


def test_hybrid_engine_redacts_missed_box_and_quarantines_residual() -> None:
    class _EmptyPrimary:
        def detect(self, frame: NDArray[Any]) -> list[OcrDetection]:
            return []

    class _DetectorStub:
        def __init__(self, persist_pass2: bool) -> None:
            self.calls = 0
            self.persist = persist_pass2

        def detect(self, frame: NDArray[Any]) -> list[OcrDetection]:
            self.calls += 1
            if self.calls == 1 or self.persist:
                return [
                    OcrDetection(
                        box=BoundingBox(x0=60, y0=2, x1=90, y1=10),
                        text="[ONNX_BURNIN_BOX]",
                        confidence=0.90,
                    )
                ]
            return []

    profile = load_profile(PROFILE_PATH)
    ds = _make_cr_dicom(np.full((100, 100), 200, dtype=np.uint8))

    out_clean, rep_clean = redact_burned_in_text(
        ds,
        profile,
        HybridBurnInOcrEngine(_EmptyPrimary(), _DetectorStub(persist_pass2=False)),
    )
    assert np.all(out_clean.pixel_array[2:10, 60:90] == 0)
    assert rep_clean.quarantine_reasons == []

    _, rep_quar = redact_burned_in_text(
        ds,
        profile,
        HybridBurnInOcrEngine(_EmptyPrimary(), _DetectorStub(persist_pass2=True)),
    )
    assert QuarantineReason.RESIDUAL_TEXT_SECOND_PASS in rep_quar.quarantine_reasons


def test_build_ocr_engine_factory_modes_and_fail_closed(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    noop = build_ocr_engine("noop")
    assert isinstance(noop, NoOpOcrEngine)
    assert noop.detect(np.zeros((16, 16), dtype=np.uint8)) == []

    rapid = build_ocr_engine("rapidocr")
    assert isinstance(rapid, RapidOcrAdapter)

    seen_paths: list[str] = []

    class _StubDetector:
        def __init__(self, model_path: str | Path, conf_threshold: float = 0.25) -> None:
            seen_paths.append(str(model_path))

        def detect(self, frame: NDArray[Any]) -> list[OcrDetection]:
            return []

    monkeypatch.setattr("meddeid_vn.pixel.OnnxBurnInDetector", _StubDetector)

    dummy_onnx = tmp_path / "dummy.onnx"
    dummy_onnx.write_bytes(b"placeholder")
    hybrid = build_ocr_engine("hybrid_onnx", dummy_onnx)
    assert isinstance(hybrid, HybridBurnInOcrEngine)
    assert seen_paths == [str(dummy_onnx)]

    with pytest.raises(OcrEngineConfigError):
        build_ocr_engine("hybrid_onnx", None)
    with pytest.raises(OcrEngineConfigError):
        build_ocr_engine("hybrid_onnx", tmp_path / "missing.onnx")
    with pytest.raises(OcrEngineConfigError):
        build_ocr_engine("unknown_mode")  # type: ignore[arg-type]

    auto_unset, mode_unset = build_ocr_engine_from_env(env={"MEDDEID_OCR_MODE": "auto"})
    assert isinstance(auto_unset, RapidOcrAdapter)
    assert mode_unset == "rapidocr"

    with pytest.raises(OcrEngineConfigError, match="auto mode"):
        build_ocr_engine_from_env(
            env={
                "MEDDEID_OCR_MODE": "auto",
                "MEDDEID_ONNX_MODEL_PATH": str(tmp_path / "missing.onnx"),
            }
        )

    auto_present, mode_present = build_ocr_engine_from_env(
        env={"MEDDEID_OCR_MODE": "auto", "MEDDEID_ONNX_MODEL_PATH": str(dummy_onnx)}
    )
    assert isinstance(auto_present, HybridBurnInOcrEngine)
    assert mode_present == "hybrid_onnx"

    from meddeid_vn.pixel import DEFAULT_ONNX_CONF_THRESHOLD

    assert DEFAULT_ONNX_CONF_THRESHOLD == 0.75
    default_det = OnnxBurnInDetector(
        model_path="unused.onnx",
        session=_FakeOnnxSession(np.zeros((1, 5, 0), dtype=np.float32)),
    )
    assert default_det._conf_threshold == DEFAULT_ONNX_CONF_THRESHOLD == 0.75
    seen_confs: list[float] = []

    class _ConfStubDetector:
        def __init__(self, model_path: str | Path, conf_threshold: float = 0.75) -> None:
            seen_confs.append(conf_threshold)

        def detect(self, frame: NDArray[Any]) -> list[OcrDetection]:
            return []

    monkeypatch.setattr("meddeid_vn.pixel.OnnxBurnInDetector", _ConfStubDetector)
    build_ocr_engine_from_env(
        env={
            "MEDDEID_OCR_MODE": "hybrid_onnx",
            "MEDDEID_ONNX_MODEL_PATH": str(dummy_onnx),
            "MEDDEID_ONNX_CONF_THRESHOLD": "0.65",
        }
    )
    assert seen_confs == [0.65]
    for bad_conf in ("abc", "0.0", "1.5"):
        with pytest.raises(OcrEngineConfigError):
            build_ocr_engine_from_env(
                env={
                    "MEDDEID_OCR_MODE": "hybrid_onnx",
                    "MEDDEID_ONNX_MODEL_PATH": str(dummy_onnx),
                    "MEDDEID_ONNX_CONF_THRESHOLD": bad_conf,
                }
            )


def test_build_ocr_engine_corrupt_onnx_wraps_config_error(tmp_path: Path) -> None:
    corrupt = tmp_path / "corrupt.onnx"
    corrupt.write_bytes(b"not-a-valid-onnx-protobuf")
    with pytest.raises(OcrEngineConfigError, match="Failed to initialize ONNX"):
        build_ocr_engine("hybrid_onnx", corrupt)


def test_onnx_detector_malformed_output_fails_closed() -> None:
    class _MalformedSession:
        def __init__(self, output: NDArray[np.float32]) -> None:
            self._output = output

        def get_inputs(self) -> list[_FakeInput]:
            return [_FakeInput()]

        def run(self, _outputs: Any, _feeds: dict[str, Any]) -> list[NDArray[np.float32]]:
            return [self._output]

    bad_ndim = OnnxBurnInDetector(
        model_path="unused.onnx",
        input_size=200,
        session=_MalformedSession(np.zeros((10,), dtype=np.float32)),
    )
    with pytest.raises(ValueError, match="Malformed ONNX"):
        bad_ndim.detect(np.full((64, 64), 120, dtype=np.uint8))

    bad_cols = OnnxBurnInDetector(
        model_path="unused.onnx",
        input_size=200,
        session=_MalformedSession(np.zeros((2, 3), dtype=np.float32)),
    )
    profile = load_profile(PROFILE_PATH)
    ds = _make_cr_dicom(np.full((64, 64), 120, dtype=np.uint8))
    _, report = redact_burned_in_text(ds, profile, bad_cols)
    assert QuarantineReason.PIXEL_DECODE_OR_OCR_ERROR in report.quarantine_reasons

    for bad_arr in (
        np.zeros((1, 4, 8400), dtype=np.float32),
        np.zeros((1, 0, 8), dtype=np.float32),
        np.zeros((2, 5, 10), dtype=np.float32),
        np.full((1, 5, 10), np.nan, dtype=np.float32),
    ):
        det = OnnxBurnInDetector(
            model_path="unused.onnx",
            input_size=200,
            session=_MalformedSession(bad_arr),
        )
        _, rep = redact_burned_in_text(ds, profile, det)
        assert QuarantineReason.PIXEL_DECODE_OR_OCR_ERROR in rep.quarantine_reasons

    empty_ok = OnnxBurnInDetector(
        model_path="unused.onnx",
        input_size=200,
        session=_MalformedSession(np.zeros((1, 5, 0), dtype=np.float32)),
    )
    assert empty_ok.detect(np.full((64, 64), 120, dtype=np.uint8)) == []


def test_modality_aware_ocr_router_keeps_non_cxr_on_rapidocr(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from meddeid_vn.pixel import HYBRID_AUTO_MODALITIES, resolve_ocr_mode_for_modality

    dummy_onnx = tmp_path / "detector.onnx"
    dummy_onnx.write_bytes(b"placeholder")

    assert frozenset({"CR", "DX"}) == HYBRID_AUTO_MODALITIES
    for mod in ("CR", "DX", "cr", "dx"):
        assert resolve_ocr_mode_for_modality("auto", dummy_onnx, modality=mod) == "hybrid_onnx"
    for mod in ("US", "MG", "XA", "RF", "SC", "OT"):
        assert resolve_ocr_mode_for_modality("auto", dummy_onnx, modality=mod) == "rapidocr"
    assert resolve_ocr_mode_for_modality("auto", dummy_onnx, modality=None) == "hybrid_onnx"
    assert resolve_ocr_mode_for_modality("auto", None, modality="CR") == "rapidocr"
    with pytest.raises(OcrEngineConfigError, match="auto mode"):
        resolve_ocr_mode_for_modality("auto", tmp_path / "missing.onnx", modality="CR")
    with pytest.raises(OcrEngineConfigError, match="auto mode"):
        resolve_ocr_mode_for_modality("auto", tmp_path / "missing.onnx", modality="US")
    assert resolve_ocr_mode_for_modality("hybrid_onnx", dummy_onnx, modality="US") == "hybrid_onnx"

    class _StubDetector:
        def __init__(self, model_path: str | Path, conf_threshold: float = 0.75) -> None:
            self.model_path = str(model_path)

        def detect(self, frame: NDArray[Any]) -> list[OcrDetection]:
            return []

    monkeypatch.setattr("meddeid_vn.pixel.OnnxBurnInDetector", _StubDetector)
    env = {"MEDDEID_OCR_MODE": "auto", "MEDDEID_ONNX_MODEL_PATH": str(dummy_onnx)}
    eng_cr, mode_cr = build_ocr_engine_from_env(env=env, modality="CR")
    assert mode_cr == "hybrid_onnx"
    assert isinstance(eng_cr, HybridBurnInOcrEngine)

    eng_us, mode_us = build_ocr_engine_from_env(env=env, modality="US")
    assert mode_us == "rapidocr"
    assert isinstance(eng_us, RapidOcrAdapter)

    # Invalid MEDDEID_ONNX_CONF_THRESHOLD still fails closed even when routing US to RapidOCR.
    with pytest.raises(OcrEngineConfigError):
        build_ocr_engine_from_env(
            env={**env, "MEDDEID_ONNX_CONF_THRESHOLD": "1.9"},
            modality="US",
        )
