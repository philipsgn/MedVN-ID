"""Unit tests for MedDeID-VN benchmark metrics, burn-in generator, and real baselines."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from pydicom.dataset import Dataset, FileMetaDataset
from pydicom.sequence import Sequence
from pydicom.tag import BaseTag, Tag
from pydicom.uid import UID, ExplicitVRLittleEndian

from benchmarks.baselines import evaluate_metadata_systems
from benchmarks.metrics import (
    clopper_pearson_ci,
    cluster_bootstrap_ci,
    compute_anatomical_false_redaction,
    compute_box_recall,
    format_cluster_ci_pct,
)
from benchmarks.synthetic_burnin import (
    EVAL_FONT_NAMES,
    EVAL_PHI_VALUES,
    TUNING_FONT_NAMES,
    TUNING_PHI_VALUES,
    generate_burnin_dicom,
)
from meddeid_vn.config import load_profile
from meddeid_vn.pixel import BoundingBox

PROFILE_PATH = Path("profiles/vn_strict_v1.yaml")
TEST_KEY = b"0123456789abcdef0123456789abcdef"


def _make_benchmark_dicom() -> tuple[Dataset, list[BaseTag]]:
    meta = FileMetaDataset()
    meta.MediaStorageSOPClassUID = UID("1.2.840.10008.5.1.4.1.1.1")
    meta.MediaStorageSOPInstanceUID = UID("1.2.826.0.1.3680043.8.498.70001")
    meta.TransferSyntaxUID = ExplicitVRLittleEndian

    ds = Dataset()
    ds.file_meta = meta
    ds.Modality = "CR"
    ds.SOPClassUID = UID("1.2.840.10008.5.1.4.1.1.1")
    ds.SOPInstanceUID = UID("1.2.826.0.1.3680043.8.498.70001")
    ds.StudyInstanceUID = UID("1.2.826.0.1.3680043.8.498.70002")
    ds.SeriesInstanceUID = UID("1.2.826.0.1.3680043.8.498.70003")
    ds.Rows = 32
    ds.Columns = 32
    ds.BitsAllocated = 8
    ds.BitsStored = 8
    ds.HighBit = 7
    ds.PixelRepresentation = 0
    ds.PhotometricInterpretation = "MONOCHROME2"
    ds.SamplesPerPixel = 1
    ds.PixelData = np.full((32, 32), 128, dtype=np.uint8).tobytes()

    ds.PatientName = "NGUYEN VAN BENCHMARK"
    ds.PatientID = "SYNTH-BM-001"
    ds.ImageComments = "SYNTHETIC FREE TEXT"
    ds.InstitutionName = "Synthetic Hospital"
    ds.add_new(Tag(0x0011, 0x1010), "LO", "SYNTH_PRIVATE_TAG")
    ds.add_new(Tag(0x6000, 0x3000), "OB", b"\x01\x02")
    ds.add_new(Tag(0x5000, 0x3000), "OB", b"\x03\x04")
    icon_item = Dataset()
    icon_item.Rows = 2
    icon_item.Columns = 2
    icon_item.BitsAllocated = 8
    icon_item.PixelData = b"\x00\x00\x00\x00"
    ds.IconImageSequence = Sequence([icon_item])

    phi_tags = [
        Tag("PatientName"),
        Tag("PatientID"),
        Tag("ImageComments"),
        Tag("InstitutionName"),
        Tag(0x0011, 0x1010),
        Tag(0x6000, 0x3000),
        Tag(0x5000, 0x3000),
        Tag(0x0088, 0x0200),
    ]
    return ds, phi_tags


def test_clopper_pearson_ci_exact_bounds() -> None:
    lo0, hi0 = clopper_pearson_ci(0, 1000)
    assert lo0 == 0.0
    assert 0.0035 < hi0 < 0.0038

    lo1, hi1 = clopper_pearson_ci(1000, 1000)
    assert 0.9962 < lo1 < 0.9965
    assert hi1 == 1.0

    with pytest.raises(ValueError):
        clopper_pearson_ci(5, 0)
    with pytest.raises(ValueError):
        clopper_pearson_ci(6, 5)


def test_cluster_bootstrap_ci_deterministic_and_bounds() -> None:
    assert cluster_bootstrap_ci([(0, 8), (0, 8), (0, 8)], n_boot=500, seed=42) == (0.0, 0.0)
    assert cluster_bootstrap_ci([(8, 8), (8, 8), (8, 8)], n_boot=500, seed=42) == (1.0, 1.0)

    clusters = [(1, 8)] * 3 + [(0, 8)] * 247
    lo_a, hi_a = cluster_bootstrap_ci(clusters, n_boot=1000, seed=42)
    lo_b, hi_b = cluster_bootstrap_ci(clusters, n_boot=1000, seed=42)
    assert (lo_a, hi_a) == (lo_b, hi_b)
    assert 0.0 <= lo_a <= (3 / 2000) <= hi_a <= 1.0

    with pytest.raises(ValueError):
        cluster_bootstrap_ci([])
    with pytest.raises(ValueError):
        cluster_bootstrap_ci([(9, 8)])

    formatted = format_cluster_ci_pct(3, 2000, (0.0, 0.0035))
    assert formatted == "3/2000 (0.15%, cluster 95% CI [0.00%, 0.35%])"


def test_anatomical_false_redaction_and_central_lung() -> None:
    lung = np.zeros((100, 100), dtype=bool)
    lung[20:80, 20:80] = True

    empty_redaction = np.zeros((100, 100), dtype=bool)
    rate_empty, central_empty = compute_anatomical_false_redaction(empty_redaction, lung)
    assert rate_empty == 0.0
    assert central_empty is False

    corner_redaction = np.zeros((100, 100), dtype=bool)
    corner_redaction[20:25, 20:25] = True
    rate_corner, central_corner = compute_anatomical_false_redaction(corner_redaction, lung)
    assert rate_corner > 0.0
    assert central_corner is False

    center_redaction = np.zeros((100, 100), dtype=bool)
    center_redaction[45:55, 45:55] = True
    rate_center, central_center = compute_anatomical_false_redaction(center_redaction, lung)
    assert rate_center > 0.0
    assert central_center is True


def test_box_recall_coverage_threshold() -> None:
    mask = np.zeros((40, 40), dtype=bool)
    mask[0:10, 0:9] = True  # 90% coverage of [0,10)x[0,10)
    boxes = [
        BoundingBox(x0=0, y0=0, x1=10, y1=10),
        BoundingBox(x0=20, y0=20, x1=30, y1=30),
    ]
    covered, total = compute_box_recall(boxes, mask, min_coverage=0.85)
    assert (covered, total) == (1, 2)


def test_synthetic_burnin_disjoint_tuning_vs_eval_splits() -> None:
    assert set(TUNING_FONT_NAMES).isdisjoint(set(EVAL_FONT_NAMES))
    assert set(TUNING_PHI_VALUES).isdisjoint(set(EVAL_PHI_VALUES))

    base = np.full((512, 512), 140, dtype=np.uint8)
    ds_tune, boxes_tune = generate_burnin_dicom(base, split="tuning", seed=42, spans_per_image=4)
    ds_eval, boxes_eval = generate_burnin_dicom(base, split="eval", seed=42, spans_per_image=4)

    assert len(boxes_tune) == 4
    assert len(boxes_eval) == 4
    assert ds_tune.pixel_array.shape == (512, 512)
    assert ds_eval.pixel_array.shape == (512, 512)
    for box in [*boxes_tune, *boxes_eval]:
        assert 0 <= box.x0 < box.x1 <= 512
        assert 0 <= box.y0 < box.y1 <= 512


def test_metadata_baselines_run_real_tools_and_measure_phi_recall() -> None:
    ds, phi_tags = _make_benchmark_dicom()
    profile = load_profile(PROFILE_PATH)

    rows = evaluate_metadata_systems([ds], phi_tags, TEST_KEY, profile)
    names = {row.system for row in rows}
    assert {
        "no_op",
        "ps315_basic",
        "dicom-anonymizer",
        "deid",
        "meddeid_vn_full",
        "meddeid_vn_no_private_strip",
    } <= names

    by_name = {row.system: row for row in rows}
    assert by_name["no_op"].phi_removed == 0
    assert by_name["meddeid_vn_full"].phi_removed == len(phi_tags)
    assert by_name["meddeid_vn_full"].total_phi_tags == len(phi_tags)
    assert by_name["meddeid_vn_full"].ci_upper <= 1.0
    assert by_name["meddeid_vn_no_private_strip"].phi_removed < len(phi_tags)
