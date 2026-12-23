"""Run reproducible MedDeID-VN metadata and pixel burn-in benchmarks with 95% CI."""

from __future__ import annotations

import argparse
import json
import os
import platform
import time
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image
from pydicom.dataset import Dataset
from pydicom.tag import BaseTag, Tag

from benchmarks.baselines import evaluate_metadata_systems
from benchmarks.metrics import (
    clopper_pearson_ci,
    compute_anatomical_false_redaction,
    compute_box_recall,
    format_ci_pct,
)
from benchmarks.synthetic_burnin import generate_burnin_dicom
from meddeid_vn.config import DEFAULT_SEED, load_profile
from meddeid_vn.pixel import RapidOcrAdapter
from meddeid_vn.quarantine import run_deid_pipeline

BENCHMARK_KEY = b"benchmark-only-synthetic-key-0001"


def _make_metadata_eval_set() -> tuple[list[Dataset], list[BaseTag]]:
    base = np.full((256, 256), 128, dtype=np.uint8)
    ds, _ = generate_burnin_dicom(base, split="eval", seed=DEFAULT_SEED, spans_per_image=2)
    ds.ImageComments = "SYNTHETIC COMMENT FOR BENCHMARK"
    ds.InstitutionName = "Synthetic Clinic"
    ds.add_new(Tag(0x0011, 0x1010), "LO", "SYNTH_PRIVATE_DATA")
    ds.add_new(Tag(0x6000, 0x3000), "OB", b"\x01\x02")
    ds.add_new(Tag(0x5000, 0x3000), "OB", b"\x03\x04")
    phi_tags: list[BaseTag] = [
        Tag("PatientName"),
        Tag("PatientID"),
        Tag("ImageComments"),
        Tag("InstitutionName"),
        Tag(0x0011, 0x1010),
        Tag(0x6000, 0x3000),
        Tag(0x5000, 0x3000),
    ]
    return [ds], phi_tags


def _load_montgomery_pairs(
    root: Path,
    max_images: int,
) -> list[tuple[np.ndarray[Any, Any], np.ndarray[Any, Any]]]:
    cxr_dir = root / "CXR_png"
    left_dir = root / "ManualMask" / "leftMask"
    right_dir = root / "ManualMask" / "rightMask"
    pairs: list[tuple[np.ndarray[Any, Any], np.ndarray[Any, Any]]] = []
    for img_path in sorted(cxr_dir.glob("*.png"))[:max_images]:
        left_path = left_dir / img_path.name
        right_path = right_dir / img_path.name
        if not (left_path.exists() and right_path.exists()):
            continue
        img = np.asarray(Image.open(img_path).convert("L").resize((640, 640)), dtype=np.uint8)
        left_u8 = np.asarray(Image.open(left_path).convert("L").resize((640, 640)), dtype=np.uint8)
        right_u8 = np.asarray(
            Image.open(right_path).convert("L").resize((640, 640)), dtype=np.uint8
        )
        pairs.append((img, (left_u8 > 127) | (right_u8 > 127)))
    return pairs


def main() -> int:
    parser = argparse.ArgumentParser(description="Run MedDeID-VN benchmark suite.")
    parser.add_argument("--profile", default="profiles/vn_strict_v1.yaml")
    parser.add_argument("--montgomery-dir", default="data/raw/cxr/MontgomerySet")
    parser.add_argument("--max-images", type=int, default=5)
    parser.add_argument("--spans-per-image", type=int, default=4)
    parser.add_argument("--output-dir", default="data/output/benchmarks")
    args = parser.parse_args()

    profile = load_profile(args.profile)
    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    meta_datasets, phi_tags = _make_metadata_eval_set()
    meta_rows = evaluate_metadata_systems(meta_datasets, phi_tags, BENCHMARK_KEY, profile)

    lines = [
        "# MedDeID-VN Benchmark Report (Synthetic / Public Smoke Run)",
        "",
        f"- **Profile:** `{profile.profile_id}@{profile.version}`",
        (
            f"- **CPU / Host:** `{platform.processor()}` "
            f"({os.cpu_count()} logical cores, {platform.system()})"
        ),
        f"- **Seed:** `{DEFAULT_SEED}`",
        "- **Note:** RSNA CTP was **not** executed and is not compared.",
        "",
        "## 1. Metadata PHI Recall (unit = per PHI tag, Clopper-Pearson 95% CI)",
        "",
        "| System | Version | PHI Removed | Recall (95% CI) |",
        "| --- | --- | --- | --- |",
    ]
    for row in meta_rows:
        lines.append(
            f"| `{row.system}` | `{row.tool_version}` | {row.phi_removed}/{row.total_phi_tags} | "
            f"{format_ci_pct(row.phi_removed, row.total_phi_tags)} |"
        )

    pixel_summary: dict[str, Any] = {"executed": False}
    mont_root = Path(args.montgomery_dir)
    if (mont_root / "CXR_png").exists():
        pairs = _load_montgomery_pairs(mont_root, args.max_images)
        engine = RapidOcrAdapter()
        covered_total = 0
        span_total = 0
        quarantined = 0
        central_hits_passed = 0
        false_redaction_rates: list[float] = []
        t0 = time.perf_counter()

        for idx, (base_img, lung_mask) in enumerate(pairs):
            ds, gt_boxes = generate_burnin_dicom(
                base_img,
                split="eval",
                seed=DEFAULT_SEED + idx,
                spans_per_image=args.spans_per_image,
            )
            orig_arr = ds.pixel_array.copy()
            clean_ds, result, _ = run_deid_pipeline(ds, BENCHMARK_KEY, profile, engine)
            if result.status.value == "QUARANTINE" or clean_ds is None:
                quarantined += 1
                continue
            red_mask = (clean_ds.pixel_array == 0) & (orig_arr != 0)
            cov, tot = compute_box_recall(gt_boxes, red_mask)
            covered_total += cov
            span_total += tot
            rate, central_hit = compute_anatomical_false_redaction(red_mask, lung_mask)
            false_redaction_rates.append(rate)
            if central_hit:
                central_hits_passed += 1

        elapsed = max(1e-6, time.perf_counter() - t0)
        passed = len(pairs) - quarantined
        leaked = span_total - covered_total
        leak_lo, leak_hi = clopper_pearson_ci(leaked, span_total) if span_total > 0 else (0.0, 1.0)
        pixel_summary = {
            "executed": True,
            "images": len(pairs),
            "passed": passed,
            "quarantined": quarantined,
            "spans_evaluated_on_passed": span_total,
            "spans_redacted": covered_total,
            "spans_leaked": leaked,
            "leak_ci_95": [leak_lo, leak_hi],
            "mean_false_redaction_rate": float(np.mean(false_redaction_rates))
            if false_redaction_rates
            else 0.0,
            "central_lung_hits_on_passed": central_hits_passed,
            "cases_per_minute_cpu": (len(pairs) / elapsed) * 60.0,
        }
        lines.extend(
            [
                "",
                "## 2. Pixel Burn-In Smoke Run (Montgomery CXR + Synthetic VN Eval Split)",
                "",
                (
                    f"- **Images processed:** `{len(pairs)}` "
                    f"(passed=`{passed}`, quarantined=`{quarantined}`)"
                ),
                f"- **Quarantine rate:** {format_ci_pct(quarantined, max(1, len(pairs)))}",
                (
                    f"- **Span recall (passed cases, unit = per PHI span):** "
                    f"{format_ci_pct(covered_total, span_total)}"
                    if span_total > 0
                    else "- **Span recall:** no non-quarantined spans to evaluate"
                ),
                (
                    "- **Mean Anatomical False Redaction Rate:** "
                    f"`{pixel_summary['mean_false_redaction_rate'] * 100.0:.3f}%`"
                ),
                f"- **Central lung hits on passed cases:** `{central_hits_passed}`",
                f"- **Throughput (CPU):** `{pixel_summary['cases_per_minute_cpu']:.1f}` cases/min",
            ]
        )

    md_text = "\n".join(lines) + "\n"
    (out_dir / "latest_report.md").write_text(md_text, encoding="utf-8")
    (out_dir / "latest_report.json").write_text(
        json.dumps(
            {
                "metadata": [r.model_dump() for r in meta_rows],
                "pixel_smoke": pixel_summary,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(md_text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
