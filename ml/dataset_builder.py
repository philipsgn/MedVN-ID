"""YOLO dataset generator with marker-collision augmentation for Kaggle GPU T4 training.

Strictly excludes held-out evaluation images: when pointed at Montgomery CXR_png, only the
first 13 sorted tuning files are allowed; otherwise generates clean chest phantoms.
"""

from __future__ import annotations

import random
from pathlib import Path
from typing import Any

import numpy as np
import yaml
from PIL import Image, ImageDraw, ImageFont

from benchmarks.synthetic_burnin import TUNING_PHI_VALUES

_MARKERS: tuple[str, ...] = ("PA", "ERECT", "AP", "PORTABLE", "(L)", "R")
_TRAIN_SIZES: tuple[int, ...] = (12, 14, 16, 18, 20, 22)
MAX_TUNING_CXRS = 13
_WINDOWS_FONTS = Path("C:/Windows/Fonts")
_FONT_CANDIDATES = ("arial.ttf", "calibri.ttf", "DejaVuSans.ttf")


def _load_font(size: int) -> Any:
    for name in _FONT_CANDIDATES:
        win_path = _WINDOWS_FONTS / name
        if win_path.exists():
            return ImageFont.truetype(str(win_path), size=size)
        linux_path = Path("/usr/share/fonts/truetype/dejavu") / name
        if linux_path.exists():
            return ImageFont.truetype(str(linux_path), size=size)
    return ImageFont.load_default()


def _make_phantom(size: int, rng: random.Random) -> np.ndarray[Any, Any]:
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    cy, cx = size * (0.48 + rng.uniform(-0.04, 0.04)), size * (0.50 + rng.uniform(-0.03, 0.03))
    torso = ((xx - cx) / (size * 0.36)) ** 2 + ((yy - cy) / (size * 0.38)) ** 2 <= 1.0
    left = ((xx - size * 0.37) / (size * 0.12)) ** 2 + (
        (yy - size * 0.46) / (size * 0.22)
    ) ** 2 <= 1.0
    right = ((xx - size * 0.63) / (size * 0.12)) ** 2 + (
        (yy - size * 0.46) / (size * 0.22)
    ) ** 2 <= 1.0
    spine = np.abs(xx - cx) < size * 0.035

    arr = np.full((size, size), float(rng.randint(10, 28)), dtype=np.float32)
    arr[torso] = rng.randint(115, 145) + 20.0 * np.sin(yy[torso] / 14.0)
    arr[left | right] = rng.randint(36, 56) + 10.0 * np.sin(yy[left | right] / 10.0)
    arr[torso & spine] = rng.randint(165, 195)
    return np.clip(arr, 0.0, 255.0).astype(np.uint8)


def _draw_augmented_sample(
    base_u8: np.ndarray[Any, Any],
    seed: int,
    spans_per_image: int,
    marker_collision_prob: float,
) -> tuple[Image.Image, list[tuple[float, float, float, float]]]:
    rng = random.Random(seed)
    h, w = int(base_u8.shape[0]), int(base_u8.shape[1])
    img = Image.fromarray(base_u8.copy(), mode="L")
    draw = ImageDraw.Draw(img)
    pool = TUNING_PHI_VALUES
    labels: list[tuple[float, float, float, float]] = []

    band_h = max(36, int(h * 0.13))
    cols = max(1, (spans_per_image + 1) // 2)
    slot_w = max(48, w // cols)

    for idx in range(spans_per_image):
        row = 0 if idx < cols else 1
        col = idx if row == 0 else idx - cols
        sx0 = col * slot_w + 4
        sx1 = min(w - 4, (col + 1) * slot_w - 4)
        sy0 = 4 if row == 0 else max(4, h - band_h + 4)
        sy1 = min(band_h - 4, h - 4) if row == 0 else h - 4

        text = rng.choice(pool)
        size = rng.choice(_TRAIN_SIZES)
        font = _load_font(size)
        bbox = draw.textbbox((0, 0), text, font=font)
        tw, th = max(12, int(bbox[2] - bbox[0])), max(10, int(bbox[3] - bbox[1]))
        tw = min(tw, max(16, sx1 - sx0 - 6))
        th = min(th, max(12, sy1 - sy0 - 4))
        jx = max(0, sx1 - sx0 - tw - 4)
        jy = max(0, sy1 - sy0 - th - 4)
        x0 = sx0 + (rng.randint(0, jx) if jx > 0 else 0)
        y0 = sy0 + (rng.randint(0, jy) if jy > 0 else 0)
        x1 = min(w, x0 + tw + 4)
        y1 = min(h, y0 + th + 4)

        # Simulate colliding inverted hospital view/lead stamps (e.g. PA / ERECT / (L)).
        if rng.random() < marker_collision_prob:
            marker = rng.choice(_MARKERS)
            m_font = _load_font(rng.randint(14, 22))
            mb = draw.textbbox((0, 0), marker, font=m_font)
            mw, mh = int(mb[2] - mb[0]), int(mb[3] - mb[1])
            mx0 = max(0, min(w - mw - 4, x0 + rng.randint(-12, max(1, tw // 2))))
            my0 = max(0, min(h - mh - 4, y0 + rng.randint(-8, 8)))
            draw.rectangle([mx0, my0, mx0 + mw + 4, my0 + mh + 4], fill=245)
            draw.text((mx0 + 2, my0 + 1), marker, fill=10, font=m_font)

        inverted = rng.random() < 0.78
        bg_fill = rng.randint(18, 36) if inverted else rng.randint(220, 248)
        fg_fill = rng.randint(190, 214) if inverted else rng.randint(0, 24)
        draw.rectangle([x0, y0, x1, y1], fill=bg_fill)
        draw.text((x0 + 2, y0 + 1), text, fill=fg_fill, font=font)

        xc = ((x0 + x1) * 0.5) / w
        yc = ((y0 + y1) * 0.5) / h
        bw = (x1 - x0) / w
        bh = (y1 - y0) / h
        labels.append((xc, yc, bw, bh))

    return img, labels


def build_yolo_burnin_dataset(
    output_dir: Path | str,
    n_train: int = 160,
    n_val: int = 40,
    image_size: int = 800,
    spans_per_image: int = 8,
    marker_collision_prob: float = 0.55,
    seed: int = 42,
    tuning_cxr_dir: Path | str | None = None,
    max_tuning_cxrs: int = 13,
) -> Path:
    """Create a disjoint train/val YOLO dataset with marker-collision synthetic VN PHI."""
    if not (0 <= max_tuning_cxrs <= MAX_TUNING_CXRS):
        raise ValueError(f"max_tuning_cxrs must be in [0, {MAX_TUNING_CXRS}]")
    out = Path(output_dir)
    for split in ("train", "val"):
        (out / "images" / split).mkdir(parents=True, exist_ok=True)
        (out / "labels" / split).mkdir(parents=True, exist_ok=True)

    tuning_imgs: list[np.ndarray[Any, Any]] = []
    if tuning_cxr_dir is not None:
        cxr_path = Path(tuning_cxr_dir)
        # Hard guard: never consume beyond the reserved tuning prefix (default 13 images).
        allowed = sorted(cxr_path.glob("*.png"))[:max_tuning_cxrs]
        for p in allowed:
            tuning_imgs.append(
                np.asarray(
                    Image.open(p).convert("L").resize((image_size, image_size)),
                    dtype=np.uint8,
                )
            )

    rng = random.Random(seed)
    total = n_train + n_val
    for idx in range(total):
        split = "train" if idx < n_train else "val"
        if tuning_imgs:
            # Keep background split disjoint across train/val when tuning CXRs are supplied.
            cut = max(1, int(len(tuning_imgs) * 0.8)) if len(tuning_imgs) > 1 else 1
            pool_imgs = tuning_imgs[:cut] if split == "train" else tuning_imgs[cut:] or tuning_imgs
            base = rng.choice(pool_imgs)
        else:
            base = _make_phantom(image_size, rng)

        img, boxes = _draw_augmented_sample(
            base,
            seed=seed * 1000 + idx,
            spans_per_image=spans_per_image,
            marker_collision_prob=marker_collision_prob,
        )
        stem = f"burnin_{split}_{idx:05d}"
        img.save(out / "images" / split / f"{stem}.png")
        lines = [f"0 {xc:.6f} {yc:.6f} {bw:.6f} {bh:.6f}" for xc, yc, bw, bh in boxes]
        (out / "labels" / split / f"{stem}.txt").write_text(
            "\n".join(lines) + "\n",
            encoding="utf-8",
        )

    yaml_path = out / "data.yaml"
    data_cfg = {
        "path": str(out.resolve()),
        "train": "images/train",
        "val": "images/val",
        "names": {0: "burned_in_phi"},
    }
    yaml_path.write_text(yaml.safe_dump(data_cfg, sort_keys=False), encoding="utf-8")
    return yaml_path
