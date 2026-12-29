# Stage 3 Optional Kaggle GPU T4 Burn-In Detector (`ml/`)

> **Status:** Kaggle GPU T4 **v2** executed (`40` epochs, `0.054h`, `12.25 MB` ONNX, disjoint train pools: `TUNING_PHI_VALUES` + disjoint sizes/contrasts; synthetic val `mAP50=1.0`, `mAP50-95=0.994`). Held-out `v4` results (`conf=0.75`, tuned on `[:13]` Montgomery only): pooled CXR `2/2,000` (`[0.01%, 0.36%]`, cluster `[0.00%, 0.25%]`), Montgomery `0/1,000` (`[0.00%, 0.37%]`); keep `RapidOCR v3` for `US` (`LiverUS-107` quarantined `3/3` `[29.24%, 100.00%]` due to domain shift). See `docs/BENCHMARK_RESULTS.md`.

## Why This Exists

In the v3 held-out CXR benchmark (`n=2,000` spans across Montgomery + NIH), all **3/3 remaining emitted leaks** shared one failure mode: synthetic Vietnamese PHI colliding directly with inverted hospital lead/view markers (`PA`, `ERECT`, `(L)`, rotated `M`).

This module builds a **single-class (`0: burned_in_phi`) marker-collision dataset** and trains a lightweight **YOLOv8n** detector exported to **ONNX**, so Stage 3 CPU deployments can run:

```python
from meddeid_vn.pixel import HybridBurnInOcrEngine, OnnxBurnInDetector, RapidOcrAdapter

engine = HybridBurnInOcrEngine(
    primary=RapidOcrAdapter(scan_border_strips=True),
    detector=OnnxBurnInDetector("models/meddeid_burnin_vn_v1.onnx", conf_threshold=0.75),
)
```

## Leakage Protection

- Zero real patient PHI.
- When `--tuning-cxr-dir` is passed (e.g., Montgomery `CXR_png`), `build_yolo_burnin_dataset` strictly caps intake to the first `13` sorted files (`max_tuning_cxrs=13`), never touching the `125` held-out evaluation CXRs.
- Without `--tuning-cxr-dir`, generates synthetic chest phantoms cleanly offline.

## Quick Run on Kaggle Notebook (GPU T4 / P100)

Use the 1-click notebook [kaggle_burnin_t4.ipynb](kaggle_burnin_t4.ipynb) or run the CLI directly:

```bash
pip install ultralytics onnxruntime
python -m ml.kaggle_train_burnin_detector \
  --n-train 400 --n-val 80 --epochs 40 --imgsz 800 --batch 16 --device 0 \
  --export-path models/meddeid_burnin_vn_v1.onnx
```

Then download `models/meddeid_burnin_vn_v1.onnx` locally (keep large `.onnx` binaries gitignored unless released cleanly via GitHub Releases) and benchmark `HybridBurnInOcrEngine` on the exact same held-out Montgomery + NIH sets with `Clopper-Pearson 95% CI`.
