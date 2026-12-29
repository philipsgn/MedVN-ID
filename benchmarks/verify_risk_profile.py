"""Independent risk verification: NIH held-out CXRs (1,000 spans) & real LiverUS-107 US DICOMs."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import platform
import random
import time
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image
from pydicom import dcmread
from pydicom.dataset import Dataset
from pydicom.tag import Tag

from benchmarks.metrics import (
    clopper_pearson_ci,
    cluster_bootstrap_ci,
    compute_box_recall,
    format_ci_pct,
)
from benchmarks.run_full_benchmark import BENCHMARK_KEY, OUT_DIR, _trace_eval_span_texts
from benchmarks.synthetic_burnin import generate_burnin_dicom
from meddeid_vn.config import ProfileConfig, load_profile
from meddeid_vn.metadata import filter_metadata
from meddeid_vn.models import QuarantineReason
from meddeid_vn.pixel import OcrEngine, OcrMode, build_ocr_engine, redact_burned_in_text
from meddeid_vn.quarantine import run_deid_pipeline

NIH_IMAGES_DIR = Path("data/raw/images_001_nih/images")
LIVER_US_DIR = Path("data/raw/dicom/B-MODE-AND-CEUS-LIVER/LiverUS-107")
NIH_SEED = 1042
US_REGIONS_TAG = Tag(0x0018, 0x6011)


def _extract_us_rois(ds: Dataset) -> list[tuple[int, int, int, int]]:
    elem = ds.get(US_REGIONS_TAG)
    if elem is None:
        return []
    rois: list[tuple[int, int, int, int]] = []
    for item in elem.value:
        rois.append(
            (
                int(item.RegionLocationMinX0),
                int(item.RegionLocationMinY0),
                int(item.RegionLocationMaxX1),
                int(item.RegionLocationMaxY1),
            )
        )
    return rois


def _count_private_tags(ds: Dataset) -> int:
    return sum(1 for elem in ds.iterall() if elem.tag.is_private)


def _run_nih_cxr_check(
    profile: ProfileConfig,
    engine: OcrEngine,
    n_images: int = 125,
    spans_per_image: int = 8,
    size: int = 800,
) -> dict[str, Any]:
    all_names = sorted(p.name for p in NIH_IMAGES_DIR.glob("*.png"))
    if len(all_names) < n_images:
        raise RuntimeError(
            f"Expected >= {n_images} NIH PNGs in {NIH_IMAGES_DIR}, got {len(all_names)}"
        )
    sampled = sorted(random.Random(NIH_SEED).sample(all_names, n_images))

    print(f"[NIH] Evaluating {len(sampled)} held-out CXRs x {spans_per_image} spans...", flush=True)
    gallery_dir = OUT_DIR / "failure_gallery"
    gallery_dir.mkdir(parents=True, exist_ok=True)
    leak_saved = 0
    leak_details: list[dict[str, object]] = []

    total_spans = 0
    full_passed = 0
    full_quarantined = 0
    full_emitted_redacted = 0
    full_emitted_spans = 0
    full_emitted_leaked = 0
    sys_clusters: list[tuple[int, int]] = []
    emitted_clusters: list[tuple[int, int]] = []
    full_reasons: Counter[str] = Counter()

    nosec_passed = 0
    nosec_emitted_spans = 0
    nosec_emitted_leaked = 0

    t0 = time.perf_counter()
    for idx, name in enumerate(sampled):
        base_img = np.asarray(
            Image.open(NIH_IMAGES_DIR / name).convert("L").resize((size, size)),
            dtype=np.uint8,
        )
        ds, gt_boxes = generate_burnin_dicom(
            base_img,
            split="eval",
            seed=NIH_SEED + idx,
            spans_per_image=spans_per_image,
        )
        orig_arr = ds.pixel_array.copy()
        total_spans += len(gt_boxes)

        red_ds, pix_rep = redact_burned_in_text(ds, profile, engine)
        red_mask = (red_ds.pixel_array == 0) & (orig_arr != 0)
        cov, tot = compute_box_recall(gt_boxes, red_mask)

        nosec_reasons = [
            r
            for r in pix_rep.quarantine_reasons
            if r is not QuarantineReason.RESIDUAL_TEXT_SECOND_PASS
        ]
        if not nosec_reasons:
            nosec_passed += 1
            nosec_emitted_spans += tot
            nosec_emitted_leaked += tot - cov

        if pix_rep.quarantine_reasons:
            full_quarantined += 1
            sys_clusters.append((0, tot))
            for r in pix_rep.quarantine_reasons:
                full_reasons[r.value] += 1
        else:
            full_passed += 1
            full_emitted_redacted += cov
            full_emitted_spans += tot
            full_emitted_leaked += tot - cov
            sys_clusters.append((tot - cov, tot))
            emitted_clusters.append((tot - cov, tot))
            if cov < tot:
                span_texts = _trace_eval_span_texts(base_img, NIH_SEED + idx, spans_per_image)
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
                                "filename": name,
                                "span_index": s_idx,
                                "span_text": span_texts[s_idx],
                                "box": {"x0": box.x0, "y0": box.y0, "x1": box.x1, "y1": box.y1},
                                "coverage_ratio": round(ratio, 4),
                            }
                        )
                if leak_saved < 6:
                    pair_img = np.concatenate([orig_arr, red_ds.pixel_array], axis=1)
                    Image.fromarray(pair_img, mode="L").save(
                        gallery_dir / f"nih_leak_{idx:03d}.png"
                    )
                    leak_saved += 1

        if (idx + 1) % 25 == 0 or (idx + 1) == len(sampled):
            print(
                f"[NIH] {idx + 1}/{len(sampled)} done in {time.perf_counter() - t0:.1f}s "
                f"(passed={full_passed}, quarantined={full_quarantined}, "
                f"leaks={full_emitted_leaked})",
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
        cluster_bootstrap_ci(sys_clusters, seed=NIH_SEED) if sys_clusters else (0.0, 0.0)
    )
    emitted_leak_cluster_ci = (
        cluster_bootstrap_ci(emitted_clusters, seed=NIH_SEED)
        if emitted_clusters
        else (0.0, 1.0)
    )
    q_ci = clopper_pearson_ci(full_quarantined, len(sampled))
    return {
        "dataset": "NIH ChestX-ray14 images_001 (CC0)",
        "seed": NIH_SEED,
        "images_evaluated": len(sampled),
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
        "ablation_no_second_pass": {
            "passed_images": nosec_passed,
            "emitted_spans": nosec_emitted_spans,
            "emitted_leaked": nosec_emitted_leaked,
        },
        "elapsed_seconds_total": elapsed,
        "cases_per_minute_cpu_single_pass_est": (len(sampled) / elapsed) * 60.0,
        "nih_leak_gallery_saved": leak_saved,
        "leak_details": leak_details,
    }


def _run_liver_us_check(profile: ProfileConfig, engine: OcrEngine) -> list[dict[str, Any]]:
    dcm_files = sorted(LIVER_US_DIR.glob("*.dcm"))
    if not dcm_files:
        raise RuntimeError(f"No .dcm files found in {LIVER_US_DIR}")

    print(f"[LiverUS-107] Running Stages 1-5 on {len(dcm_files)} real US DICOMs...", flush=True)
    rows: list[dict[str, Any]] = []
    for path in dcm_files:
        t0 = time.perf_counter()
        orig_ds = dcmread(path)
        num_frames = int(orig_ds.get("NumberOfFrames", 1))
        orig_shape = list(orig_ds.pixel_array.shape)
        orig_ts = str(orig_ds.file_meta.get("TransferSyntaxUID", ""))
        orig_photo = str(orig_ds.get("PhotometricInterpretation", "")).strip()
        priv_before = _count_private_tags(orig_ds)
        rois_before = _extract_us_rois(orig_ds)

        clean_ds, result, audits = run_deid_pipeline(
            orig_ds,
            key=BENCHMARK_KEY,
            profile=profile,
            ocr_engine=engine,
            strict_full_image=False,
            run_dciodvfy=False,
        )
        elapsed = time.perf_counter() - t0

        check_ds = clean_ds if clean_ds is not None else filter_metadata(orig_ds, profile)[0]
        priv_after = _count_private_tags(check_ds)
        rois_after = _extract_us_rois(check_ds)
        check_ts = str(check_ds.file_meta.get("TransferSyntaxUID", ""))
        check_photo = str(check_ds.get("PhotometricInterpretation", "")).strip()

        stage4_audits = [a for a in audits if a.action == "structural_validation"]
        stage4_outcome = stage4_audits[0].outcome.value if stage4_audits else "NOT_RUN"
        stage4_reason = (
            stage4_audits[0].quarantine_reason.value
            if stage4_audits and stage4_audits[0].quarantine_reason is not None
            else None
        )

        row: dict[str, Any] = {
            "filename": path.name,
            "file_size_mb": round(path.stat().st_size / (1024 * 1024), 2),
            "num_frames": num_frames,
            "pixel_shape": orig_shape,
            "transfer_syntax_uid": orig_ts,
            "photometric_interpretation": orig_photo,
            "transfer_syntax_preserved": orig_ts == check_ts,
            "photometric_preserved": orig_photo == check_photo,
            "private_tags_before": priv_before,
            "private_tags_after": priv_after,
            "private_tags_removed": priv_before - priv_after,
            "us_roi_count_before": len(rois_before),
            "us_roi_count_after": len(rois_after),
            "us_rois_preserved": rois_before == rois_after,
            "stage4_validation_outcome": stage4_outcome,
            "stage4_reason": stage4_reason,
            "status": result.status.value,
            "reasons": [r.value for r in result.reasons],
            "elapsed_seconds": round(elapsed, 2),
        }
        rows.append(row)
        print(
            f"[LiverUS-107] {path.name}: frames={num_frames}, status={row['status']}, "
            f"reasons={row['reasons']}, stage4={stage4_outcome}, "
            f"priv={priv_after}/{priv_before}, rois_ok={row['us_rois_preserved']}, "
            f"t={elapsed:.1f}s",
            flush=True,
        )
    return rows


def _validate_cluster_pairs(raw: Any) -> list[tuple[int, int]] | None:
    if not isinstance(raw, list):
        return None
    pairs: list[tuple[int, int]] = []
    for item in raw:
        if not isinstance(item, (list, tuple)) or len(item) != 2:
            return None
        leaked, total = item[0], item[1]
        if (
            isinstance(leaked, bool)
            or isinstance(total, bool)
            or not isinstance(leaked, int)
            or not isinstance(total, int)
        ):
            return None
        if not (0 <= leaked <= total):
            return None
        pairs.append((leaked, total))
    return pairs


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _pool_cxr_reports(
    latest: dict[str, Any],
    nih_res: dict[str, Any],
    *,
    ocr_mode: OcrMode,
    onnx_conf_threshold: float | None = None,
    onnx_model_sha256: str | None = None,
) -> tuple[dict[str, Any] | None, str | None]:
    """Pool Montgomery + NIH CXR summaries only when engine, threshold, hash, and sums match."""
    latest_mode = latest.get("ocr_engine_mode")
    if latest_mode != ocr_mode:
        return None, f"ocr_engine_mode={latest_mode!r}, expected {ocr_mode!r}"

    if ocr_mode == "hybrid_onnx":
        latest_conf = latest.get("onnx_conf_threshold")
        if (
            onnx_conf_threshold is None
            or isinstance(latest_conf, bool)
            or not isinstance(latest_conf, (int, float))
            or not math.isfinite(float(latest_conf))
            or not math.isclose(float(latest_conf), onnx_conf_threshold, rel_tol=0.0, abs_tol=1e-9)
        ):
            return (
                None,
                f"onnx_conf_threshold={latest_conf!r}, expected {onnx_conf_threshold!r}",
            )
        latest_sha = latest.get("onnx_model_sha256")
        if (
            not isinstance(onnx_model_sha256, str)
            or not onnx_model_sha256
            or not isinstance(latest_sha, str)
            or not latest_sha
            or latest_sha != onnx_model_sha256
        ):
            return None, "missing or mismatched onnx_model_sha256"

    mont = latest.get("pixel_1000_span", {})
    mont_sys = _validate_cluster_pairs(mont.get("sys_clusters"))
    nih_sys = _validate_cluster_pairs(nih_res.get("sys_clusters"))
    mont_em = _validate_cluster_pairs(mont.get("emitted_clusters"))
    nih_em = _validate_cluster_pairs(nih_res.get("emitted_clusters"))
    if mont_sys is None or nih_sys is None or mont_em is None or nih_em is None:
        return None, "lacks valid per-image cluster arrays required for bootstrap 95% CI"

    tot_spans = int(mont["total_synthetic_spans"]) + int(nih_res["total_synthetic_spans"])
    tot_leaked = int(mont["emitted_leaked"]) + int(nih_res["emitted_leaked"])
    tot_emitted_spans = int(mont["emitted_spans"]) + int(nih_res["emitted_spans"])
    tot_emitted_redacted = int(mont["emitted_redacted"]) + int(nih_res["emitted_redacted"])
    tot_passed = int(mont["full_passed_images"]) + int(nih_res["full_passed_images"])
    tot_quar = int(mont["full_quarantined_images"]) + int(nih_res["full_quarantined_images"])
    pooled_sys = [*mont_sys, *nih_sys]
    pooled_em = [*mont_em, *nih_em]
    invariants_ok = (
        len(mont_sys) == int(mont["images_evaluated"])
        and len(nih_sys) == int(nih_res["images_evaluated"])
        and len(mont_em) == int(mont["full_passed_images"])
        and len(nih_em) == int(nih_res["full_passed_images"])
        and sum(b for _, b in pooled_sys) == tot_spans
        and sum(a for a, _ in pooled_sys) == tot_leaked
        and sum(b for _, b in pooled_em) == tot_emitted_spans
        and sum(a for a, _ in pooled_em) == tot_leaked
    )
    if not invariants_ok:
        return None, "cluster arrays do not match image counts or span totals"

    combined: dict[str, Any] = {
        "ocr_engine_mode": ocr_mode,
        "images_evaluated": tot_passed + tot_quar,
        "total_synthetic_spans": tot_spans,
        "full_passed_images": tot_passed,
        "full_quarantined_images": tot_quar,
        "quarantine_rate_ci_95": list(clopper_pearson_ci(tot_quar, tot_passed + tot_quar)),
        "emitted_spans": tot_emitted_spans,
        "emitted_redacted": tot_emitted_redacted,
        "emitted_leaked": tot_leaked,
        "emitted_leak_rate_ci_95": list(
            clopper_pearson_ci(tot_leaked, tot_emitted_spans)
            if tot_emitted_spans > 0
            else (0.0, 1.0)
        ),
        "system_emitted_leak_vs_all_spans_ci_95": list(clopper_pearson_ci(tot_leaked, tot_spans)),
        "system_emitted_leak_cluster_ci_95": list(
            cluster_bootstrap_ci(pooled_sys, seed=NIH_SEED) if pooled_sys else (0.0, 0.0)
        ),
        "emitted_leak_rate_cluster_ci_95": list(
            cluster_bootstrap_ci(pooled_em, seed=NIH_SEED) if pooled_em else (0.0, 1.0)
        ),
    }
    if ocr_mode == "hybrid_onnx":
        combined["onnx_conf_threshold"] = onnx_conf_threshold
        combined["onnx_model_sha256"] = onnx_model_sha256
    return combined, None


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify NIH 1,000-span & LiverUS-107 E2E.")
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
    ocr_mode: OcrMode = "hybrid_onnx" if args.onnx_model is not None else "rapidocr"
    onnx_sha256 = _sha256_file(args.onnx_model) if args.onnx_model is not None else None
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
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    nih_res = _run_nih_cxr_check(profile, engine, n_images=125, spans_per_image=8)
    us_rows = _run_liver_us_check(profile, engine)

    combined: dict[str, Any] | None = None
    latest_path = OUT_DIR / f"latest_report{suffix}.json"
    if latest_path.exists():
        latest = json.loads(latest_path.read_text(encoding="utf-8"))
        combined, skip_reason = _pool_cxr_reports(
            latest,
            nih_res,
            ocr_mode=ocr_mode,
            onnx_conf_threshold=args.onnx_conf if ocr_mode == "hybrid_onnx" else None,
            onnx_model_sha256=onnx_sha256 if ocr_mode == "hybrid_onnx" else None,
        )
        if skip_reason is not None:
            print(
                f"[WARN] Skipping pooled 2,000-span summary: {latest_path.name} {skip_reason}",
                flush=True,
            )
    elif suffix:
        print(
            f"[WARN] Missing paired report {latest_path.name}; skipping pooled 2,000-span summary.",
            flush=True,
        )

    hw = f"{platform.processor()} ({os.cpu_count()} logical cores, {platform.system()})"
    payload: dict[str, Any] = {
        "profile": f"{profile.profile_id}@{profile.version}",
        "ocr_engine_mode": ocr_mode,
        "redaction_padding_px": profile.quarantine.redaction_padding_px,
        "hardware": hw,
        "nih_1000_span": nih_res,
        "combined_cxr_2000_spans": combined,
        "liver_us_107_e2e": us_rows,
    }
    if ocr_mode == "hybrid_onnx":
        payload["onnx_conf_threshold"] = args.onnx_conf
        payload["onnx_model_sha256"] = onnx_sha256
    out_path = OUT_DIR / f"risk_verification{suffix}.json"
    out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    print("\n=== RISK VERIFICATION SUMMARY ===")
    print(
        "NIH 1,000 spans emitted leak vs all: "
        f"{format_ci_pct(nih_res['emitted_leaked'], nih_res['total_synthetic_spans'])}"
    )
    print(
        "NIH quarantine rate: "
        f"{format_ci_pct(nih_res['full_quarantined_images'], nih_res['images_evaluated'])}"
    )
    if combined is not None:
        print(
            "Combined Montgomery+NIH (2,000 spans) emitted leak vs all: "
            f"{format_ci_pct(combined['emitted_leaked'], combined['total_synthetic_spans'])}"
        )
    print(f"Wrote {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
