"""Download a bounded representative subset of IDC/TCIA b_mode_and_ceus_liver DICOMs."""

from __future__ import annotations

import argparse
import importlib
import json
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pydicom

COLLECTION_ID = "b_mode_and_ceus_liver"
DEFAULT_OUT_DIR = Path("data/raw/dicom/B-MODE-AND-CEUS-LIVER")


def fetch_ultrasound_subset(
    out_dir: Path = DEFAULT_OUT_DIR,
    max_series: int = 20,
    max_total_mb: float = 300.0,
) -> dict[str, Any]:
    """Fetch smallest distinct US series up to max_series and max_total_mb cap."""
    idc_mod = importlib.import_module("idc_index")
    client: Any = idc_mod.IDCClient()
    df = client.index
    subset = df[df["collection_id"] == COLLECTION_ID].copy()
    if subset.empty:
        raise RuntimeError(f"Collection {COLLECTION_ID!r} not found in IDC index")

    subset = subset.sort_values("series_size_MB", ascending=True)
    selected_uids: list[str] = []
    cumulative_mb = 0.0
    for _, row in subset.iterrows():
        if len(selected_uids) >= max_series:
            break
        size_mb = float(row["series_size_MB"])
        if cumulative_mb + size_mb > max_total_mb:
            continue
        uid = str(row["SeriesInstanceUID"])
        if uid not in selected_uids:
            selected_uids.append(uid)
            cumulative_mb += size_mb

    if not selected_uids:
        smallest = float(subset.iloc[0]["series_size_MB"])
        raise RuntimeError(
            f"No series fit inside max_total_mb={max_total_mb} (smallest={smallest:.1f} MB)"
        )

    out_dir.mkdir(parents=True, exist_ok=True)
    print(
        f"Selected {len(selected_uids)} series (~{cumulative_mb:.1f} MB <= {max_total_mb} MB). "
        "Downloading via idc-index...",
        flush=True,
    )
    client.download_dicom_series(seriesInstanceUID=selected_uids, downloadDir=str(out_dir))

    dcms = sorted(out_dir.rglob("*.dcm"))
    multiframe = 0
    with_us_roi = 0
    with_private = 0
    read_errors = 0
    manufacturers: Counter[str] = Counter()
    for path in dcms:
        try:
            ds = pydicom.dcmread(path, stop_before_pixels=True)
        except Exception:
            read_errors += 1
            continue
        if int(ds.get("NumberOfFrames", 1) or 1) > 1:
            multiframe += 1
        if "SequenceOfUltrasoundRegions" in ds:
            with_us_roi += 1
        if any(elem.tag.is_private for elem in ds):
            with_private += 1
        manufacturers[str(ds.get("Manufacturer", "?"))[:24]] += 1

    actual_mb = sum(p.stat().st_size for p in dcms) / (1024.0 * 1024.0)
    summary: dict[str, Any] = {
        "name": "B-MODE-AND-CEUS-LIVER (IDC bounded subset)",
        "collection_id": COLLECTION_ID,
        "license": "CC BY 4.0",
        "series_downloaded": len(selected_uids),
        "dicom_files": len(dcms),
        "actual_size_mb": round(actual_mb, 2),
        "multiframe_files": multiframe,
        "with_0018_6011_us_roi": with_us_roi,
        "with_private_tags": with_private,
        "read_errors": read_errors,
        "manufacturers": dict(manufacturers.most_common(10)),
        "downloaded_at_utc": datetime.now(UTC).isoformat(),
    }

    manifest_path = Path("data/raw/DATASET_MANIFEST.json")
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    existing: list[dict[str, Any]] = []
    if manifest_path.exists():
        existing = json.loads(manifest_path.read_text(encoding="utf-8"))
    filtered = [item for item in existing if item.get("collection_id") != COLLECTION_ID]
    filtered.append(summary)
    manifest_path.write_text(json.dumps(filtered, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2), flush=True)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Fetch bounded IDC ultrasound DICOM subset.")
    parser.add_argument("--out-dir", default=str(DEFAULT_OUT_DIR))
    parser.add_argument("--max-series", type=int, default=20)
    parser.add_argument("--max-total-mb", type=float, default=300.0)
    args = parser.parse_args()
    fetch_ultrasound_subset(
        out_dir=Path(args.out_dir),
        max_series=args.max_series,
        max_total_mb=args.max_total_mb,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
