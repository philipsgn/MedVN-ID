# Khối 2 (Part 1) Plan: Benchmark Engine, Real Baselines & Montgomery CXR

## Goal
Build the reproducible **MedDeID-VN** benchmark framework (`benchmarks/`), install real open-source baselines (`dicom-anonymizer`, `deid`, `scipy`, `pandas`), fetch `NLM-MontgomeryCXRSet` into gitignored `data/raw/cxr/`, and run an end-to-end smoke benchmark with Clopper-Pearson 95% CI, Anatomical False Redaction Rate, and CPU throughput logging.

## Modules
- `benchmarks/metrics.py` — exact Clopper-Pearson 95% CI (`scipy.stats.beta`), box recall (`>= 85%` coverage), Anatomical False Redaction Rate + central-lung overlap check.
- `benchmarks/synthetic_burnin.py` — seeded Vietnamese synthetic PHI generator with strictly disjoint `tuning` vs `eval` font/size/contrast/PHI pools (Pillow TTF diacritics rendering).
- `benchmarks/baselines.py` — real metadata runners (`no_op`, self-impl `ps315_basic`, real `dicom-anonymizer`, real `deid`, `meddeid_vn_full`, plus ablation `meddeid_vn_no_private_strip`).
- `benchmarks/fetch_datasets.py` — fetches `NLM-MontgomeryCXRSet.zip` (SHA-256 verified, provenance logged in `data/raw/DATASET_MANIFEST.json`).
- `benchmarks/run_benchmark.py` — outputs Markdown + JSON benchmark reports with Clopper-Pearson 95% CI, sample size, unit of analysis, and CPU hardware spec.

## Verification & Safety
- `tests/test_benchmarks.py` (TDD RED→GREEN)
- `uv run pytest -v`, `uv run ruff check .`, `uv run mypy src tests benchmarks`
- Zero real PHI, zero raw imaging in Git (`data/` ignored), zero unrun RSNA CTP claims
- `codex-verify` skipped per user instruction (Codex credits exhausted)
- Sync `docs/DATASET_CHECKLIST.md`, `docs/CHECKLIST.md`, and compact `CHANGELOG.md` (`< 8 KB`)
