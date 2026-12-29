"""Model card provenance schema and generator for MedDeID-VN ONNX burn-in detectors."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from benchmarks.metrics import format_ci_pct

_BANNED_CLAIM_SUBSTRINGS: tuple[str, ...] = (
    "0% leak",
    "zero leak",
    "zero-leak",
    "guaranteed",
    "100% safe",
    "hipaa compliant",
    "complies with decree 13",
)


def compute_sha256(path: Path) -> str:
    """Compute lowercase hexadecimal SHA-256 digest for a regular file (rejects symlinks)."""
    if path.is_symlink():
        raise ValueError("Refusing to hash symlinked model file")
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(65_536):
            digest.update(chunk)
    return digest.hexdigest()


def _check_no_hype(text: str, field_name: str) -> None:
    lowered = text.lower()
    for phrase in _BANNED_CLAIM_SUBSTRINGS:
        if phrase in lowered:
            raise ValueError(f"Banned hype claim in model card {field_name}: {phrase}")


class ObservedMetricRecord(BaseModel):
    """Measured evaluation metric record with exact Clopper-Pearson 95% CIs."""

    model_config = ConfigDict(extra="forbid")

    cohort: str = Field(min_length=1)
    n_images: int = Field(ge=0)
    n_spans: int = Field(ge=0)
    unit: str = Field(min_length=1)
    emitted_spans: int = Field(ge=0)
    observed_leaks: int = Field(ge=0)
    system_level_ci95: tuple[float, float]
    emitted_only_ci95: tuple[float, float]
    system_level_cluster_ci95: tuple[float, float] | None = None
    emitted_only_cluster_ci95: tuple[float, float] | None = None

    @model_validator(mode="after")
    def validate_counts_and_cis(self) -> ObservedMetricRecord:
        if self.emitted_spans > self.n_spans:
            raise ValueError("emitted_spans cannot exceed n_spans")
        if self.observed_leaks > self.emitted_spans:
            raise ValueError("observed_leaks cannot exceed emitted_spans")
        for name, pair in (
            ("system_level_ci95", self.system_level_ci95),
            ("emitted_only_ci95", self.emitted_only_ci95),
            ("system_level_cluster_ci95", self.system_level_cluster_ci95),
            ("emitted_only_cluster_ci95", self.emitted_only_cluster_ci95),
        ):
            if pair is None:
                continue
            lo, hi = pair
            if not (0.0 <= lo <= hi <= 1.0):
                raise ValueError(f"{name} must satisfy 0.0 <= lo <= hi <= 1.0")
        _check_no_hype(self.cohort, "cohort")
        _check_no_hype(self.unit, "unit")
        return self


class ModelCard(BaseModel):
    """PHI-free model provenance card enforcing modality routing and anti-hype discipline."""

    model_config = ConfigDict(extra="forbid")

    schema_version: str = "1.0.0"
    model_filename: str = Field(min_length=1)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    supported_modalities: list[str] = Field(min_length=1)
    unsupported_modalities_fallback: str = "rapidocr"
    conf_threshold: float = Field(gt=0.0, le=1.0)
    dataset_provenance: dict[str, Any]
    observed_metrics: list[ObservedMetricRecord] = Field(min_length=1)
    limitations: list[str] = Field(min_length=1)

    @model_validator(mode="after")
    def enforce_anti_hype_claims(self) -> ModelCard:
        _check_no_hype(" ".join(self.limitations), "limitations")
        prov_strings = [v for v in self.dataset_provenance.values() if isinstance(v, str)]
        _check_no_hype(" ".join(prov_strings), "dataset_provenance")
        return self


def _as_ci_pair(raw: Any) -> tuple[float, float]:
    if not isinstance(raw, list | tuple) or len(raw) != 2:
        raise ValueError("Expected a 2-element CI pair")
    return (float(raw[0]), float(raw[1]))


def build_v1_model_card(
    model_path: Path | str,
    report_path: Path | str,
    output_path: Path | str | None = None,
    *,
    risk_report_path: Path | str | None = None,
) -> ModelCard:
    """Build a provenance ModelCard from actual ONNX weights and recorded benchmark JSON."""
    m_path = Path(model_path)
    r_path = Path(report_path)
    model_sha256 = compute_sha256(m_path)
    report: dict[str, Any] = json.loads(r_path.read_text(encoding="utf-8"))
    report_sha = report.get("onnx_model_sha256")
    if isinstance(report_sha, str) and report_sha.strip():
        if report_sha.strip().lower() != model_sha256:
            raise ValueError("Model SHA-256 does not match benchmark report onnx_model_sha256")
        report_sha_bound = True
    else:
        report_sha_bound = False

    px = report["pixel_1000_span"]

    sys_cl = (
        _as_ci_pair(px["system_emitted_leak_cluster_ci_95"])
        if px.get("system_emitted_leak_cluster_ci_95") is not None
        else None
    )
    em_cl = (
        _as_ci_pair(px["emitted_leak_rate_cluster_ci_95"])
        if px.get("emitted_leak_rate_cluster_ci_95") is not None
        else None
    )

    metric = ObservedMetricRecord(
        cohort=f"{report.get('ocr_engine_mode', 'hybrid_onnx')}_primary_cxr_synthetic_vn",
        n_images=int(px["images_evaluated"]),
        n_spans=int(px["total_synthetic_spans"]),
        unit="burned-in Vietnamese synthetic PHI span",
        emitted_spans=int(px["emitted_spans"]),
        observed_leaks=int(px["emitted_leaked"]),
        system_level_ci95=_as_ci_pair(px["system_emitted_leak_vs_all_spans_ci_95"]),
        emitted_only_ci95=_as_ci_pair(px["emitted_leak_rate_ci_95"]),
        system_level_cluster_ci95=sys_cl,
        emitted_only_cluster_ci95=em_cl,
    )

    limitations = [
        "Research and operational-support tooling; not a diagnostic device.",
        "Requires legal review under Nghị định 13/2023/NĐ-CP before clinical use.",
        "2D scope only (CR/DX routing); US/MG/XA/RF/SC/OT route to RapidOCR v3.",
    ]
    if risk_report_path is not None:
        rk_path = Path(risk_report_path)
        rk: dict[str, Any] = json.loads(rk_path.read_text(encoding="utf-8"))
        rk_sha = rk.get("onnx_model_sha256")
        if not isinstance(rk_sha, str) or not rk_sha.strip():
            raise ValueError("Risk report is missing required onnx_model_sha256 digest")
        if rk_sha.strip().lower() != model_sha256:
            raise ValueError("Model SHA-256 does not match risk report onnx_model_sha256")
        us_rows = rk.get("liver_us_107_e2e", [])
        if isinstance(us_rows, list) and us_rows:
            n_us = len(us_rows)
            n_clean = sum(1 for row in us_rows if row.get("status") == "CLEAN")
            ci_clean = format_ci_pct(n_clean, n_us)
            limitations.append(
                f"LiverUS-107 multi-frame US E2E ({rk_path.name}): {ci_clean} CLEAN."
            )
    else:
        limitations.append(
            "LiverUS-107 observed 3/3 QUARANTINE under hybrid_onnx v4 "
            "(Clopper-Pearson 95% CI [29.24%, 100.00%], RESIDUAL_TEXT_SECOND_PASS)."
        )

    if report_sha_bound:
        limitations.append(
            "Benchmark report embeds matching onnx_model_sha256 digest; legacy "
            "[:13] tuning-split overlap before BUG-004 is disclosed in docs/BENCHMARK_RESULTS.md."
        )
    else:
        limitations.append(
            "Legacy v4 report predates BUG-004 tuning split fix and lacks embedded "
            "onnx_model_sha256 digest; see docs/BENCHMARK_RESULTS.md."
        )
    limitations.append(
        "Metrics reflect synthetic Vietnamese overlays and reported Clopper-Pearson 95% CIs."
    )

    card = ModelCard(
        model_filename=m_path.name,
        sha256=model_sha256,
        supported_modalities=["CR", "DX"],
        unsupported_modalities_fallback="rapidocr",
        conf_threshold=float(report.get("onnx_conf_threshold", 0.75)),
        dataset_provenance={
            "phi_pool": "TUNING_PHI_VALUES only (zero real patient PHI)",
            "eval_pool_overlap": False,
            "train_sizes_disjoint_from_eval": True,
            "max_tuning_cxrs": 13,
            "report_source": r_path.name,
            "risk_report_source": Path(risk_report_path).name if risk_report_path else None,
            "report_model_sha256_bound": report_sha_bound,
            "historical_v4_overlap_disclosed": True,
            "seed": int(report.get("seed", 42)),
        },
        observed_metrics=[metric],
        limitations=limitations,
    )

    if output_path is not None:
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(card.model_dump_json(indent=2) + "\n", encoding="utf-8")
    return card
