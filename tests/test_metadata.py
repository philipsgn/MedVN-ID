"""Unit tests for Stage 1 metadata whitelist engine (synthetic data only)."""

from __future__ import annotations

from pathlib import Path

from pydicom.dataelem import DataElement
from pydicom.dataset import Dataset, FileMetaDataset
from pydicom.sequence import Sequence
from pydicom.tag import Tag
from pydicom.uid import UID, ExplicitVRLittleEndian

from meddeid_vn.config import ProfileConfig, load_profile
from meddeid_vn.metadata import filter_metadata
from meddeid_vn.models import QuarantineReason

PROFILE_PATH = Path("profiles/vn_strict_v1.yaml")


def _make_dirty_synthetic_dataset() -> Dataset:
    meta = FileMetaDataset()
    meta.MediaStorageSOPClassUID = UID("1.2.840.10008.5.1.4.1.1.1")
    meta.MediaStorageSOPInstanceUID = UID("1.2.826.0.1.3680043.8.498.20001")
    meta.TransferSyntaxUID = ExplicitVRLittleEndian
    meta.SourceApplicationEntityTitle = "HOSPITAL_PACS_AE"
    meta.PrivateInformation = b"SYNTH_PRIVATE_META"

    ds = Dataset()
    ds.file_meta = meta
    ds.Modality = "CR"
    ds.SOPClassUID = UID("1.2.840.10008.5.1.4.1.1.1")
    ds.SOPInstanceUID = UID("1.2.826.0.1.3680043.8.498.20001")
    ds.StudyInstanceUID = UID("1.2.826.0.1.3680043.8.498.20002")
    ds.SeriesInstanceUID = UID("1.2.826.0.1.3680043.8.498.20003")
    ds.Rows = 4
    ds.Columns = 4
    ds.BitsAllocated = 8
    ds.BitsStored = 8
    ds.HighBit = 7
    ds.PixelRepresentation = 0
    ds.PhotometricInterpretation = "MONOCHROME2"
    ds.SamplesPerPixel = 1
    ds.PixelData = bytes(16)

    # High-risk PHI / non-whitelisted classes
    ds.PatientName = "NGUYEN VAN SYNTHETIC"
    ds.PatientID = "SYNTH-PAT-999"
    ds.StudyDescription = "Chest X-ray synthetic note"
    ds.ImageComments = "SYNTHETIC COMMENT WITH ID 000000000000"
    ds.InstitutionName = "Synthetic Clinic"
    ds.ReferringPhysicianName = "DR SYNTHETIC"
    ds.add_new(Tag(0x0011, 0x0010), "LO", "SYNTH_CREATOR")
    ds.add_new(Tag(0x0011, 0x1010), "LO", "SYNTH_PRIVATE_VALUE")
    ds.add_new(Tag(0x6000, 0x3000), "OB", b"\x00\x01")
    ds.add_new(Tag(0x5000, 0x3000), "OB", b"\x02\x03")

    icon_item = Dataset()
    icon_item.Rows = 2
    icon_item.Columns = 2
    icon_item.PixelData = b"\x00\x00\x00\x00"
    ds.IconImageSequence = Sequence([icon_item])
    return ds


def test_whitelist_drops_private_overlay_curve_icon_and_free_text() -> None:
    profile = load_profile(PROFILE_PATH)
    ds = _make_dirty_synthetic_dataset()

    out, report = filter_metadata(ds, profile)

    assert "PatientName" not in out
    assert "StudyDescription" not in out
    assert "ImageComments" not in out
    assert "InstitutionName" not in out
    assert "ReferringPhysicianName" not in out
    assert Tag(0x0011, 0x0010) not in out
    assert Tag(0x0011, 0x1010) not in out
    assert Tag(0x6000, 0x3000) not in out
    assert Tag(0x5000, 0x3000) not in out
    assert Tag(0x0088, 0x0200) not in out

    # Whitelisted acquisition tags and PixelData must survive
    assert out.Modality == "CR"
    assert out.Rows == 4
    assert out.Columns == 4
    assert out.PixelData == bytes(16)

    # Counts recorded without leaking raw PHI strings
    assert report.dropped_private >= 2
    assert report.dropped_overlay >= 1
    assert report.dropped_curve >= 1
    assert report.dropped_icon >= 1
    assert report.dropped_free_text >= 4
    report_json = report.model_dump_json()
    assert "NGUYEN VAN SYNTHETIC" not in report_json
    assert "SYNTH_PRIVATE_VALUE" not in report_json


def test_recursive_sequence_whitelisting_preserves_us_roi_and_drops_nested_phi() -> None:
    profile = load_profile(PROFILE_PATH)
    ds = _make_dirty_synthetic_dataset()
    region = Dataset()
    region.RegionSpatialFormat = 1
    region.RegionDataType = 1
    region.RegionFlags = 0
    region.RegionLocationMinX0 = 10
    region.RegionLocationMinY0 = 20
    region.RegionLocationMaxX1 = 100
    region.RegionLocationMaxY1 = 120
    region.PatientName = "NESTED SYNTHETIC PHI"
    region.add_new(Tag(0x0013, 0x1010), "LO", "NESTED_PRIVATE")
    ds.SequenceOfUltrasoundRegions = Sequence([region])

    out, report = filter_metadata(ds, profile)

    assert "SequenceOfUltrasoundRegions" in out
    out_region = out.SequenceOfUltrasoundRegions[0]
    assert out_region.RegionLocationMinX0 == 10
    assert out_region.RegionLocationMinY0 == 20
    assert out_region.RegionLocationMaxX1 == 100
    assert out_region.RegionLocationMaxY1 == 120
    assert "PatientName" not in out_region
    assert Tag(0x0013, 0x1010) not in out_region
    assert report.dropped_private >= 3


def test_file_meta_scrubs_source_ae_title() -> None:
    profile = load_profile(PROFILE_PATH)
    ds = _make_dirty_synthetic_dataset()

    out, report = filter_metadata(ds, profile)

    assert "SourceApplicationEntityTitle" not in out.file_meta
    assert "PrivateInformation" not in out.file_meta
    assert str(out.file_meta.TransferSyntaxUID) == str(ExplicitVRLittleEndian)
    assert str(out.file_meta.MediaStorageSOPClassUID) == "1.2.840.10008.5.1.4.1.1.1"
    assert report.file_meta_scrubbed >= 2


def test_deidentification_markers_set() -> None:
    profile = load_profile(PROFILE_PATH)
    ds = _make_dirty_synthetic_dataset()

    out, _ = filter_metadata(ds, profile)

    assert str(out.PatientIdentityRemoved) == "YES"
    assert str(out.DeidentificationMethod) == "MedDeID-VN profile=vn_strict_v1@1.0.0"
    assert out[Tag(0x0012, 0x0062)].value == "YES"
    assert out[Tag(0x0012, 0x0063)].value == "MedDeID-VN profile=vn_strict_v1@1.0.0"


def test_review_required_tag_triggers_quarantine_reason() -> None:
    base = load_profile(PROFILE_PATH).model_dump()
    base["review_required_tags"] = ["OtherPatientIDs"]
    profile = ProfileConfig.model_validate(base)

    ds = _make_dirty_synthetic_dataset()
    ds.add(DataElement(Tag(0x0010, 0x1000), "LO", "SYNTH_OTHER_ID"))

    out, report = filter_metadata(ds, profile)

    assert Tag(0x0010, 0x1000) not in out
    assert QuarantineReason.UNKNOWN_TAG_REVIEW in report.quarantine_reasons
