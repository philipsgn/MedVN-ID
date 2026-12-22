"""Foundation unit tests for MedDeID-VN configuration, models, and CLI."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from meddeid_vn.cli import main
from meddeid_vn.config import (
    MAX_ACCESSION_NUMBER_LEN,
    MAX_PATIENT_ID_LEN,
    MAX_UID_LEN,
    ProfileConfig,
    load_profile,
)
from meddeid_vn.models import AuditRecord, PipelineResult, PipelineStatus, QuarantineReason

PROFILE_PATH = Path("profiles/vn_strict_v1.yaml")


def test_load_default_profile_valid() -> None:
    profile = load_profile(PROFILE_PATH)
    assert profile.profile_id == "vn_strict_v1"
    assert profile.version == "1.0.0"
    assert profile.mode == "whitelist_only"
    assert profile.drop_classes.private_tags is True
    assert profile.drop_classes.overlay_60xx is True
    assert profile.drop_classes.curve_50xx is True
    assert profile.drop_classes.icon_image_0088_0200 is True
    assert profile.drop_classes.free_text_tags is True
    assert profile.drop_classes.dicom_sr_free_text is True
    assert profile.drop_classes.recurse_sequences is True
    assert profile.crypto.date_shift_min_days < profile.crypto.date_shift_max_days < 0
    assert profile.crypto.uid_root == "2.25"
    assert profile.quarantine.require_second_pass_ocr is True


def test_profile_rejects_invalid_date_shift_range() -> None:
    base = load_profile(PROFILE_PATH).model_dump()
    bad_equal = {
        **base,
        "crypto": {**base["crypto"], "date_shift_min_days": -10, "date_shift_max_days": -10},
    }
    with pytest.raises(ValidationError):
        ProfileConfig.model_validate(bad_equal)

    bad_positive = {
        **base,
        "crypto": {**base["crypto"], "date_shift_min_days": -10, "date_shift_max_days": 5},
    }
    with pytest.raises(ValidationError):
        ProfileConfig.model_validate(bad_positive)


def test_vr_length_bounds_match_dicom_spec() -> None:
    assert MAX_PATIENT_ID_LEN == 64
    assert MAX_ACCESSION_NUMBER_LEN == 16
    assert MAX_UID_LEN == 64


def test_audit_record_forbids_phi_fields() -> None:
    record = AuditRecord(
        action="metadata_filter",
        tag_category="private_tags",
        hashed_case_id="case_0123abcd",
        outcome=PipelineStatus.QUARANTINE,
        quarantine_reason=QuarantineReason.UNKNOWN_TAG_REVIEW,
        profile_version="vn_strict_v1@1.0.0",
    )
    assert record.outcome is PipelineStatus.QUARANTINE

    for forbidden_key in ("patient_name", "raw_patient_id", "k_project"):
        with pytest.raises(ValidationError):
            AuditRecord.model_validate({**record.model_dump(), forbidden_key: "synthetic-value"})


def test_pipeline_result_fail_closed_invariant() -> None:
    clean = PipelineResult(
        hashed_case_id="case_clean",
        profile_version="vn_strict_v1@1.0.0",
        status=PipelineStatus.CLEAN,
        reasons=[],
    )
    assert clean.status is PipelineStatus.CLEAN

    with pytest.raises(ValidationError):
        PipelineResult(
            hashed_case_id="case_bad_clean",
            profile_version="vn_strict_v1@1.0.0",
            status=PipelineStatus.CLEAN,
            reasons=[QuarantineReason.LOW_OCR_CONFIDENCE],
        )

    with pytest.raises(ValidationError):
        PipelineResult(
            hashed_case_id="case_bad_quarantine",
            profile_version="vn_strict_v1@1.0.0",
            status=PipelineStatus.QUARANTINE,
            reasons=[],
        )


def test_cli_version_and_check_profile() -> None:
    assert main(["--version"]) == 0
    assert main(["check-profile", str(PROFILE_PATH)]) == 0
    assert main(["check-profile", "profiles/does_not_exist.yaml"]) != 0
