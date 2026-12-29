"""Self-contained Kaggle GPU T4 v3 training entrypoint for MedDeID-VN YOLOv8n ONNX.

Mirrors Track 4 ml/dataset_builder.py:
- TUNING_PHI_VALUES only (zero held-out eval PHI pool, zero real patient PHI).
- Disjoint _TRAIN_SIZES = (12, 14, 16, 18, 20, 22) and inverted contrast band.
- Positive collisions: view stamps, rotated 'M', and circled (L)/(R) lead markers.
- Hard negatives: marker-only images (vertical stamps, rotated 'M', circled (L)/(R))
  with empty YOLO label files to reduce false-positive firing on clean hospital markers.

NOTE: Designed to execute on Kaggle GPU T4. Never report v3 metrics until executed.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib
import shutil
import sys
from pathlib import Path

_REPO_ROOT = str(Path(__file__).resolve().parent.parent)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from ml.dataset_builder import build_yolo_burnin_dataset  # noqa: E402


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(65_536):
            digest.update(chunk)
    return digest.hexdigest()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build Track 4 v3 dataset (hard negatives + marker collisions) and train T4."
    )
    parser.add_argument("--data-dir", type=Path, default=Path("/tmp/yolo_burnin_vn_v3"))
    parser.add_argument("--tuning-cxr-dir", type=Path, default=None)
    parser.add_argument("--n-train", type=int, default=480)
    parser.add_argument("--n-val", type=int, default=100)
    parser.add_argument("--n-hard-neg-train", type=int, default=96)
    parser.add_argument("--n-hard-neg-val", type=int, default=20)
    parser.add_argument("--imgsz", type=int, default=800)
    parser.add_argument("--epochs", type=int, default=50)
    parser.add_argument("--batch", type=int, default=16)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--device", type=str, default="0")
    parser.add_argument("--weights", type=str, default="yolov8n.pt")
    parser.add_argument(
        "--export-path",
        type=Path,
        default=Path("/kaggle/working/meddeid_burnin_vn_v3.onnx"),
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
        n_hard_neg_train=args.n_hard_neg_train,
        n_hard_neg_val=args.n_hard_neg_val,
    )
    print(f"[ml-v3] Prepared dataset at {data_yaml}")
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
        name="vn_v3",
        exist_ok=True,
    )
    exported = Path(model.export(format="onnx", imgsz=args.imgsz, opset=12, simplify=False))
    args.export_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(exported, args.export_path)
    sha = _sha256_file(args.export_path)
    print(f"[ml-v3] Exported ONNX: {args.export_path}")
    print(f"[ml-v3] SHA-256: {sha}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
