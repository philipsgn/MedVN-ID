---
trigger: always_on
description: Requires documentation, checklist, changelog, and bug-log updates after every code, config, or bug fix change.
---

# Rule 03: Mandatory Doc-Sync After Changes

A task is **NOT done** until code, tests, and documentation agree.

## Required Sync Matrix

| Change Type | Files That MUST Be Updated |
| --- | --- |
| New feature / deliverable | Impacted `docs/*.md` spec + `docs/CHECKLIST.md` + `CHANGELOG.md` (`[Unreleased]`) |
| Bug fix | Regression test + `docs/BUG_LOG.md` + `CHANGELOG.md` (`Fixed`) + any impacted `docs/*.md` spec |
| Architecture / trade-off change | `docs/ARCHITECTURE_AND_PIPELINE.md` (if flow changes) + new ADR in `docs/DECISIONS.md` + `CHANGELOG.md` |
| Profile / tag / crypto change | `docs/DICOM_PROFILE_AND_CRYPTO.md` + profile version note + `CHANGELOG.md` |
| Benchmark / metric change | `docs/BENCHMARK_PROTOCOL.md` (with CI, sample size, unit) + `README.md` if headline numbers change |
| Governance / rule / workflow edit | `AGENTS.md` (index if paths changed) + `CHANGELOG.md` |

## Quality Gates Before Closing Any Task

1. Verify every changed or added `.md` file is **< 8,192 bytes (8 KB)** so `context-mode` readers never truncate it. If a file approaches 8 KB, split it cleanly and update links in `README.md`, `AGENTS.md`, and `docs/CHECKLIST.md`.
2. Verify all relative Markdown links resolve.
3. Verify no secrets, PHI, or banned hype claims were introduced.
4. Report in your final summary which docs were synced (or explicitly justify why no spec doc changed).
