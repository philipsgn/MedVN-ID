"""Full MedDeID-VN benchmark on real TCIA Pseudo-PHI DICOMs and 1,000 VN burn-in spans."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import platform
import random
import time
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any

import dicomanonymizer  # type: ignore[import-untyped]
import numpy as np
from PIL import Image
from pydicom import dcmread
from pydicom.dataset import Dataset
from pydicom.tag import BaseTag, Tag

from benchmarks.baselines import (
    _is_phi_removed,
    _run_deid,
    _run_dicom_anonymizer,
    _run_meddeid_full,
    _run_meddeid_no_private_strip,
    _run_ps315_basic,
)
from benchmarks.metrics import (
    clopper_pearson_ci,
    cluster_bootstrap_ci,
    compute_anatomical_false_redaction,
    compute_box_recall,
    format_ci_pct,
    format_cluster_ci_pct,
)
from benchmarks.synthetic_burnin import (
    EVAL_FONT_NAMES,
    EVAL_PHI_VALUES,
    EVAL_SIZES,
    generate_burnin_dicom,
)
from meddeid_vn.config import DEFAULT_SEED, ProfileConfig, load_profile
from meddeid_vn.models import QuarantineReason
from meddeid_vn.pixel import (
    OcrDetection,
    OcrEngine,
    OcrMode,
    build_ocr_engine,
    redact_burned_in_text,
)
from meddeid_vn.quarantine import ALLOWED_2D_MODALITIES, run_deid_pipeline

BENCHMARK_KEY = b"benchmark-only-synthetic-key-0001"
STANDARD_PHI_KEYWORDS = (
    "PatientName",
    "PatientID",
    "PatientBirthDate",
    "AccessionNumber",
    "InstitutionName",
    "ReferringPhysicianName",
    "StudyDescription",
    "SeriesDescription",
)
PSEUDO_PHI_ROOT = Path("data/raw/pseudo_phi_dicom_data")
MONTGOMERY_ROOT = Path("data/raw/NLM-MontgomeryCXRSet/MontgomerySet")
OUT_DIR = Path("data/output/benchmarks")


class _EmptyOcr:
    def detect(self, frame: Any) -> list[OcrDetection]:
        return []


def _collect_pseudo_phi_sample(root: Path, n_3d: int = 128) -> tuple[list[Dataset], dict[str, int]]:
    two_d: list[Dataset] = []
    three_d_by_mod: dict[str, list[Dataset]] = {"CT": [], "MR": [], "PT": []}
    for path in sorted(root.rglob("*.dcm")):
        ds = dcmread(path, stop_before_pixels=True)
        mod = str(ds.get("Modality", "")).strip().upper()
        if mod in ALLOWED_2D_MODALITIES:
            two_d.append(ds)
        elif mod in three_d_by_mod:
            three_d_by_mod[mod].append(ds)

    rng = random.Random(DEFAULT_SEED)
    selected_3d: list[Dataset] = []
    per_mod = n_3d // 3
    for mod in ("CT", "MR", "PT"):
        pool = three_d_by_mod[mod]
        rng.shuffle(pool)
        selected_3d.extend(pool[:per_mod])
    # Top up remaining stratified slots from CT/MR/PT if needed.
    remainder = n_3d - len(selected_3d)
    if remainder > 0:
        leftover = three_d_by_mod["CT"][per_mod:] + three_d_by_mod["MR"][per_mod:]
        selected_3d.extend(leftover[:remainder])

    sample = two_d + selected_3d
    mod_counts = Counter(str(ds.get("Modality", "?")).upper() for ds in sample)
    return sample, dict(sorted(mod_counts.items()))


def _is_non_empty(ds: Dataset, tag: BaseTag) -> bool:
    if tag not in ds:
        return False
    val: Any = ds[tag].value
    if val in ("", b"", None):
        return False
    if ds[tag].VR == "SQ":
        return len(val) > 0
    return True


def _run_metadata_benchmark(
    sample: list[Dataset],
    profile: ProfileConfig,
) -> tuple[list[dict[str, Any]], int, int]:
    import deid  # type: ignore[import-untyped]

    da_version = str(getattr(dicomanonymizer, "__version__", "2.1.0"))
    runners: list[tuple[str, str, Callable[[Dataset], Dataset]]] = [
        ("no_op", "baseline", lambda ds: copy.deepcopy(ds)),
        ("ps315_basic", "self-impl", _run_ps315_basic),
        ("dicom-anonymizer", da_version, _run_dicom_anonymizer),
        ("deid", str(getattr(deid, "__version__", "0.4.13")), _run_deid),
        (
            "meddeid_vn_full",
            f"{profile.profile_id}@{profile.version}",
            lambda ds: _run_meddeid_full(ds, BENCHMARK_KEY, profile),
        ),
        (
            "meddeid_vn_no_private_strip",
            f"{profile.profile_id}@{profile.version} (ablation)",
            lambda ds: _run_meddeid_no_private_strip(ds, BENCHMARK_KEY, profile),
        ),
    ]

    std_tags: list[BaseTag] = [Tag(kw) for kw in STANDARD_PHI_KEYWORDS]
    results: list[dict[str, Any]] = []
    for name, version, fn in runners:
        t_runner = time.perf_counter()
        print(f"[Meta] Running {name} ({version}) on {len(sample)} files...", flush=True)
        removed_std = total_std = 0
        removed_priv = total_priv = 0
        tool_errors = 0
        for ds in sample:
            # Exclude tags that were already empty in the source TCIA header.
            present_std = [t for t in std_tags if _is_non_empty(ds, t)]
            present_priv = [
                elem.tag for elem in ds if elem.tag.is_private and _is_non_empty(ds, elem.tag)
            ]
            try:
                processed = fn(ds)
            except Exception:
                tool_errors += 1
                total_std += len(present_std)
                total_priv += len(present_priv)
                continue
            for t in present_std:
                total_std += 1
                if _is_phi_removed(ds, processed, t):
                    removed_std += 1
            for t in present_priv:
                total_priv += 1
                if _is_phi_removed(ds, processed, t):
                    removed_priv += 1
        all_rem = removed_std + removed_priv
        all_tot = total_std + total_priv
        lo, hi = clopper_pearson_ci(all_rem, all_tot) if all_tot > 0 else (0.0, 0.0)
        print(
            f"[Meta] {name} done in {time.perf_counter() - t_runner:.1f}s: "
            f"{all_rem}/{all_tot} (errors={tool_errors})",
            flush=True,
        )
        results.append(
            {
                "system": name,
                "version": version,
                "std_removed": removed_std,
                "std_total": total_std,
                "private_removed": removed_priv,
                "private_total": total_priv,
                "all_removed": all_rem,
                "all_total": all_tot,
                "recall": (all_rem / all_tot) if all_tot > 0 else 0.0,
                "ci_95": [lo, hi],
                "tool_errors": tool_errors,
            }
        )

    # Verify Stage 5 2D modality gate blocks all 3D files (header-only check).
    rejected_3d = 0
    total_3d = 0
    for ds in sample:
        mod = str(ds.get("Modality", "")).strip().upper()
        if mod not in ALLOWED_2D_MODALITIES:
            total_3d += 1
            out, res, _ = run_deid_pipeline(ds, BENCHMARK_KEY, profile, _EmptyOcr())
            if out is None and QuarantineReason.UNSUPPORTED_MODALITY in res.reasons:
                rejected_3d += 1
    return results, rejected_3d, total_3d


def _load_heldout_montgomery(
    root: Path,
    reserve_tuning: int = 13,
    size: int = 800,
) -> list[tuple[str, np.ndarray[Any, Any], np.ndarray[Any, Any]]]:
    cxr_dir = root / "CXR_png"
    left_dir = root / "ManualMask" / "leftMask"
    right_dir = root / "ManualMask" / "rightMask"
    names = sorted(p.name for p in cxr_dir.glob("*.png"))[reserve_tuning:]
    pairs: list[tuple[str, np.ndarray[Any, Any], np.ndarray[Any, Any]]] = []
    for name in names:
        lp = left_dir / name
        rp = right_dir / name
        if not (lp.exists() and rp.exists()):
            continue
        img = np.asarray(
            Image.open(cxr_dir / name).convert("L").resize((size, size)),
            dtype=np.uint8,
        )
        left_u8 = np.asarray(Image.open(lp).convert("L").resize((size, size)), dtype=np.uint8)
        right_u8 = np.asarray(Image.open(rp).convert("L").resize((size, size)), dtype=np.uint8)
        pairs.append((name, img, (left_u8 > 127) | (right_u8 > 127)))
    return pairs


def _trace_eval_span_texts(
    base_img: np.ndarray[Any, Any],
    seed: int,
    spans_per_image: int,
) -> list[str]:
    """Reproduce exact synthetic eval span texts matching generate_burnin_dicom RNG sequence."""
    from PIL import ImageDraw, ImageFont

    rng = random.Random(seed)
    height, width = int(base_img.shape[0]), int(base_img.shape[1])
    band_h = max(30, int(height * 0.11))
    cols = max(1, (spans_per_image + 1) // 2)
    slot_w = max(40, width // cols)
    fonts_dir = Path("C:/Windows/Fonts")
    draw = ImageDraw.Draw(Image.fromarray(base_img, mode="L"))

    def _pick_font(size: int) -> Any:
        cands = [fonts_dir / n for n in EVAL_FONT_NAMES]
        rng.shuffle(cands)
        for p in cands:
            if p.exists():
                return ImageFont.truetype(str(p), size=size)
        return ImageFont.load_default()

    texts: list[str] = []
    for idx in range(spans_per_image):
        row = 0 if idx < cols else 1
        col = idx if row == 0 else idx - cols
        slot_x0 = col * slot_w + 4
        slot_x1 = min(width - 4, (col + 1) * slot_w - 4)
        slot_y0 = 4 if row == 0 else max(4, height - band_h + 4)
        slot_y1 = min(band_h - 4, height - 4) if row == 0 else height - 4

        text = EVAL_PHI_VALUES[(idx + rng.randrange(len(EVAL_PHI_VALUES))) % len(EVAL_PHI_VALUES)]
        chosen_size = rng.choice(EVAL_SIZES)
        font = _pick_font(chosen_size)
        bbox = draw.textbbox((0, 0), text, font=font)
        tw, th = int(bbox[2] - bbox[0]), int(bbox[3] - bbox[1])
        avail_w = max(20, slot_x1 - slot_x0 - 6)
        avail_h = max(16, slot_y1 - slot_y0 - 4)
        while (tw > avail_w or th > avail_h) and chosen_size - 2 >= 11:
            chosen_size -= 2
            font = _pick_font(chosen_size)
            bbox = draw.textbbox((0, 0), text, font=font)
            tw, th = int(bbox[2] - bbox[0]), int(bbox[3] - bbox[1])
        tw, th = max(1, min(tw, avail_w)), max(1, min(th, avail_h))
        max_jx = max(0, slot_x1 - slot_x0 - tw - 4)
        max_jy = max(0, slot_y1 - slot_y0 - th - 4)
        if max_jx > 0:
            rng.randint(0, max_jx)
        if max_jy > 0:
            rng.randint(0, max_jy)
        rng.randint(218, 250)
        texts.append(text)
    return texts


def _run_pixel_benchmark(
    profile: ProfileConfig,
    engine: OcrEngine,
    spans_per_image: int = 8,
    max_images: int = 125,
) -> dict[str, Any]:
    pairs = _load_heldout_montgomery(MONTGOMERY_ROOT)[:max_images]
    gallery_dir = OUT_DIR / "failure_gallery"
    gallery_dir.mkdir(parents=True, exist_ok=True)
    quarantine_saved = 0
    leak_saved = 0
    leak_details: list[dict[str, object]] = []
    print(f"[Pixel] Evaluating {len(pairs)} CXRs x {spans_per_image} spans...", flush=True)

    total_spans = 0
    full_passed = 0
    full_quarantined = 0
    full_emitted_redacted = 0
    full_emitted_spans = 0
    full_emitted_leaked = 0
    sys_clusters: list[tuple[int, int]] = []
    emitted_clusters: list[tuple[int, int]] = []
    full_reasons: Counter[str] = Counter()
    false_red_rates: list[float] = []
    central_lung_hits = 0

    nosec_passed = 0
    nosec_emitted_leaked = 0
    nosec_emitted_spans = 0

    t0 = time.perf_counter()
    for idx, (filename, base_img, lung_mask) in enumerate(pairs):
        ds, gt_boxes = generate_burnin_dicom(
            base_img,
            split="eval",
            seed=DEFAULT_SEED + idx,
            spans_per_image=spans_per_image,
        )
        orig_arr = ds.pixel_array.copy()
        total_spans += len(gt_boxes)

        # Single Stage-3 pass gives exact metrics for both full & no-2nd-pass ablation.
        red_ds, pix_rep = redact_burned_in_text(ds, profile, engine)
        red_mask = (red_ds.pixel_array == 0) & (orig_arr != 0)
        cov, tot = compute_box_recall(gt_boxes, red_mask)

        # Ablation: minus 2nd-pass OCR verification (same redaction mask, ignoring residual flag).
        nosec_reasons = [
            r
            for r in pix_rep.quarantine_reasons
            if r is not QuarantineReason.RESIDUAL_TEXT_SECOND_PASS
        ]
        if not nosec_reasons:
            nosec_passed += 1
            nosec_emitted_spans += tot
            nosec_emitted_leaked += tot - cov

        # Full fail-closed gate (Stage 3 + 2nd-pass OCR).
        if pix_rep.quarantine_reasons:
            full_quarantined += 1
            sys_clusters.append((0, tot))
            for r in pix_rep.quarantine_reasons:
                full_reasons[r.value] += 1
            if quarantine_saved < 6:
                pair_img = np.concatenate([orig_arr, red_ds.pixel_array], axis=1)
                Image.fromarray(pair_img, mode="L").save(
                    gallery_dir / f"quarantine_{idx:03d}.png"
                )
                quarantine_saved += 1
        else:
            full_passed += 1
            full_emitted_redacted += cov
            full_emitted_spans += tot
            full_emitted_leaked += tot - cov
            sys_clusters.append((tot - cov, tot))
            emitted_clusters.append((tot - cov, tot))
            if cov < tot:
                span_texts = _trace_eval_span_texts(base_img, DEFAULT_SEED + idx, spans_per_image)
                h, w = int(red_mask.shape[0]), int(red_mask.shape[1])
                for s_idx, box in enumerate(gt_boxes):
                    x0, x1 = max(0, min(w, box.x0)), max(0, min(w, box.x1))
                    y0, y1 = max(0, min(h, box.y0)), max(0, min(h, box.y1))
                    area = (x1 - x0) * (y1 - y0)
                    hit = int(np.count_nonzero(red_mask[y0:y1, x0:x1])) if area > 0 else 0
                    ratio = (hit / area) if area > 0 else 0.0
                    if ratio < 0.85:
                        leak_details.append(
                            {
                                "image_index": idx,
                                "filename": filename,
                                "span_index": s_idx,
                                "span_text": span_texts[s_idx],
                                "box": {"x0": box.x0, "y0": box.y0, "x1": box.x1, "y1": box.y1},
                                "coverage_ratio": round(ratio, 4),
                            }
                        )
                if leak_saved < 6:
                    pair_img = np.concatenate([orig_arr, red_ds.pixel_array], axis=1)
                    Image.fromarray(pair_img, mode="L").save(gallery_dir / f"leak_{idx:03d}.png")
                    leak_saved += 1
            rate, c_hit = compute_anatomical_false_redaction(red_mask, lung_mask)
            false_red_rates.append(rate)
            if c_hit:
                central_lung_hits += 1

        if (idx + 1) % 25 == 0 or (idx + 1) == len(pairs):
            print(
                f"[Pixel] {idx + 1}/{len(pairs)} done in {time.perf_counter() - t0:.1f}s "
                f"(passed={full_passed}, quarantined={full_quarantined})",
                flush=True,
            )

    elapsed = max(1e-6, time.perf_counter() - t0)
    emitted_leak_ci = (
        clopper_pearson_ci(full_emitted_leaked, full_emitted_spans)
        if full_emitted_spans > 0
        else (0.0, 1.0)
    )
    sys_leak_ci = clopper_pearson_ci(full_emitted_leaked, total_spans)
    sys_leak_cluster_ci = (
        cluster_bootstrap_ci(sys_clusters, seed=DEFAULT_SEED) if sys_clusters else (0.0, 0.0)
    )
    emitted_leak_cluster_ci = (
        cluster_bootstrap_ci(emitted_clusters, seed=DEFAULT_SEED)
        if emitted_clusters
        else (0.0, 1.0)
    )
    q_ci = clopper_pearson_ci(full_quarantined, len(pairs))
    return {
        "images_evaluated": len(pairs),
        "total_synthetic_spans": total_spans,
        "full_passed_images": full_passed,
        "full_quarantined_images": full_quarantined,
        "quarantine_rate_ci_95": list(q_ci),
        "quarantine_reasons": dict(sorted(full_reasons.items())),
        "emitted_spans": full_emitted_spans,
        "emitted_redacted": full_emitted_redacted,
        "emitted_leaked": full_emitted_leaked,
        "emitted_leak_rate_ci_95": list(emitted_leak_ci),
        "emitted_leak_rate_cluster_ci_95": list(emitted_leak_cluster_ci),
        "system_emitted_leak_vs_all_spans_ci_95": list(sys_leak_ci),
        "system_emitted_leak_cluster_ci_95": list(sys_leak_cluster_ci),
        "sys_clusters": [list(pair) for pair in sys_clusters],
        "emitted_clusters": [list(pair) for pair in emitted_clusters],
        "mean_false_redaction_rate": float(np.mean(false_red_rates)) if false_red_rates else 0.0,
        "max_false_redaction_rate": float(np.max(false_red_rates)) if false_red_rates else 0.0,
        "central_lung_hits_on_passed": central_lung_hits,
        "ablation_no_second_pass": {
            "passed_images": nosec_passed,
            "emitted_spans": nosec_emitted_spans,
            "emitted_leaked": nosec_emitted_leaked,
        },
        "elapsed_seconds_total": elapsed,
        "cases_per_minute_cpu_single_pass_est": (len(pairs) / elapsed) * 60.0,
        "failure_gallery_saved": {
            "quarantine": quarantine_saved,
            "leak": leak_saved,
        },
        "leak_details": leak_details,
    }


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description="Run full MedDeID-VN real + 1,000-span benchmark.")
    parser.add_argument(
        "--onnx-model",
        type=Path,
        default=None,
        help="Optional ONNX detector path.",
    )
    parser.add_argument(
        "--onnx-conf",
        type=float,
        default=0.75,
        help="ONNX detector confidence threshold (default 0.75).",
    )
    parser.add_argument(
        "--out-suffix",
        type=str,
        default="",
        help="Optional report suffix (e.g. v4).",
    )
    args = parser.parse_args()

    profile = load_profile("profiles/vn_strict_v1.yaml")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    ocr_mode: OcrMode = "hybrid_onnx" if args.onnx_model is not None else "rapidocr"
    onnx_sha256 = (
        _sha256_file(args.onnx_model)
        if ocr_mode == "hybrid_onnx" and args.onnx_model is not None
        else None
    )
    engine = build_ocr_engine(
        mode=ocr_mode,
        onnx_model_path=args.onnx_model,
        conf_threshold=args.onnx_conf,
    )
    if (
        onnx_sha256 is not None
        and args.onnx_model is not None
        and _sha256_file(args.onnx_model) != onnx_sha256
    ):
        raise RuntimeError("ONNX model file changed during initialization")
    suffix = f"_{args.out_suffix.strip()}" if args.out_suffix.strip() else ""

    sample, mod_counts = _collect_pseudo_phi_sample(PSEUDO_PHI_ROOT, n_3d=128)
    meta_rows, rejected_3d, total_3d = _run_metadata_benchmark(sample, profile)
    pixel_res = _run_pixel_benchmark(profile, engine=engine, spans_per_image=8, max_images=125)

    hw = f"{platform.processor()} ({os.cpu_count()} logical cores, {platform.system()})"
    payload: dict[str, Any] = {
        "profile": f"{profile.profile_id}@{profile.version}",
        "ocr_engine_mode": ocr_mode,
        "seed": DEFAULT_SEED,
        "hardware": hw,
        "pseudo_phi_sample_modalities": mod_counts,
        "pseudo_phi_total_files": len(sample),
        "metadata": meta_rows,
        "stage5_3d_rejected": rejected_3d,
        "stage5_3d_total": total_3d,
        "pixel_1000_span": pixel_res,
        "rsna_ctp_executed": False,
    }
    if ocr_mode == "hybrid_onnx" and onnx_sha256 is not None:
        payload["onnx_conf_threshold"] = args.onnx_conf
        payload["onnx_model_sha256"] = onnx_sha256
    (OUT_DIR / f"latest_report{suffix}.json").write_text(
        json.dumps(payload, indent=2),
        encoding="utf-8",
    )

    lines = [
        "# MedDeID-VN Full Real Benchmark Report",
        "",
        f"- **Profile:** `{payload['profile']}` | **Seed:** `{DEFAULT_SEED}`",
        f"- **Hardware:** `{hw}`",
        f"- **TCIA `Pseudo-PHI-DICOM-Data` sample:** `{len(sample)}` files (`{mod_counts}`)",
        "- **RSNA CTP:** Not executed (no comparison claimed).",
        "",
        "## Part A: Real Metadata & Private Tags (unit = per tag, Clopper-Pearson 95% CI)",
        "",
        "| System | Version | Std PHI | Private Tags | Combined Recall (95% CI) | Tool Errors |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for r in meta_rows:
        lines.append(
            f"| `{r['system']}` | `{r['version']}` | {r['std_removed']}/{r['std_total']} | "
            f"{r['private_removed']}/{r['private_total']} | "
            f"{format_ci_pct(r['all_removed'], r['all_total'])} | {r['tool_errors']} |"
        )
    q_fmt = format_ci_pct(pixel_res["full_quarantined_images"], pixel_res["images_evaluated"])
    sys_c = pixel_res["system_emitted_leak_cluster_ci_95"]
    em_c = pixel_res["emitted_leak_rate_cluster_ci_95"]
    sys_cluster_fmt = format_cluster_ci_pct(
        pixel_res["emitted_leaked"],
        pixel_res["total_synthetic_spans"],
        (float(sys_c[0]), float(sys_c[1])),
    )
    em_cluster_fmt = (
        format_cluster_ci_pct(
            pixel_res["emitted_leaked"],
            pixel_res["emitted_spans"],
            (float(em_c[0]), float(em_c[1])),
        )
        if pixel_res["emitted_spans"] > 0
        else "`0` spans emitted"
    )
    ab_res = pixel_res["ablation_no_second_pass"]
    ab_fmt = (
        format_ci_pct(ab_res["emitted_leaked"], ab_res["emitted_spans"])
        if ab_res["emitted_spans"] > 0
        else "`0` spans emitted"
    )
    lines.extend(
        [
            "",
            f"- **Stage 5 3D Modality Gate:** rejected `{rejected_3d}/{total_3d}` "
            "`CT`/`MR`/`PT` files (`UNSUPPORTED_MODALITY`).",
            "",
            "## Part B: Pixel Burn-In (125 Held-Out Montgomery CXRs x 8 VN Spans = 1,000 Spans)",
            "",
            (
                f"- **Passed / Quarantined images:** `{pixel_res['full_passed_images']}` / "
                f"`{pixel_res['full_quarantined_images']}` (quarantine rate: {q_fmt})"
            ),
            f"- **Quarantine reason counts:** `{pixel_res['quarantine_reasons']}`",
            (
                f"- **Emitted spans redacted (passed cases):** "
                f"{format_ci_pct(pixel_res['emitted_redacted'], pixel_res['emitted_spans'])}"
                if pixel_res["emitted_spans"] > 0
                else "- **Emitted spans redacted:** `0` non-quarantined spans emitted"
            ),
            (
                f"- **Emitted leak rate vs all 1,000 spans (unit = per span):** "
                f"{format_ci_pct(pixel_res['emitted_leaked'], pixel_res['total_synthetic_spans'])}"
            ),
            (
                f"- **Emitted leak rate vs all 1,000 spans (per-image cluster bootstrap):** "
                f"{sys_cluster_fmt}"
            ),
            (
                f"- **Conditional emitted leak rate (passed spans, per-image cluster bootstrap):** "
                f"{em_cluster_fmt}"
            ),
            (
                "- **Anatomical False Redaction Rate (passed cases):** "
                f"mean `{pixel_res['mean_false_redaction_rate'] * 100.0:.3f}%`, "
                f"max `{pixel_res['max_false_redaction_rate'] * 100.0:.3f}%`"
            ),
            (
                "- **Central lung hits on passed cases:** "
                f"`{pixel_res['central_lung_hits_on_passed']}`"
            ),
            (
                "- **Ablation (no 2nd-pass OCR):** "
                f"passed=`{ab_res['passed_images']}`, emitted_leaked={ab_fmt}"
            ),
            (
                "- **CPU throughput (est. single-pass):** "
                f"`{pixel_res['cases_per_minute_cpu_single_pass_est']:.1f}` cases/min"
            ),
        ]
    )
    md = "\n".join(lines) + "\n"
    (OUT_DIR / f"latest_report{suffix}.md").write_text(md, encoding="utf-8")
    print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
