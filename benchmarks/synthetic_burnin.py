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
EVAL_SIZES: tuple[int, ...] = (15, 17, 19)

TUNING_BG_INTENSITY = 26
EVAL_BG_INTENSITY = 10
TUNING_FG_INTENSITY_RANGE: tuple[int, int] = (192, 210)
EVAL_FG_INTENSITY_RANGE: tuple[int, int] = (218, 250)

TUNING_PHI_VALUES: tuple[str, ...] = (
    "Họ tên: NGUYỄN VĂN AN",
    "Ngày sinh: 02/03/1988",
    "CCCD: 079088001122",
    "BHYT: DN4790001112223",
    "PK MẪU SỐ 01",
    "Mã BN: TUNE-0042",
)
EVAL_PHI_VALUES: tuple[str, ...] = (
    "TRẦN THỊ BÌNH",
    "NS: 19/11/1976",
    "001176009876",
    "GD4019998887776",
    "BV GIẢ LẬP A",
    "Mã: EVAL-9104",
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
    spans_per_image: int = 8,
    modality: str = "CR",
) -> tuple[Dataset, list[BoundingBox]]:
    """Overlay non-overlapping synthetic Vietnamese PHI spans into border slots."""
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

    # Deterministic 2xN non-overlapping slot grid inside top/bottom border bands.
    cols = max(1, (spans_per_image + 1) // 2)
    eval_band_h = max(30, int(height * 0.11))
    if split == "tuning":
        band_h = max(32, int(height * 0.12))
        inset_x = min(max(8, width // 24), max(0, (width - cols * 44) // 2))
        slot_w = max(40, (width - 2 * inset_x) // cols)
    else:
        band_h = eval_band_h
        inset_x = 0
        slot_w = max(40, width // cols)

    size_step = 2
    min_size = 12 if split == "tuning" else 11

    gt_boxes: list[BoundingBox] = []
    for idx in range(spans_per_image):
        if split == "tuning":
            row = 1 if idx < cols else 0
            col = (cols - 1) - (idx if idx < cols else idx - cols)
            slot_x0 = inset_x + col * slot_w + 4
            slot_x1 = min(width - inset_x - 4, inset_x + (col + 1) * slot_w - 4)
            slot_y0 = 0 if row == 0 else max(4, height - eval_band_h)
            slot_y1 = min(band_h - 4, height - 4) if row == 0 else height - 10
        else:
            row = 0 if idx < cols else 1
            col = idx if row == 0 else idx - cols
            slot_x0 = col * slot_w + 4
            slot_x1 = min(width - 4, (col + 1) * slot_w - 4)
            slot_y0 = 4 if row == 0 else max(4, height - band_h + 4)
            slot_y1 = min(band_h - 4, height - 4) if row == 0 else height - 4

        text = phi_pool[(idx + rng.randrange(len(phi_pool))) % len(phi_pool)]
        chosen_size = rng.choice(sizes)
        font = _load_font(font_names, size=chosen_size, rng=rng)
        bbox = draw.textbbox((0, 0), text, font=font)
        tw = int(bbox[2] - bbox[0])
        th = int(bbox[3] - bbox[1])

        avail_w = max(20, slot_x1 - slot_x0 - 6)
        avail_h = max(16, slot_y1 - slot_y0 - 4)
        while (tw > avail_w or th > avail_h) and chosen_size - size_step >= min_size:
            chosen_size -= size_step
            font = _load_font(font_names, size=chosen_size, rng=rng)
            bbox = draw.textbbox((0, 0), text, font=font)
            tw = int(bbox[2] - bbox[0])
            th = int(bbox[3] - bbox[1])

        tw = max(1, min(tw, avail_w))
        th = max(1, min(th, avail_h))
        max_jx = max(0, slot_x1 - slot_x0 - tw - 4)
        x0 = slot_x0 + (rng.randint(0, max_jx) if max_jx > 0 else 0)
        if split == "tuning":
            # Keep tuning y0 strictly outside eval y0 bands:
            # row 0: [0..3] vs eval >= 4; row 1: [base..base+3] vs eval >= base+4.
            y0 = slot_y0 + rng.randint(0, 3)
        else:
            max_jy = max(0, slot_y1 - slot_y0 - th - 4)
            y0 = slot_y0 + (rng.randint(0, max_jy) if max_jy > 0 else 0)
        x1 = min(width, x0 + tw + 4)
        y1 = min(height, y0 + th + 4)

        bg_val = TUNING_BG_INTENSITY if split == "tuning" else EVAL_BG_INTENSITY
        draw.rectangle([x0, y0, x1, y1], fill=bg_val)
        fg_range = TUNING_FG_INTENSITY_RANGE if split == "tuning" else EVAL_FG_INTENSITY_RANGE
        fill_val = rng.randint(*fg_range)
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
