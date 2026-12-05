# TJS-78 evidence pointer (for F1 reconciliation) — added 2026-09-18

Discovery aid only. This file copies **no** keys and alters **no** source receipts
or their manifests. It points reviewers at the TJS-78 artifacts that reconcile F1
of `research/adversarial-consensus-2026-09-18.md` §4 (slow-link 90 s stale tail =
harness cadence artifact, not a propagation regression). The two TJS-78 directories
carry their own self-verifying `MANIFEST.sha256`.

| Artifact | Path (repo-root relative) |
|---|---|
| Target-rate re-run summary (verdict: defer / no blocker) | `build/loaded-network-20260915/slow-accel1-20260917/summary.md`, `summary.json` |
| Matrix pins (driver/wrapper/harness/binary hashes) | `build/loaded-network-20260915/slow-accel1-20260917/matrix.json` |
| Per-cell receipts (6 cells) + manifest (140 entries) | `build/loaded-network-20260915/slow-accel1-20260917/` + `MANIFEST.sha256` |
| Per-slot cadence-artifact analysis + findings | `build/loaded-network-20260915/slow-accel1-perslot-20260917/{FINDINGS.md,analysis.json,analysis.md}` + `MANIFEST.sha256` (10 entries) |

Key numbers (from `summary.md` / `FINDINGS.md`): the three seeds that FAILED the
`stale_p_max > 0.01` bound at `accel=6` (s3/s4/s6) all PASS at `accel=1` target rate
on a quiescent host, with 90 s `stale_p_max` = **0.00511 / 0.00524 / 0.00507** (0/3
fail, zero hot slots); all 6 cells PASS; verdict **"defer (no blocker found)"**.
Original failing `accel=6` receipts under `build/loaded-network-20260915/matrix-01/`
are preserved unchanged. 90 s is **not** locked (FCMP unavailable, capacity not
normalized, native variable DAA not exercised).

Verification: from repo root, `sha256sum -c` of each TJS-78 `MANIFEST.sha256`
(run from within its directory) matches every readable entry; only root-owned
in-container key material (`*/fake/rpc_ssl.key`, `wallet.log`, `wallet/miner*`) is
excluded and is not analysis input. Lead independently rehashed 140 + 10 entries
with zero mismatches.
