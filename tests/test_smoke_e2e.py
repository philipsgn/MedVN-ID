"""Tests for the live Docker Compose E2E synthetic smoke verifier."""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.smoke_e2e_docker import run_smoke_checks

PROFILE_PATH = Path("profiles/vn_strict_v1.yaml")
TEST_KEY = "unit-test-synthetic-key-00000001"


def test_smoke_e2e_checks_pass_against_fastapi_app(monkeypatch: pytest.MonkeyPatch) -> None:
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    from fastapi.testclient import TestClient

    from api.app import create_app

    monkeypatch.setenv("MEDDEID_K_PROJECT", TEST_KEY)
    monkeypatch.setenv("MEDDEID_OCR_MODE", "rapidocr")
    monkeypatch.delenv("MEDDEID_ALLOW_NOOP_OCR", raising=False)
    monkeypatch.delenv("MEDDEID_ONNX_MODEL_PATH", raising=False)

    client = TestClient(create_app(profile_path=PROFILE_PATH, ttl_seconds=900))
    summary = run_smoke_checks(client, web_client=None)

    assert summary["ok"] is True
    assert summary["ocr_engine_mode"] == "rapidocr"
    assert summary["noop_blocked"] is True
    assert summary["synthetic_demo_status"] in {"CLEAN", "QUARANTINE"}
    assert summary["ct_quarantine_verified"] is True
    assert summary["review_allowlist_verified"] is True
    assert summary["web_proxy_checked"] is False
    smoke_src = Path("scripts/smoke_e2e_docker.py").read_text(encoding="utf-8")
    assert "assert " not in smoke_src
