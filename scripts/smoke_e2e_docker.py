"""End-to-end synthetic smoke verifier for the MedDeID-VN 6-container Docker Compose stack."""

from __future__ import annotations

import argparse
import io
import json
import sys
import time
from typing import Any

import httpx
import numpy as np
from pydicom import dcmread, dcmwrite
from pydicom.dataset import Dataset, FileMetaDataset
from pydicom.uid import UID, ExplicitVRLittleEndian

SYNTH_DEMO_PHI_TOKENS = ("TRẦN THỊ BÌNH", "001092012345", "DEMO_ONLY_PRIVATE_TAG")
_FORBIDDEN_DEMO_REASONS = {"PIXEL_DECODE_OR_OCR_ERROR", "MISSING_OR_INVALID_KEY"}


def _require(condition: bool, message: str) -> None:
    """Enforce smoke check invariant even when Python runs with -O."""
    if not condition:
        raise RuntimeError(message)


def _make_synthetic_ct_bytes() -> bytes:
    """Create a tiny in-memory synthetic 3D CT DICOM to verify Stage 5 quarantine."""
    meta = FileMetaDataset()
    meta.MediaStorageSOPClassUID = UID("1.2.840.10008.5.1.4.1.1.2")
    meta.MediaStorageSOPInstanceUID = UID("1.2.826.0.1.3680043.8.498.99901")
    meta.TransferSyntaxUID = ExplicitVRLittleEndian

    ds = Dataset()
    ds.file_meta = meta
    ds.Modality = "CT"
    ds.SOPClassUID = meta.MediaStorageSOPClassUID
    ds.SOPInstanceUID = meta.MediaStorageSOPInstanceUID
    ds.StudyInstanceUID = UID("1.2.826.0.1.3680043.8.498.99902")
    ds.SeriesInstanceUID = UID("1.2.826.0.1.3680043.8.498.99903")
    ds.PatientName = "SYNTH SMOKE CT"
    ds.PatientID = "SYNTH-SMOKE-001"
    ds.StudyDate = "20240901"
    ds.Rows = 16
    ds.Columns = 16
    ds.BitsAllocated = 8
    ds.BitsStored = 8
    ds.HighBit = 7
    ds.PixelRepresentation = 0
    ds.PhotometricInterpretation = "MONOCHROME2"
    ds.SamplesPerPixel = 1
    ds.PixelData = np.full((16, 16), 120, dtype=np.uint8).tobytes()

    buf = io.BytesIO()
    dcmwrite(buf, ds, enforce_file_format=True)
    return buf.getvalue()


def _wait_for_health(api_client: httpx.Client, timeout_s: float) -> dict[str, Any]:
    deadline = time.monotonic() + timeout_s
    last_err = ""
    while time.monotonic() < deadline:
        try:
            resp = api_client.get("/health")
            if resp.status_code == 200:
                return dict(resp.json())
            last_err = f"HTTP {resp.status_code}"
        except Exception as exc:
            last_err = type(exc).__name__
        time.sleep(0.5)
    raise RuntimeError(f"API /health did not become ready within {timeout_s:.1f}s ({last_err})")


def run_smoke_checks(
    api_client: httpx.Client,
    web_client: httpx.Client | None = None,
) -> dict[str, Any]:
    """Run deterministic PHI-free smoke checks against the FastAPI API and optional web proxy."""
    # Check 1: /health contract & disclaimer banner.
    health_resp = api_client.get("/health")
    _require(health_resp.status_code == 200, f"/health returned {health_resp.status_code}")
    health = health_resp.json()
    _require(health.get("status") == "ok", "Health status is not ok")
    _require(health.get("in_memory_only") is True, "API did not report in_memory_only=True")
    _require(
        "Nghị định 13/2023/NĐ-CP" in str(health.get("banner", "")),
        "Health banner missing Nghị định 13/2023/NĐ-CP notice",
    )
    _require(
        "ocr_engine_mode" not in health,
        "Public /health must not expose internal ocr_engine_mode",
    )

    # Check 2: client engine override stays blocked (HTTP 400) & /metrics hides engine mode.
    noop_resp = api_client.post("/demo/synthetic?ocr_mode=noop")
    _require(
        noop_resp.status_code == 400,
        f"Expected HTTP 400 for client ocr_mode override, got {noop_resp.status_code}",
    )
    metrics_resp = api_client.get("/metrics")
    _require(metrics_resp.status_code == 200, f"/metrics returned {metrics_resp.status_code}")
    _require(
        "by_ocr_mode" not in metrics_resp.json(),
        "Public /metrics must not expose internal by_ocr_mode",
    )

    # Check 3: synthetic Vietnamese demo runs cleanly without broken OCR or leaked PHI.
    demo_resp = api_client.post("/demo/synthetic")
    _require(demo_resp.status_code == 200, f"/demo/synthetic returned {demo_resp.status_code}")
    demo_body = demo_resp.json()
    demo_status = str(demo_body.get("status"))
    _require(
        demo_status in {"CLEAN", "QUARANTINE"},
        f"Unexpected synthetic demo status: {demo_status!r}",
    )
    demo_reasons = set(str(r) for r in demo_body.get("reasons", []))
    _require(
        not (demo_reasons & _FORBIDDEN_DEMO_REASONS),
        f"Synthetic demo failed with infrastructure/OCR error reasons: {sorted(demo_reasons)}",
    )
    for token in SYNTH_DEMO_PHI_TOKENS:
        _require(token not in demo_resp.text, "Synthetic PHI token leaked in API response")

    clean_dicom_verified = False
    if demo_status == "CLEAN":
        dl = api_client.get(f"/cases/{demo_body['hashed_case_id']}/download")
        _require(dl.status_code == 200 and len(dl.content) > 0, "Clean DICOM download failed")
        clean_ds = dcmread(io.BytesIO(dl.content))
        _require(
            str(clean_ds.get("PatientIdentityRemoved", "")).strip().upper() == "YES",
            "Clean DICOM missing PatientIdentityRemoved=YES",
        )
        _require(
            all(not elem.tag.is_private for elem in clean_ds.iterall()),
            "Clean DICOM retained private tags",
        )
        ds_text = str(clean_ds)
        for token in SYNTH_DEMO_PHI_TOKENS:
            _require(token not in ds_text, "Synthetic PHI token retained in clean DICOM")
        clean_dicom_verified = True

    # Check 4: 3D CT rejected to quarantine, free-text review blocked, allowlisted review works.
    ct_resp = api_client.post(
        "/deidentify",
        files={"file": ("synth_ct.dcm", _make_synthetic_ct_bytes(), "application/dicom")},
    )
    _require(ct_resp.status_code == 200, f"/deidentify CT returned {ct_resp.status_code}")
    ct_body = ct_resp.json()
    _require(ct_body.get("status") == "QUARANTINE", "3D CT was not quarantined")
    _require(
        "UNSUPPORTED_MODALITY" in ct_body.get("reasons", []),
        "3D CT quarantine missing UNSUPPORTED_MODALITY reason",
    )
    ct_case_id = str(ct_body["hashed_case_id"])
    _require(
        api_client.get(f"/cases/{ct_case_id}/download").status_code == 404,
        "Quarantined CT must not be downloadable",
    )

    bad_review = api_client.post(
        f"/quarantine/{ct_case_id}/review",
        json={"decision": "reject", "reason_code": "Patient Nguyen Van A"},
    )
    _require(
        bad_review.status_code == 422,
        f"Expected 422 for free-text review, got {bad_review.status_code}",
    )

    good_review = api_client.post(
        f"/quarantine/{ct_case_id}/review",
        json={"decision": "reject", "reason_code": "manual_reject_3d"},
    )
    _require(
        good_review.status_code == 200 and good_review.json().get("status") == "resolved",
        "Allowlisted quarantine review failed",
    )
    q_ids = {item["hashed_case_id"] for item in api_client.get("/quarantine").json()["items"]}
    _require(ct_case_id not in q_ids, "Resolved quarantine item still listed")

    # Check 5: optional Nginx SPA & /api reverse proxy.
    web_checked = False
    if web_client is not None:
        html_resp = web_client.get("/")
        _require(
            html_resp.status_code == 200 and "MedDeID-VN" in html_resp.text,
            "Web SPA root did not return expected MedDeID-VN HTML",
        )
        proxy_resp = web_client.get("/api/health")
        _require(
            proxy_resp.status_code == 200 and proxy_resp.json().get("status") == "ok",
            "Web /api/health proxy check failed",
        )
        web_checked = True

    return {
        "ok": True,
        "engine_hidden": True,
        "noop_blocked": True,
        "synthetic_demo_status": demo_status,
        "clean_dicom_verified": clean_dicom_verified,
        "ct_quarantine_verified": True,
        "review_allowlist_verified": True,
        "web_proxy_checked": web_checked,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Smoke-verify live MedDeID-VN Docker stack.")
    parser.add_argument("--api-url", default="http://localhost:8000")
    parser.add_argument("--web-url", default="http://localhost:5173")
    parser.add_argument("--skip-web", action="store_true")
    parser.add_argument("--timeout", type=float, default=30.0)
    args = parser.parse_args(argv)

    try:
        with httpx.Client(base_url=args.api_url.rstrip("/"), timeout=30.0) as api_client:
            _wait_for_health(api_client, args.timeout)
            if args.skip_web:
                summary = run_smoke_checks(api_client, web_client=None)
            else:
                with httpx.Client(base_url=args.web_url.rstrip("/"), timeout=15.0) as web_client:
                    summary = run_smoke_checks(api_client, web_client=web_client)
    except Exception as exc:
        print(json.dumps({"ok": False, "error": f"{type(exc).__name__}: {exc}"}))
        return 1

    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
