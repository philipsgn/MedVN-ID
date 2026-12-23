"""Real RapidOCR end-to-end integration test on a public pydicom 2D DICOM file."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from pydicom import dcmread
from pydicom.data import get_testdata_file

from meddeid_vn.config import load_profile
from meddeid_vn.models import PipelineStatus
from meddeid_vn.pixel import RapidOcrAdapter, redact_burned_in_text
from meddeid_vn.quarantine import run_deid_pipeline

PROFILE_PATH = Path("profiles/vn_strict_v1.yaml")
TEST_KEY = b"0123456789abcdef0123456789abcdef"


def test_real_rapidocr_detects_and_redacts_burned_in_text_on_public_pydicom() -> None:
    pytest.importorskip("rapidocr_onnxruntime")
    cv2 = pytest.importorskip("cv2")

    sample_path = get_testdata_file("examples_rgb_color.dcm")
    assert sample_path is not None
    ds = dcmread(str(sample_path))

    # Upscale clean public sample so top 12% border strip holds crisp synthetic text.
    base = np.array(ds.pixel_array, copy=True)
    canvas = cv2.resize(base, (640, 480), interpolation=cv2.INTER_NEAREST)
    canvas[0:56, :] = 0
    synthetic_phi = "PAT SYNTH 079099001234"
    cv2.putText(
        canvas,
        synthetic_phi,
        (20, 40),
        cv2.FONT_HERSHEY_SIMPLEX,
        1.0,
        (255, 255, 255),
        2,
        cv2.LINE_AA,
    )

    ds.Rows = int(canvas.shape[0])
    ds.Columns = int(canvas.shape[1])
    ds.PixelData = canvas.tobytes()

    profile = load_profile(PROFILE_PATH)
    engine = RapidOcrAdapter()

    redacted_ds, pixel_report = redact_burned_in_text(ds, profile, engine)
    assert pixel_report.boxes_redacted >= 1
    assert pixel_report.second_pass_executed is True
    assert synthetic_phi not in pixel_report.model_dump_json()
    # The injected high-contrast synthetic PHI band must be fully zeroed out.
    assert np.all(redacted_ds.pixel_array[18:42, 21:410] == 0)

    out, result, audits = run_deid_pipeline(ds, TEST_KEY, profile, engine)
    # Fail-closed invariant: either completely clean OR safely quarantined with no emit.
    if result.status is PipelineStatus.CLEAN:
        assert out is not None
        assert str(out.BurnedInAnnotation) == "NO"
    else:
        assert result.status is PipelineStatus.QUARANTINE
        assert out is None
        assert len(result.reasons) >= 1
    audit_blob = " ".join(r.model_dump_json() for r in audits)
    assert synthetic_phi not in audit_blob
