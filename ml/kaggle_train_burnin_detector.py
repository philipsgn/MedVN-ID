"""Kaggle GPU T4 training entrypoint for YOLOv8n Vietnamese burn-in PHI detector (ONNX).

NOTE: Designed to execute on Kaggle GPU (T4/P100) where `ultralytics` and CUDA are installed.
Not executed on local CPU; never claim mAP or leak improvements until an actual run is recorded.
"""

from __future__ import annotations

import argparse
import importlib
import shutil
from pathlib import Path

from ml.dataset_builder import build_yolo_burnin_dataset


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build marker-collision VN burn-in dataset, train YOLOv8n, and export ONNX."
    )
    parser.add_argument("--data-dir", type=Path, default=Path("data/tmp/yolo_burnin_vn"))
    parser.add_argument("--tuning-cxr-dir", type=Path, default=None)
    parser.add_argument("--n-train", type=int, default=400)
    parser.add_argument("--n-val", type=int, default=80)
    parser.add_argument("--imgsz", type=int, default=800)
    parser.add_argument("--epochs", type=int, default=40)
    parser.add_argument("--batch", type=int, default=16)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--device", type=str, default="0")
    parser.add_argument("--weights", type=str, default="yolov8n.pt")
    parser.add_argument(
        "--export-path",
        type=Path,
        default=Path("models/meddeid_burnin_vn_v1.onnx"),
    )
    parser.add_argument("--dataset-only", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    data_yaml = build_yolo_burnin_dataset(
        output_dir=args.data_dir,
        n_train=args.n_train,
        n_val=args.n_val,
        image_size=args.imgsz,
        seed=args.seed,
        tuning_cxr_dir=args.tuning_cxr_dir,
    )
    print(f"[ml] Prepared YOLO dataset at {data_yaml}")
    if args.dataset_only:
        return 0

    ultralytics = importlib.import_module("ultralytics")
    model = ultralytics.YOLO(args.weights)
    model.train(
        data=str(data_yaml),
        epochs=args.epochs,
        imgsz=args.imgsz,
        batch=args.batch,
        seed=args.seed,
        device=args.device,
        project="runs/meddeid_burnin",
        name="vn_v1",
        exist_ok=True,
    )
    exported = Path(model.export(format="onnx", imgsz=args.imgsz, opset=12, simplify=False))
    args.export_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(exported, args.export_path)
    print(f"[ml] Exported ONNX detector to {args.export_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
