"""Unit tests for Stage 2 cryptographic longitudinal linkage (synthetic data only)."""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

import pytest
from pydicom.dataset import Dataset, FileMetaDataset
from pydicom.sequence import Sequence
from pydicom.uid import UID, ExplicitVRLittleEndian

from meddeid_vn.config import (
    MAX_ACCESSION_NUMBER_LEN,
    MAX_PATIENT_ID_LEN,
    MAX_UID_LEN,
    load_profile,
)
from meddeid_vn.crypto import (
    InvalidProjectKeyError,
    apply_crypto_linkage,
    derive_date_shift_days,
    load_project_key,
    pseudonymize_accession_number,
    pseudonymize_patient_id,
    remap_uid,
    shift_dicom_date,
)

TEST_KEY = b"0123456789abcdef0123456789abcdef"
OTHER_KEY = b"fedcba9876543210fedcba9876543210"
PROFILE_PATH = Path("profiles/vn_strict_v1.yaml")


def _make_synthetic_study() -> Dataset:
    meta = FileMetaDataset()
    meta.MediaStorageSOPClassUID = UID("1.2.840.10008.5.1.4.1.1.1")
    meta.MediaStorageSOPInstanceUID = UID("1.2.826.0.1.3680043.8.498.10003")
    meta.TransferSyntaxUID = ExplicitVRLittleEndian

    ds = Dataset()
    ds.file_meta = meta
    ds.PatientID = "SYNTH-PAT-001"
    ds.AccessionNumber = "SYNTH-ACC-0001"
    ds.StudyDate = "20240110"
    ds.SeriesDate = "20240110"
    ds.ContentDate = "20240125"
    ds.StudyInstanceUID = UID("1.2.826.0.1.3680043.8.498.10001")
    ds.SeriesInstanceUID = UID("1.2.826.0.1.3680043.8.498.10002")
    ds.SOPClassUID = UID("1.2.840.10008.5.1.4.1.1.1")
    ds.SOPInstanceUID = UID("1.2.826.0.1.3680043.8.498.10003")

    ref_item = Dataset()
    ref_item.ReferencedSOPClassUID = UID("1.2.840.10008.5.1.4.1.1.1")
    ref_item.ReferencedSOPInstanceUID = UID("1.2.826.0.1.3680043.8.498.10003")
    ds.ReferencedImageSequence = Sequence([ref_item])
    return ds


def test_load_project_key_rejects_missing_short_or_placeholder(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("MEDDEID_K_PROJECT", raising=False)
    with pytest.raises(InvalidProjectKeyError):
        load_project_key()

    short_secret = "too-short"
    monkeypatch.setenv("MEDDEID_K_PROJECT", short_secret)
    with pytest.raises(InvalidProjectKeyError) as short_exc:
        load_project_key()
    assert short_secret not in str(short_exc.value)

    placeholder = "replace-with-64-hex-chars-never-commit-real-key"
    monkeypatch.setenv("MEDDEID_K_PROJECT", placeholder)
    with pytest.raises(InvalidProjectKeyError) as placeholder_exc:
        load_project_key()
    assert placeholder not in str(placeholder_exc.value)


def test_hmac_patient_id_and_accession_vr_bounds() -> None:
    long_id = "SYNTH-" + ("X" * 200)
    pid1 = pseudonymize_patient_id(TEST_KEY, long_id)
    pid2 = pseudonymize_patient_id(TEST_KEY, long_id)
    pid_other = pseudonymize_patient_id(OTHER_KEY, long_id)

    assert pid1 == pid2
    assert pid1 != pid_other
    assert 0 < len(pid1) <= MAX_PATIENT_ID_LEN

    acc1 = pseudonymize_accession_number(TEST_KEY, long_id)
    acc2 = pseudonymize_accession_number(TEST_KEY, long_id)
    acc_other = pseudonymize_accession_number(OTHER_KEY, long_id)

    assert acc1 == acc2
    assert acc1 != acc_other
    assert 0 < len(acc1) <= MAX_ACCESSION_NUMBER_LEN


def test_consistent_date_shift_preserves_inter_visit_intervals() -> None:
    shift1 = derive_date_shift_days(TEST_KEY, "SYNTH-PAT-001", -365, -1)
    shift2 = derive_date_shift_days(TEST_KEY, "SYNTH-PAT-001", -365, -1)
    assert shift1 == shift2
    assert -365 <= shift1 <= -1

    d1 = shift_dicom_date("20240110", shift1)
    d2 = shift_dicom_date("20240125", shift1)
    delta = datetime.strptime(d2, "%Y%m%d") - datetime.strptime(d1, "%Y%m%d")
    assert delta.days == 15


def test_shift_dicom_date_rejects_malformed_input() -> None:
    with pytest.raises(ValueError):
        shift_dicom_date("2024-01-10", -10)
    with pytest.raises(ValueError):
        shift_dicom_date("not-a-date", -10)


def test_uid_remapping_format_length_and_hierarchy() -> None:
    uid_pattern = re.compile(r"^2\.25\.\d+$")
    mapped1 = remap_uid(TEST_KEY, "1.2.826.0.1.3680043.8.498.10001")
    mapped2 = remap_uid(TEST_KEY, "1.2.826.0.1.3680043.8.498.10001")
    assert mapped1 == mapped2
    assert uid_pattern.match(mapped1)
    assert len(mapped1) <= MAX_UID_LEN

    profile = load_profile(PROFILE_PATH)
    ds = _make_synthetic_study()
    out, report = apply_crypto_linkage(ds, TEST_KEY, profile)

    expected_sop = remap_uid(TEST_KEY, str(ds.SOPInstanceUID))
    assert str(out.SOPInstanceUID) == expected_sop
    assert str(out.file_meta.MediaStorageSOPInstanceUID) == expected_sop
    assert str(out.ReferencedImageSequence[0].ReferencedSOPInstanceUID) == expected_sop
    # SOPClassUID must remain untouched (identifies DICOM modality class, not patient).
    assert str(out.SOPClassUID) == str(ds.SOPClassUID)
    assert str(out.ReferencedImageSequence[0].ReferencedSOPClassUID) == str(ds.SOPClassUID)
    assert report.uids_remapped >= 4


def test_apply_crypto_linkage_does_not_mutate_input() -> None:
    profile = load_profile(PROFILE_PATH)
    ds = _make_synthetic_study()
    original_pid = str(ds.PatientID)
    original_acc = str(ds.AccessionNumber)
    original_date = str(ds.StudyDate)
    original_study_uid = str(ds.StudyInstanceUID)

    out, report = apply_crypto_linkage(ds, TEST_KEY, profile)

    assert str(ds.PatientID) == original_pid
    assert str(ds.AccessionNumber) == original_acc
    assert str(ds.StudyDate) == original_date
    assert str(ds.StudyInstanceUID) == original_study_uid

    assert str(out.PatientID) != original_pid
    assert len(str(out.PatientID)) <= MAX_PATIENT_ID_LEN
    assert str(out.AccessionNumber) != original_acc
    assert len(str(out.AccessionNumber)) <= MAX_ACCESSION_NUMBER_LEN
    assert str(out.StudyDate) != original_date
    assert report.hashed_case_id.startswith("case_")
    assert original_pid not in report.model_dump_json()
