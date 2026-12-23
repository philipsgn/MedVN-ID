"""Streamlit demo UI: Compliance Diff Inspector, Benchmark Report & Quarantine Queue."""

from __future__ import annotations

import io
import json
import os
from pathlib import Path
from typing import Any

import httpx
import streamlit as st
from pydicom import dcmread, dcmwrite
from pydicom.data import get_testdata_file

from meddeid_vn.config import DISCLAIMER_BANNER, load_profile
from meddeid_vn.crypto import InvalidProjectKeyError, load_project_key
from meddeid_vn.metadata import filter_metadata
from meddeid_vn.models import PipelineStatus
from meddeid_vn.pixel import RapidOcrAdapter
from meddeid_vn.quarantine import run_deid_pipeline

DEFAULT_API_URL = os.environ.get("MEDDEID_API_URL", "http://127.0.0.1:8000")
DEFAULT_PROFILE_PATH = Path(os.environ.get("MEDDEID_PROFILE", "profiles/vn_strict_v1.yaml"))
DEFAULT_BENCHMARK_JSON = Path("data/output/benchmarks/latest_report.json")


def _render_inspector_tab() -> None:
    st.subheader("Compliance Diff Inspector")
    st.caption("Upload a synthetic/redistributable 2D DICOM or inspect the bundled pydicom sample.")

    use_sample = st.checkbox("Use bundled pydicom US sample (examples_rgb_color.dcm)", value=True)
    uploaded = None if use_sample else st.file_uploader("Synthetic .dcm file", type=["dcm"])
    strict_full = st.checkbox("Strict full-image OCR scan", value=False)

    if st.button("Run Fail-Closed Pipeline", type="primary"):
        try:
            key = load_project_key()
            profile = load_profile(DEFAULT_PROFILE_PATH)
        except InvalidProjectKeyError as exc:
            st.error(f"Missing or invalid project key: {exc}")
            return

        if use_sample:
            sample_path = get_testdata_file("examples_rgb_color.dcm")
            if sample_path is None:
                st.error("Bundled sample unavailable.")
                return
            ds = dcmread(str(sample_path))
        elif uploaded is not None:
            ds = dcmread(io.BytesIO(uploaded.getvalue()))
        else:
            st.info("Select the bundled sample or upload a synthetic DICOM file.")
            return

        _, meta_report = filter_metadata(ds, profile)
        clean_ds, result, audits = run_deid_pipeline(
            ds,
            key,
            profile,
            RapidOcrAdapter(),
            strict_full_image=strict_full,
        )

        col1, col2 = st.columns(2)
        with col1:
            st.metric("Pipeline Status", result.status.value)
            st.write("Hashed Case ID:", f"`{result.hashed_case_id}`")
            st.write("Quarantine Reasons:", [r.value for r in result.reasons] or ["None"])
        with col2:
            st.json(meta_report.model_dump())

        if result.status is PipelineStatus.CLEAN and clean_ds is not None:
            buf = io.BytesIO()
            dcmwrite(buf, clean_ds, enforce_file_format=True)
            st.download_button(
                label=f"Download {result.hashed_case_id}.dcm",
                data=buf.getvalue(),
                file_name=f"{result.hashed_case_id}.dcm",
                mime="application/dicom",
            )
            st.image(clean_ds.pixel_array, caption="De-identified pixel preview (synthetic)")
        else:
            st.warning("Case quarantined — output file was NOT emitted (fail-closed).")

        st.write("PHI-Free Audit Trail:")
        st.json([a.model_dump() for a in audits])


def _render_benchmark_tab() -> None:
    st.subheader("Benchmark Report (Clopper-Pearson 95% CI)")
    st.caption("RSNA CTP is not claimed unless executed. Real baselines only.")
    if not DEFAULT_BENCHMARK_JSON.exists():
        st.info(
            "No benchmark JSON found yet. Run "
            "`uv run python -m benchmarks.run_benchmark --output-dir data/output/benchmarks`."
        )
        return
    report: dict[str, Any] = json.loads(DEFAULT_BENCHMARK_JSON.read_text(encoding="utf-8"))
    st.dataframe(report.get("metadata", []), use_container_width=True)
    st.json(report.get("pixel_smoke", {}))


def _render_quarantine_tab() -> None:
    st.subheader("Quarantine Queue (Synthetic Demo)")
    api_url = st.text_input("FastAPI Base URL", value=DEFAULT_API_URL)
    if st.button("Refresh Queue"):
        try:
            resp = httpx.get(f"{api_url}/quarantine", timeout=10.0)
            resp.raise_for_status()
            items = resp.json().get("items", [])
            if not items:
                st.success("No quarantined cases currently held in memory.")
                return
            for item in items:
                cid = item["hashed_case_id"]
                with st.expander(f"{cid} — {item.get('reasons', [])}"):
                    st.json(item)
                    if st.button("Reject Case", key=f"rej_{cid}"):
                        httpx.post(
                            f"{api_url}/quarantine/{cid}/review",
                            json={"decision": "reject", "reason_code": "ui_manual_reject"},
                            timeout=10.0,
                        )
                        st.info(f"Resolved {cid}")
        except Exception as exc:
            st.error(f"Could not reach API at {api_url}: {exc}")


def main() -> None:
    st.set_page_config(page_title="MedDeID-VN Demo", layout="wide")
    st.title("MedDeID-VN — Fail-Closed DICOM De-Identification")
    st.warning(DISCLAIMER_BANNER)
    tab1, tab2, tab3 = st.tabs(
        ["Compliance Diff Inspector", "Benchmark Report", "Quarantine Queue"]
    )
    with tab1:
        _render_inspector_tab()
    with tab2:
        _render_benchmark_tab()
    with tab3:
        _render_quarantine_tab()


if __name__ == "__main__":
    main()
