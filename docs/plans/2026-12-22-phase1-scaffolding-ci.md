# Phase 1 Implementation Plan: Package Scaffolding, Profile & CI

## Goal
Scaffold the reproducible Python 3.12 foundation of **MedDeID-VN** (`pyproject.toml`, `.python-version`, `.env.example`, `profiles/vn_strict_v1.yaml`, typed core package `src/meddeid_vn/`, foundation unit tests, and `.github/workflows/ci.yml`) following `AGENTS.md` and `workflow 01` → `02`.

## Specs Consulted
- `AGENTS.md` (hard invariants, VR bounds, Read-First Gate, Balanced `codex-verify` trigger)
- `docs/CHECKLIST.md` (Section C deliverables)
- `docs/ARCHITECTURE_AND_PIPELINE.md` (Stages 1–6 fail-closed contracts & Top-5 failure guards)
- `docs/DICOM_PROFILE_AND_CRYPTO.md` (whitelist-only profile, markers, VR/length bounds, date-shift, UID `2.25.<dec>`)
- `docs/DATA_AND_COMPLIANCE.md` (mandatory disclaimer banner, zero-PHI audit policy)

## Files to Create
- `.python-version` — pinned to `3.12`
- `pyproject.toml` — `hatchling` package config, optional dependency groups (`dev`, `codecs`, `ocr`, `service`, `benchmarks`), `pytest`, `ruff`, `mypy --strict`
- `.env.example` — safe placeholder env vars only (no real secrets)
- `profiles/vn_strict_v1.yaml` — versioned whitelist-only de-identification profile (`vn_strict_v1@1.0.0`)
- `src/meddeid_vn/__init__.py` — package version export
- `src/meddeid_vn/config.py` — VR length constants, `DEFAULT_SEED`, `DISCLAIMER_BANNER`, `ProfileConfig`, `load_profile`
- `src/meddeid_vn/models.py` — `PipelineStatus`, `QuarantineReason`, `AuditRecord` (forbids extra/PHI fields), `PipelineResult` (fail-closed validator)
- `src/meddeid_vn/cli.py` — `meddeid-vn` CLI entrypoint (`--version`, `check-profile <path>`)
- `tests/test_foundation.py` — synthetic unit tests covering profile validation, VR bounds, PHI-free audit schema, fail-closed `PipelineResult`, and CLI
- `.github/workflows/ci.yml` — `uv` + Python 3.12 CI (`ruff`, `mypy`, `pytest`, `< 8 KB` doc gate)

## Verification & Gates
- `uv sync --python 3.12 --extra dev`
- `uv run pytest -v`, `uv run ruff check .`, `uv run mypy src tests`
- Read-only `codex review --uncommitted` (Balanced trigger, max 2 fix/re-verify loops)
- `< 8,192` bytes, link, and anti-hype audit across all `.md` files

## Doc-Sync List
- `docs/CHECKLIST.md` (tick `pyproject.toml`/`.env.example`, `profiles/`, `.github/workflows/ci.yml`)
- `CHANGELOG.md` (`[Unreleased] -> Added`)
