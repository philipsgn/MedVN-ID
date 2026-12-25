"""Statistical evaluation metrics with exact Clopper-Pearson 95% confidence intervals."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import numpy as np
from numpy.typing import NDArray
from scipy.stats import beta  # type: ignore[import-untyped]

from meddeid_vn.pixel import BoundingBox


def clopper_pearson_ci(
    successes: int,
    trials: int,
    alpha: float = 0.05,
) -> tuple[float, float]:
    """Return exact two-sided Clopper-Pearson (1 - alpha) CI for k / n."""
    if trials <= 0:
        raise ValueError("trials must be > 0")
    if not (0 <= successes <= trials):
        raise ValueError("successes must satisfy 0 <= successes <= trials")
    if not (0.0 < alpha < 1.0):
        raise ValueError("alpha must lie strictly between 0 and 1")

    lower = (
        0.0
        if successes == 0
        else float(beta.ppf(alpha / 2.0, successes, trials - successes + 1))
    )
    upper = (
        1.0
        if successes == trials
        else float(beta.ppf(1.0 - alpha / 2.0, successes + 1, trials - successes))
    )
    return lower, upper


def format_ci_pct(successes: int, trials: int, alpha: float = 0.05) -> str:
    """Format k/n proportion with exact Clopper-Pearson 95% CI as percentage text."""
    lo, hi = clopper_pearson_ci(successes, trials, alpha=alpha)
    point = (successes / trials) * 100.0
    return f"{successes}/{trials} ({point:.1f}%, 95% CI [{lo * 100.0:.2f}%, {hi * 100.0:.2f}%])"


def cluster_bootstrap_ci(
    clusters: Sequence[tuple[int, int]],
    n_boot: int = 2000,
    alpha: float = 0.05,
    seed: int = 42,
) -> tuple[float, float]:
    """Return percentile cluster bootstrap (1 - alpha) CI resampling (successes, trials) units."""
    if not clusters:
        raise ValueError("clusters must be non-empty")
    if n_boot <= 0:
        raise ValueError("n_boot must be > 0")
    if not (0.0 < alpha < 1.0):
        raise ValueError("alpha must lie strictly between 0 and 1")

    arr = np.asarray(clusters, dtype=np.float64)
    if arr.ndim != 2 or arr.shape[1] != 2:
        raise ValueError("Each cluster entry must be a (successes, trials) pair")
    if np.any(arr[:, 1] < 0) or np.any(arr[:, 0] < 0) or np.any(arr[:, 0] > arr[:, 1]):
        raise ValueError("Cluster pairs must satisfy 0 <= successes <= trials")
    if float(np.sum(arr[:, 1])) <= 0.0:
        raise ValueError("Total trials across clusters must be > 0")

    n_clusters = int(arr.shape[0])
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, n_clusters, size=(n_boot, n_clusters))
    succ_sums = arr[idx, 0].sum(axis=1)
    trial_sums = arr[idx, 1].sum(axis=1)
    valid = trial_sums > 0
    if not np.any(valid):
        return 0.0, 0.0
    props = succ_sums[valid] / trial_sums[valid]
    lo = float(np.percentile(props, (alpha / 2.0) * 100.0))
    hi = float(np.percentile(props, (1.0 - alpha / 2.0) * 100.0))
    return max(0.0, min(1.0, lo)), max(0.0, min(1.0, hi))


def format_cluster_ci_pct(successes: int, trials: int, ci: tuple[float, float]) -> str:
    """Format k/n proportion with cluster bootstrap 95% CI as percentage text."""
    point = (successes / trials) * 100.0 if trials > 0 else 0.0
    return (
        f"{successes}/{trials} ({point:.2f}%, "
        f"cluster 95% CI [{ci[0] * 100.0:.2f}%, {ci[1] * 100.0:.2f}%])"
    )


def compute_box_recall(
    gt_boxes: Sequence[BoundingBox],
    redaction_mask: NDArray[Any],
    min_coverage: float = 0.85,
) -> tuple[int, int]:
    """Count ground-truth PHI boxes with >= min_coverage fraction redacted."""
    total = len(gt_boxes)
    if total == 0:
        return 0, 0
    mask = np.asarray(redaction_mask, dtype=bool)
    height, width = int(mask.shape[0]), int(mask.shape[1])
    covered = 0
    for box in gt_boxes:
        x0 = max(0, min(width, box.x0))
        x1 = max(0, min(width, box.x1))
        y0 = max(0, min(height, box.y0))
        y1 = max(0, min(height, box.y1))
        area = (x1 - x0) * (y1 - y0)
        if area <= 0:
            continue
        hit = int(np.count_nonzero(mask[y0:y1, x0:x1]))
        if (hit / area) >= min_coverage:
            covered += 1
    return covered, total


def compute_anatomical_false_redaction(
    redaction_mask: NDArray[Any],
    lung_mask: NDArray[Any],
) -> tuple[float, bool]:
    """Compute fraction of lung area overlapped by redactions and flag central lung hits."""
    red = np.asarray(redaction_mask, dtype=bool)
    lung = np.asarray(lung_mask, dtype=bool)
    if red.shape != lung.shape:
        raise ValueError("redaction_mask and lung_mask must share identical shape")

    lung_area = int(np.count_nonzero(lung))
    if lung_area == 0:
        return 0.0, False

    overlap_rate = float(np.count_nonzero(red & lung)) / float(lung_area)

    ys, xs = np.nonzero(lung)
    y0, y1 = int(ys.min()), int(ys.max())
    x0, x1 = int(xs.min()), int(xs.max())
    # Central 50% core of lung bounding box represents critical diagnostic zone.
    cy0 = y0 + int((y1 - y0) * 0.25)
    cy1 = y0 + int((y1 - y0) * 0.75)
    cx0 = x0 + int((x1 - x0) * 0.25)
    cx1 = x0 + int((x1 - x0) * 0.75)
    central_zone = np.zeros_like(lung, dtype=bool)
    central_zone[cy0:cy1, cx0:cx1] = True
    central_hit = bool(np.any(red & lung & central_zone))
    return overlap_rate, central_hit
