"""Real metadata de-identification baseline runners (no RSNA CTP claim)."""

from __future__ import annotations

import copy
import io
from collections.abc import Callable, Sequence
from typing import Any

import dicomanonymizer  # type: ignore[import-untyped]
from deid.config import DeidRecipe  # type: ignore[import-untyped]
from deid.dicom import get_identifiers, replace_identifiers  # type: ignore[import-untyped]
from pydantic import BaseModel, ConfigDict
from pydicom import dcmread, dcmwrite
from pydicom.dataset import Dataset
from pydicom.tag import BaseTag

from benchmarks.metrics import clopper_pearson_ci
from meddeid_vn.config import ProfileConfig
from meddeid_vn.crypto import apply_crypto_linkage
from meddeid_vn.metadata import filter_metadata

_PS315_BASIC_DROP = (
    "PatientName",
    "PatientID",
    "PatientBirthDate",
    "PatientSex",
    "AccessionNumber",
    "ReferringPhysicianName",
)


class MetadataBenchmarkRow(BaseModel):
    """PHI-free metadata recall row with exact Clopper-Pearson 95% CI."""

    model_config = ConfigDict(extra="forbid")

    system: str
    tool_version: str
    phi_removed: int
    total_phi_tags: int
    recall: float
    ci_lower: float
    ci_upper: float


def _is_phi_removed(original: Dataset, processed: Dataset, tag: BaseTag) -> bool:
    if tag not in processed:
        return True
    orig_val: Any = original[tag].value
    proc_val: Any = processed[tag].value
    if proc_val in ("", b"", None):
        return True
    if processed[tag].VR == "SQ":
        return len(proc_val) == 0
    return bool(str(proc_val) != str(orig_val))


def _run_ps315_basic(ds: Dataset) -> Dataset:
    out = copy.deepcopy(ds)
    for keyword in _PS315_BASIC_DROP:
        if keyword in out:
            del out[keyword]
    return out


def _run_dicom_anonymizer(ds: Dataset) -> Dataset:
    out = copy.deepcopy(ds)
    dicomanonymizer.anonymize_dataset(out, delete_private_tags=True)
    return out


def _run_deid(ds: Dataset) -> Dataset:
    buf = io.BytesIO()
    dcmwrite(buf, copy.deepcopy(ds), enforce_file_format=True)
    buf.seek(0)
    file_ds = dcmread(buf)
    ids = get_identifiers([file_ds])
    recipe = DeidRecipe(deid="dicom")
    cleaned = replace_identifiers(
        dicom_files=[file_ds],
        ids=ids,
        deid=recipe,
        save=False,
        remove_private=False,
    )
    return cleaned[0] if cleaned else file_ds


def _run_meddeid_full(ds: Dataset, key: bytes, profile: ProfileConfig) -> Dataset:
    filtered, _ = filter_metadata(ds, profile)
    linked, _ = apply_crypto_linkage(filtered, key, profile)
    return linked


def _run_meddeid_no_private_strip(ds: Dataset, key: bytes, profile: ProfileConfig) -> Dataset:
    out = _run_meddeid_full(ds, key, profile)
    for elem in ds:
        grp = elem.tag.group
        if elem.tag.is_private or 0x6000 <= grp <= 0x60FF or 0x5000 <= grp <= 0x50FF:
            out.add(copy.deepcopy(elem))
    return out


def evaluate_metadata_systems(
    datasets: Sequence[Dataset],
    phi_tags: Sequence[BaseTag],
    key: bytes,
    profile: ProfileConfig,
) -> list[MetadataBenchmarkRow]:
    """Run all comparison systems and ablations against identical synthetic datasets."""
    import deid  # type: ignore[import-untyped]

    da_version = str(getattr(dicomanonymizer, "__version__", "2.1.0"))
    runners: list[tuple[str, str, Callable[[Dataset], Dataset]]] = [
        ("no_op", "baseline", lambda ds: copy.deepcopy(ds)),
        ("ps315_basic", "self-impl", _run_ps315_basic),
        ("dicom-anonymizer", da_version, _run_dicom_anonymizer),
        ("deid", str(getattr(deid, "__version__", "0.4.13")), _run_deid),
        (
            "meddeid_vn_full",
            f"{profile.profile_id}@{profile.version}",
            lambda ds: _run_meddeid_full(ds, key, profile),
        ),
        (
            "meddeid_vn_no_private_strip",
            f"{profile.profile_id}@{profile.version} (ablation)",
            lambda ds: _run_meddeid_no_private_strip(ds, key, profile),
        ),
    ]

    rows: list[MetadataBenchmarkRow] = []
    for name, version, fn in runners:
        removed = 0
        total = 0
        for ds in datasets:
            processed = fn(ds)
            for tag in phi_tags:
                if tag in ds:
                    total += 1
                    if _is_phi_removed(ds, processed, tag):
                        removed += 1
        lo, hi = clopper_pearson_ci(removed, total) if total > 0 else (0.0, 0.0)
        rows.append(
            MetadataBenchmarkRow(
                system=name,
                tool_version=version,
                phi_removed=removed,
                total_phi_tags=total,
                recall=(removed / total) if total > 0 else 0.0,
                ci_lower=lo,
                ci_upper=hi,
            )
        )
    return rows
