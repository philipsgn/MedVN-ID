"""Download verified public datasets into gitignored data/raw/ with SHA-256 manifest."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

MONTGOMERY_BASE_URL = (
    "https://data.lhncbc.nlm.nih.gov/public/Tuberculosis-Chest-X-ray-Datasets/"
    "Montgomery-County-CXR-Set/MontgomerySet"
)
_PNG_LINK_RE = re.compile(r'href="(MCUCXR_[^"]+\.png)"')


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _list_remote_pngs(subdir_url: str) -> list[str]:
    html = urllib.request.urlopen(subdir_url, timeout=30).read().decode("utf-8", "ignore")
    return sorted(set(_PNG_LINK_RE.findall(html)))


def fetch_montgomery(
    dest_root: Path = Path("data/raw/cxr/MontgomerySet"),
    max_files: int = 20,
) -> Path:
    """Download Montgomery CXRs + manual left/right lung masks from official NLM directory."""
    cxr_url = f"{MONTGOMERY_BASE_URL}/CXR_png/"
    left_url = f"{MONTGOMERY_BASE_URL}/ManualMask/leftMask/"
    right_url = f"{MONTGOMERY_BASE_URL}/ManualMask/rightMask/"

    filenames = _list_remote_pngs(cxr_url)
    if not filenames:
        raise RuntimeError(f"No Montgomery PNG entries found at {cxr_url}")

    selected = filenames[:max_files] if max_files > 0 else filenames
    cxr_dir = dest_root / "CXR_png"
    left_dir = dest_root / "ManualMask" / "leftMask"
    right_dir = dest_root / "ManualMask" / "rightMask"
    for folder in (cxr_dir, left_dir, right_dir):
        folder.mkdir(parents=True, exist_ok=True)

    downloaded: list[str] = []
    for name in selected:
        for base_url, target_dir in (
            (cxr_url, cxr_dir),
            (left_url, left_dir),
            (right_url, right_dir),
        ):
            target = target_dir / name
            if not target.exists() or target.stat().st_size == 0:
                urllib.request.urlretrieve(f"{base_url}{name}", target)
        downloaded.append(_sha256(cxr_dir / name))

    manifest_path = dest_root.parent.parent / "DATASET_MANIFEST.json"
    existing: list[dict[str, object]] = []
    if manifest_path.exists():
        existing = json.loads(manifest_path.read_text(encoding="utf-8"))
    entry: dict[str, object] = {
        "name": "NLM-MontgomeryCXRSet",
        "source_url": MONTGOMERY_BASE_URL,
        "license": "U.S. Gov Public Domain / Open Research",
        "files_downloaded": len(downloaded),
        "sample_sha256": downloaded[0],
        "downloaded_at_utc": datetime.now(UTC).isoformat(),
    }
    filtered = [item for item in existing if item.get("name") != entry["name"]]
    filtered.append(entry)
    manifest_path.write_text(json.dumps(filtered, indent=2), encoding="utf-8")
    print(f"OK: downloaded {len(downloaded)} Montgomery CXR+mask pairs into {dest_root}")
    return dest_root


def main() -> int:
    parser = argparse.ArgumentParser(description="Fetch public benchmark datasets.")
    parser.add_argument("--montgomery", action="store_true", help="Download NLM-MontgomeryCXRSet.")
    parser.add_argument(
        "--max-files",
        type=int,
        default=20,
        help="Max CXR+mask pairs to fetch (0 = all 138).",
    )
    args = parser.parse_args()
    if args.montgomery:
        fetch_montgomery(max_files=args.max_files)
        return 0
    parser.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
