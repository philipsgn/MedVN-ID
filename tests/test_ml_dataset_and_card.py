"""Tests for Track 4 dataset v3 (marker collisions + hard negatives) and ModelCard."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from benchmarks.synthetic_burnin import EVAL_SIZES
from ml.dataset_builder import (
    _TRAIN_SIZES,
    MAX_TUNING_CXRS,
    build_yolo_burnin_dataset,
)
from ml.model_card import ModelCard, ObservedMetricRecord, build_v1_model_card, compute_sha256


def test_dataset_v3_marker_collisions_and_hard_negatives(tmp_path: Path) -> None:
    out_dir = tmp_path / "yolo_v3"
    yaml_path = build_yolo_burnin_dataset(
        output_dir=out_dir,
        n_train=3,
        n_val=2,
        image_size=320,
        spans_per_image=6,
        marker_collision_prob=1.0,
        seed=17,
        n_hard_neg_train=2,
        n_hard_neg_val=1,
    )
    assert yaml_path.exists()
    cfg = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))
    assert cfg["names"] == {0: "burned_in_phi"}

    train_imgs = sorted((out_dir / "images" / "train").glob("*.png"))
    val_imgs = sorted((out_dir / "images" / "val").glob("*.png"))
    assert len(train_imgs) == 5
    assert len(val_imgs) == 3

    pos_lbl = (out_dir / "labels" / "train" / "burnin_train_00000.txt").read_text(encoding="utf-8")
    assert len(pos_lbl.strip().splitlines()) == 6

    for stem in ("hardneg_train_00000", "hardneg_train_00001"):
        assert (out_dir / "images" / "train" / f"{stem}.png").exists()
        assert (out_dir / "labels" / "train" / f"{stem}.txt").read_text(encoding="utf-8") == ""
    assert (out_dir / "images" / "val" / "hardneg_val_00000.png").exists()
    assert (out_dir / "labels" / "val" / "hardneg_val_00000.txt").read_text(encoding="utf-8") == ""

    with pytest.raises(ValueError, match="n_hard_neg"):
        build_yolo_burnin_dataset(output_dir=tmp_path / "bad_hn", n_hard_neg_train=-1)
    with pytest.raises(ValueError, match="n_hard_neg"):
        build_yolo_burnin_dataset(output_dir=tmp_path / "bad_hn2", n_hard_neg_val=-1)
    with pytest.raises(ValueError, match="n_train"):
        build_yolo_burnin_dataset(output_dir=tmp_path / "bad_pos", n_train=-1)
    with pytest.raises(ValueError, match="image_size"):
        build_yolo_burnin_dataset(output_dir=tmp_path / "bad_sz", image_size=128)

    # Single tuning CXR cannot satisfy disjoint train/val splits.
    from PIL import Image

    one_cxr_dir = tmp_path / "one_cxr"
    one_cxr_dir.mkdir()
    Image.new("L", (256, 256), 100).save(one_cxr_dir / "cxr_001.png")
    with pytest.raises(ValueError, match="At least 2 tuning CXRs"):
        build_yolo_burnin_dataset(
            output_dir=tmp_path / "bad_split",
            n_train=1,
            n_val=1,
            image_size=256,
            tuning_cxr_dir=one_cxr_dir,
        )

    builder_src = Path("ml/dataset_builder.py").read_text(encoding="utf-8")
    v3_src = Path("ml/kaggle_train_v3_t4.py").read_text(encoding="utf-8")
    assert "EVAL_PHI_VALUES" not in builder_src
    assert "EVAL_PHI_VALUES" not in v3_src
    assert set(_TRAIN_SIZES).isdisjoint(set(EVAL_SIZES))
    assert MAX_TUNING_CXRS == 13


def test_model_card_schema_sha256_and_anti_hype(tmp_path: Path) -> None:
    fake_model = tmp_path / "demo.onnx"
    fake_model.write_bytes(b"synthetic-onnx-bytes")
    digest = compute_sha256(fake_model)
    assert len(digest) == 64

    report = {
        "ocr_engine_mode": "hybrid_onnx",
        "seed": 42,
        "onnx_conf_threshold": 0.75,
        "pixel_1000_span": {
            "images_evaluated": 125,
            "total_synthetic_spans": 1000,
            "emitted_spans": 408,
            "emitted_leaked": 0,
            "system_emitted_leak_vs_all_spans_ci_95": [0.0, 0.00368],
            "emitted_leak_rate_ci_95": [0.0, 0.00900],
        },
    }
    report_path = tmp_path / "report.json"
    report_path.write_text(json.dumps(report), encoding="utf-8")
    out_card = tmp_path / "demo.model_card.json"

    card = build_v1_model_card(fake_model, report_path, out_card)
    assert card.sha256 == digest
    assert card.supported_modalities == ["CR", "DX"]
    assert card.unsupported_modalities_fallback == "rapidocr"
    assert card.conf_threshold == 0.75
    assert card.dataset_provenance["report_model_sha256_bound"] is False
    assert card.dataset_provenance["historical_v4_overlap_disclosed"] is True
    assert out_card.exists()

    # Mismatched embedded report onnx_model_sha256 MUST fail closed.
    bad_report = {**report, "onnx_model_sha256": "0" * 64}
    bad_report_path = tmp_path / "bad_report.json"
    bad_report_path.write_text(json.dumps(bad_report), encoding="utf-8")
    with pytest.raises(ValueError, match="SHA-256 does not match"):
        build_v1_model_card(fake_model, bad_report_path)

    # Matching embedded digest marks report_model_sha256_bound=True and updates limitations.
    ok_report = {**report, "onnx_model_sha256": digest}
    ok_report_path = tmp_path / "ok_report.json"
    ok_report_path.write_text(json.dumps(ok_report), encoding="utf-8")
    risk_report_path = tmp_path / "ok_risk.json"
    risk_report_path.write_text(
        json.dumps(
            {
                "onnx_model_sha256": digest,
                "liver_us_107_e2e": [
                    {"status": "CLEAN"},
                    {"status": "CLEAN"},
                    {"status": "CLEAN"},
                ],
            }
        ),
        encoding="utf-8",
    )
    bound_card = build_v1_model_card(
        fake_model,
        ok_report_path,
        risk_report_path=risk_report_path,
    )
    assert bound_card.dataset_provenance["report_model_sha256_bound"] is True
    joined_lim = " ".join(bound_card.limitations)
    assert "embeds matching onnx_model_sha256" in joined_lim
    assert "lacks embedded" not in joined_lim
    assert "3/3 (" in joined_lim
    assert "[29.24%, 100.00%]" in joined_lim
    assert "CLEAN" in joined_lim

    # Missing, blank, or mismatched risk report digest MUST fail closed.
    for bad_rk in (
        {"liver_us_107_e2e": [{"status": "CLEAN"}]},
        {"onnx_model_sha256": "   "},
        {"onnx_model_sha256": 12345},
        {"onnx_model_sha256": "1" * 64},
    ):
        bad_risk_path = tmp_path / "bad_risk.json"
        bad_risk_path.write_text(json.dumps(bad_rk), encoding="utf-8")
        with pytest.raises(ValueError, match="(?i)risk report"):
            build_v1_model_card(fake_model, ok_report_path, risk_report_path=bad_risk_path)

    # Invalid counts / reversed CIs MUST be rejected.
    with pytest.raises(ValueError, match="emitted_spans"):
        ObservedMetricRecord(
            cohort="t",
            n_images=1,
            n_spans=5,
            unit="span",
            emitted_spans=6,
            observed_leaks=0,
            system_level_ci95=(0.0, 0.5),
            emitted_only_ci95=(0.0, 0.5),
        )
    with pytest.raises(ValueError, match="system_level_ci95"):
        ObservedMetricRecord(
            cohort="t",
            n_images=1,
            n_spans=5,
            unit="span",
            emitted_spans=5,
            observed_leaks=0,
            system_level_ci95=(0.8, 0.2),
            emitted_only_ci95=(0.0, 0.5),
        )

    # Symlink rejected by compute_sha256.
    orig_is_symlink = Path.is_symlink
    try:
        Path.is_symlink = lambda self: self == fake_model  # type: ignore[method-assign]
        with pytest.raises(ValueError, match="symlink"):
            compute_sha256(fake_model)
    finally:
        Path.is_symlink = orig_is_symlink  # type: ignore[method-assign]

    # Anti-hype validator MUST reject banned claim phrases across limitations and cohort.
    with pytest.raises(ValueError, match="Banned hype claim"):
        ObservedMetricRecord(
            cohort="0% leak cohort",
            n_images=1,
            n_spans=1,
            unit="span",
            emitted_spans=1,
            observed_leaks=0,
            system_level_ci95=(0.0, 0.975),
            emitted_only_ci95=(0.0, 0.975),
        )

    # Anti-hype validator MUST reject banned claim phrases.
    for banned in ("0% leak achieved", "guaranteed safe", "100% safe for clinical use"):
        with pytest.raises(ValueError, match="Banned hype claim"):
            ModelCard(
                model_filename="x.onnx",
                sha256=digest,
                supported_modalities=["CR"],
                conf_threshold=0.75,
                dataset_provenance={"eval_pool_overlap": False},
                observed_metrics=[
                    ObservedMetricRecord(
                        cohort="test",
                        n_images=1,
                        n_spans=1,
                        unit="span",
                        emitted_spans=1,
                        observed_leaks=0,
                        system_level_ci95=(0.0, 0.975),
                        emitted_only_ci95=(0.0, 0.975),
                    )
                ],
                limitations=[banned],
            )
