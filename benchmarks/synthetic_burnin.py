"""Deterministic synthetic Vietnamese burn-in generator with disjoint tuning/eval splits."""

from __future__ import annotations

import random
from pathlib import Path
from typing import Any, Literal

import numpy as np
from numpy.typing import NDArray
from PIL import Image, ImageDraw, ImageFont
from pydicom.dataset import Dataset, FileMetaDataset
from pydicom.uid import UID, ExplicitVRLittleEndian

from meddeid_vn.pixel import BoundingBox

SplitName = Literal["tuning", "eval"]

# Strictly disjoint font packs, sizes, contrasts, and synthetic Vietnamese PHI strings.
TUNING_FONT_NAMES: tuple[str, ...] = ("arial.ttf", "calibri.ttf")
EVAL_FONT_NAMES: tuple[str, ...] = ("cour.ttf", "georgia.ttf", "consola.ttf")

TUNING_SIZES: tuple[int, ...] = (16, 20)
EVAL_SIZES: tuple[int, ...] = (18, 22, 26)

TUNING_PHI_VALUES: tuple[str, ...] = (
    "Họ tên: NGUYỄN VĂN AN",
    "Ngày sinh: 02/03/1988",
    "CCCD: 079088001122",
    "BHYT: DN4790001112223",
    "PK MẪU SỐ 01",
    "Mã BN: TUNE-0042",
)
EVAL_PHI_VALUES: tuple[str, ...] = (
    "Họ và tên: TRẦN THỊ BÌNH",
    "NS: 19/11/1976",
    "CCCD 001176009876",
    "BHYT GD4019998887776",
    "BV ĐA KHOA GIẢ LẬP",
    "Mã BN: EVAL-9104",
)

_WINDOWS_FONTS_DIR = Path("C:/Windows/Fonts")


def _load_font(font_names: tuple[str, ...], size: int, rng: random.Random) -> Any:
    candidates = [_WINDOWS_FONTS_DIR / name for name in font_names]
    rng.shuffle(candidates)
    for path in candidates:
        if path.exists():
            return ImageFont.truetype(str(path), size=size)
    return ImageFont.load_default()


def generate_burnin_dicom(
    base_image: NDArray[Any],
    split: SplitName,
    seed: int,
    spans_per_image: int = 4,
    modality: str = "CR",
) -> tuple[Dataset, list[BoundingBox]]:
    """Overlay disjoint synthetic Vietnamese PHI spans into border bands of a clean 2D image."""
    if base_image.ndim != 2:
        raise ValueError("base_image must be a 2D grayscale array")

    rng = random.Random(seed)
    img_u8 = (
        base_image.copy()
        if base_image.dtype == np.uint8
        else np.clip(base_image, 0, 255).astype(np.uint8)
    )
    height, width = int(img_u8.shape[0]), int(img_u8.shape[1])

    font_names = TUNING_FONT_NAMES if split == "tuning" else EVAL_FONT_NAMES
    sizes = TUNING_SIZES if split == "tuning" else EVAL_SIZES
    phi_pool = TUNING_PHI_VALUES if split == "tuning" else EVAL_PHI_VALUES

    pil_img = Image.fromarray(img_u8, mode="L")
    draw = ImageDraw.Draw(pil_img)

    top_band_max = max(32, int(height * 0.11))
    bottom_band_min = min(height - 32, int(height * 0.89))

    gt_boxes: list[BoundingBox] = []
    for idx in range(spans_per_image):
        text = phi_pool[(idx + rng.randrange(len(phi_pool))) % len(phi_pool)]
        size = max(12, min(rng.choice(sizes), max(12, top_band_max // 2)))
        font = _load_font(font_names, size=size, rng=rng)
        bbox = draw.textbbox((0, 0), text, font=font)
        tw = max(1, int(bbox[2] - bbox[0]))
        th = max(1, int(bbox[3] - bbox[1]))

        max_x = max(4, width - tw - 6)
        x = rng.randint(4, max_x)
        if idx % 2 == 0:
            y = rng.randint(2, max(2, top_band_max - th - 2))
        else:
            y = rng.randint(max(2, bottom_band_min), max(2, height - th - 2))

        x0 = max(0, min(width - 1, x))
        y0 = max(0, min(height - 1, y))
        x1 = max(x0 + 1, min(width, x + tw + 4))
        y1 = max(y0 + 1, min(height, y + th + 4))

        # High-contrast dark backing strip mimicking scanner burn-in overlay.
        draw.rectangle([x0, y0, x1, y1], fill=10)
        fill_val = 235 if split == "tuning" else rng.randint(215, 250)
        draw.text((x0 + 2, y0 + 1), text, fill=fill_val, font=font)
        gt_boxes.append(BoundingBox(x0=x0, y0=y0, x1=x1, y1=y1))

    final_arr = np.asarray(pil_img, dtype=np.uint8)
    meta = FileMetaDataset()
    meta.MediaStorageSOPClassUID = UID("1.2.840.10008.5.1.4.1.1.1")
    meta.MediaStorageSOPInstanceUID = UID(f"1.2.826.0.1.3680043.8.498.90{seed % 10000:04d}")
    meta.TransferSyntaxUID = ExplicitVRLittleEndian

    ds = Dataset()
    ds.file_meta = meta
    ds.Modality = modality
    ds.SOPClassUID = UID("1.2.840.10008.5.1.4.1.1.1")
    ds.SOPInstanceUID = meta.MediaStorageSOPInstanceUID
    ds.StudyInstanceUID = UID(f"1.2.826.0.1.3680043.8.498.91{seed % 10000:04d}")
    ds.SeriesInstanceUID = UID(f"1.2.826.0.1.3680043.8.498.92{seed % 10000:04d}")
    ds.PatientName = f"SYNTH_{split.upper()}_{seed}"
    ds.PatientID = f"SYNTH-{split.upper()}-{seed}"
    ds.AccessionNumber = f"SACC{seed:06d}"
    ds.StudyDate = "20240815"
    ds.Rows = height
    ds.Columns = width
    ds.BitsAllocated = 8
    ds.BitsStored = 8
    ds.HighBit = 7
    ds.PixelRepresentation = 0
    ds.PhotometricInterpretation = "MONOCHROME2"
    ds.SamplesPerPixel = 1
    ds.PixelData = final_arr.tobytes()
    return ds, gt_boxes
