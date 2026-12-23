# Khối 3 Plan: FastAPI (15m TTL), Streamlit 3 Views, C-STORE Listener & Docker

## Goal
Deliver the deployable **MedDeID-VN** service layer:
- `api/app.py` — FastAPI backend with strict in-memory 15-min (900s) auto-delete TTL, `/health`, `/deidentify`, `/cases/{id}/download`, `/quarantine`, `/quarantine/{id}/review`, `/benchmark/latest`, and `DISCLAIMER_BANNER`.
- `ui/app.py` — Streamlit 3-screen demo (**Compliance Diff Inspector**, **Benchmark Report**, **Quarantine Queue**) with prominent disclaimer banner and synthetic-only guard.
- `listener/cstore_server.py` — `pynetdicom` C-STORE handler enforcing Stages 1–6 fail-closed audit-before-emit and hashed filenames.
- `Dockerfile` & `docker-compose.yml` — single-command stack (`api`, `ui`, `postgres`, `redis`, `minio`, env-driven secrets only).

## Safety & Verification
- `tests/test_service_listener.py` (uses `importorskip` so CI `--extra dev` stays green while local runs execute FastAPI + `httpx` + `pynetdicom`).
- `uv run --no-sync pytest -v`, `uv run --no-sync ruff check .`, `uv run --no-sync mypy src tests benchmarks api listener`.
- Zero disk persistence of raw uploads in `api/`, zero hardcoded secrets, zero real PHI.
- `codex-verify` temporarily skipped per user instruction (credits exhausted).
- Sync `docs/CHECKLIST.md`, concise `CHANGELOG.md` (`< 8 KB`).
