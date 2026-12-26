"""Secondary real-DICOM 2D E2E benchmark on TCIA Pseudo-PHI-DICOM-Data (CR/DX/MG).

Reported separately from synthetic Vietnamese burn-in benchmarks per docs/BENCHMARK_PROTOCOL.md.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import time
from collections import Counter, defaultdict
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from pydicom import dcmread

from benchmarks.metrics import clopper_pearson_ci, format_ci_pct
from benchmarks.run_full_benchmark import BENCHMARK_KEY
from meddeid_vn.config import ProfileConfig, load_profile
from meddeid_vn.crypto import hash_case_id
from meddeid_vn.models import PipelineStatus
from meddeid_vn.pixel import OcrEngine, OcrMode, build_ocr_engine
from meddeid_vn.quarantine import ALLOWED_2D_MODALITIES, run_deid_pipeline

DEFAULT_ROOT = Path("data/raw/pseudo_phi_dicom_data")
DEFAULT_OUT = Path("data/output/benchmarks/tcia_2d_e2e.json")


def collect_tcia_2d_paths(root: Path) -> list[Path]:
    """Return sorted DICOM file paths under root whose Modality is in ALLOWED_2D_MODALITIES."""
    selected: list[Path] = []
    for path in sorted(root.rglob("*.dcm")):
        ds = dcmread(path, stop_before_pixels=True)
        modality = str(ds.get("Modality", "")).strip().upper()
        if modality in ALLOWED_2D_MODALITIES:
            selected.append(path)
    return selected


def evaluate_tcia_2d_files(
    paths: Sequence[Path],
    profile: ProfileConfig,
    engine: OcrEngine,
    key: bytes,
) -> dict[str, Any]:
    """Execute Stages 1-5 on real 2D DICOM files and return PHI-free metrics with 95% CI."""
    modality_counts: Counter[str] = Counter()
    modality_clean: Counter[str] = Counter()
    modality_quar: Counter[str] = Counter()
    quarantine_reasons: Counter[str] = Counter()

    clean_count = 0
    quarantined_count = 0
    private_before_clean = 0
    private_removed_clean = 0
    structural_passed = 0
    ts_preserved_count = 0
    photo_preserved_count = 0
    pid_outputs: dict[str, list[str]] = defaultdict(list)

    t0 = time.perf_counter()
    for idx, path in enumerate(paths):
        ds = dcmread(path)
        modality = str(ds.get("Modality", "")).strip().upper() or "UNKNOWN"
        modality_counts[modality] += 1
        priv_before = sum(1 for elem in ds.iterall() if elem.tag.is_private)
        orig_ts = str(ds.file_meta.get("TransferSyntaxUID", ""))
        orig_photo = str(ds.get("PhotometricInterpretation", "")).strip()
        raw_pid = str(ds.get("PatientID", "")).strip()
        src_pid_hash = hash_case_id(key, f"src_pid:{raw_pid}") if raw_pid else ""

        clean_ds, result, _ = run_deid_pipeline(
            ds,
            key=key,
            profile=profile,
            ocr_engine=engine,
            strict_full_image=False,
            run_dciodvfy=False,
        )

        if result.status is PipelineStatus.CLEAN and clean_ds is not None:
            clean_count += 1
            modality_clean[modality] += 1
            priv_after = sum(1 for elem in clean_ds.iterall() if elem.tag.is_private)
            private_before_clean += priv_before
            private_removed_clean += max(0, priv_before - priv_after)

            ts_ok = str(clean_ds.file_meta.get("TransferSyntaxUID", "")) == orig_ts
            photo_ok = str(clean_ds.get("PhotometricInterpretation", "")).strip() == orig_photo
            pir_ok = str(clean_ds.get("PatientIdentityRemoved", "")).strip().upper() == "YES"
            if ts_ok:
                ts_preserved_count += 1
            if photo_ok:
                photo_preserved_count += 1
            if ts_ok and photo_ok and pir_ok and priv_after == 0:
                structural_passed += 1

            out_pid = str(clean_ds.get("PatientID", "")).strip()
            if src_pid_hash and out_pid:
                pid_outputs[src_pid_hash].append(out_pid)
        else:
            quarantined_count += 1
            modality_quar[modality] += 1
            for reason in result.reasons:
                quarantine_reasons[reason.value] += 1

        if (idx + 1) % 20 == 0 or (idx + 1) == len(paths):
            print(
                f"[TCIA-2D] {idx + 1}/{len(paths)} done in {time.perf_counter() - t0:.1f}s "
                f"(clean={clean_count}, quarantine={quarantined_count})",
                flush=True,
            )

    elapsed = max(1e-6, time.perf_counter() - t0)
    total = len(paths)
    multi_patient_lists = [outs for outs in pid_outputs.values() if len(outs) >= 2]
    multi_consistent = sum(1 for outs in multi_patient_lists if len(set(outs)) == 1)

    return {
        "dataset": "TCIA Pseudo-PHI-DICOM-Data (2D subset, reported separately)",
        "profile": f"{profile.profile_id}@{profile.version}",
        "files_evaluated": total,
        "modalities": dict(sorted(modality_counts.items())),
        "clean_by_modality": dict(sorted(modality_clean.items())),
        "quarantined_by_modality": dict(sorted(modality_quar.items())),
        "clean_count": clean_count,
        "clean_rate_ci_95": (
            list(clopper_pearson_ci(clean_count, total)) if total > 0 else [0.0, 0.0]
        ),
        "quarantined_count": quarantined_count,
        "quarantine_rate_ci_95": (
            list(clopper_pearson_ci(quarantined_count, total)) if total > 0 else [0.0, 0.0]
        ),
        "quarantine_reasons": dict(sorted(quarantine_reasons.items())),
        "private_tags_before_on_clean": private_before_clean,
        "private_tags_removed_on_clean": private_removed_clean,
        "private_tag_removal_ci_95": (
            list(clopper_pearson_ci(private_removed_clean, private_before_clean))
            if private_before_clean > 0
            else [0.0, 0.0]
        ),
        "transfer_syntax_preserved_on_clean": ts_preserved_count,
        "photometric_preserved_on_clean": photo_preserved_count,
        "structural_integrity_passed": structural_passed,
        "structural_integrity_ci_95": (
            list(clopper_pearson_ci(structural_passed, clean_count))
            if clean_count > 0
            else [0.0, 0.0]
        ),
        "multi_image_patients_checked": len(multi_patient_lists),
        "multi_image_patients_consistent": multi_consistent,
        "elapsed_seconds_total": round(elapsed, 2),
        "cases_per_minute_cpu": round((total / elapsed) * 60.0, 2) if total > 0 else 0.0,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run real TCIA 2D E2E benchmark (CR/DX/MG).")
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    parser.add_argument("--profile", type=Path, default=Path("profiles/vn_strict_v1.yaml"))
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
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args(argv)

    profile = load_profile(args.profile)
    ocr_mode: OcrMode = "hybrid_onnx" if args.onnx_model is not None else "rapidocr"
    engine = build_ocr_engine(
        mode=ocr_mode,
        onnx_model_path=args.onnx_model,
        conf_threshold=args.onnx_conf,
    )
    paths = collect_tcia_2d_paths(args.root)
    if not paths:
        raise RuntimeError(f"No allowed 2D DICOM files found under {args.root}")

    report = evaluate_tcia_2d_files(paths, profile, engine, BENCHMARK_KEY)
    report["ocr_engine_mode"] = ocr_mode
    if ocr_mode == "hybrid_onnx":
        report["onnx_conf_threshold"] = args.onnx_conf
    report["hardware"] = (
        f"{platform.processor()} ({os.cpu_count()} logical cores, {platform.system()})"
    )

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2), encoding="utf-8")

    print("\n=== TCIA 2D E2E SUMMARY ===")
    print(f"Files: {report['files_evaluated']} {report['modalities']}")
    print(f"Clean: {format_ci_pct(report['clean_count'], report['files_evaluated'])}")
    print(f"Quarantine: {format_ci_pct(report['quarantined_count'], report['files_evaluated'])}")
    print(f"Reasons: {report['quarantine_reasons']}")
    priv_rem = report["private_tags_removed_on_clean"]
    priv_bef = report["private_tags_before_on_clean"]
    priv_fmt = format_ci_pct(priv_rem, priv_bef) if priv_bef > 0 else "0/0 (n/a)"
    print(f"Private tags (CLEAN): {priv_fmt}")
    print(
        "Longitudinal HMAC linkage (multi-image patients): "
        f"{report['multi_image_patients_consistent']}/{report['multi_image_patients_checked']}"
    )
    print(f"Wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
