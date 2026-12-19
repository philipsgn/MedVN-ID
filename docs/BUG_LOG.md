# Bug Log & Doc-Sync Ledger

Every bug fix **must** follow `.agents/workflows/03-fix-bug-and-sync-docs.md`: add a regression test, fix the root cause, log an entry here, update `CHANGELOG.md`, and sync every affected spec in `docs/`.

> **Zero-PHI Reminder:** Never include real patient names, MRNs, CCCD, BHYT numbers, or raw DICOM images in bug descriptions or reproduction steps. Use synthetic identifiers only.

## Status Summary

| Bug ID | Date | Severity | Stage | Summary | Regression Test | Status |
| --- | --- | --- | --- | --- | --- | --- |
| — | — | — | — | No bugs logged yet (documentation phase) | — | — |

---

## Entry Template

Copy this block under **Detailed Entries** for every new bug fix:

```markdown
### BUG-NNN: <Short imperative summary>
- **Date:** YYYY-MM-DD
- **Severity:** Critical (PHI leak / fail-open) | High | Medium | Low
- **Pipeline Stage:** Ingest | Stage 1 Whitelist | Stage 2 Crypto | Stage 3 Pixel OCR | Stage 4 Validate | Stage 5 Quarantine | Stage 6 Audit/Emit | API/UI | Infra
- **Symptom:** What failed or leaked on synthetic repro input?
- **Root Cause:** Why did code and existing checks miss it?
- **Fix Summary:** What minimal change fixed the root cause? (Note if quarantine was tightened.)
- **Regression Test:** `tests/...::test_name`
- **Docs Synced:** List every updated file (`CHANGELOG.md`, `docs/...`, `docs/DECISIONS.md` if applicable).
```

---

## Detailed Entries

*(Initialized cleanly on 2026-12-19 — ready for implementation phase.)*
