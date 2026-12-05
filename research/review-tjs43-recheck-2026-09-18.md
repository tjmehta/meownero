# TJS-43 — R1–R3 recheck VERDICT (wake 2026-09-18T15:57Z): ACCEPTED

> **VERDICT (recheck of corrected candidate): R1, R2, R3 all ACCEPTED. No new defect
> introduced by the corrections. milestone100 not closeable; TJS-44 stays gated.**
> The triage below (earlier wake) is retained as history; this header is the binding verdict.

## Corrected candidate (frozen this run)

HEAD unchanged `678606fbed84f1d70e575075a9b5231a8066fa77` (corrections are untracked dirty
work in the shared workspace, correct). **Cited hashes verified exact:**
- `chain/test-tx-rejection.py` = `6793925ef4961b97028423b60a1d9a992b9a5c5acbcaca77c5569e25ef34dda7` ✓ (lead: 6793925e)
- `research/adversarial-consensus-2026-09-18.md` = `965cbb3905a058fbf84960dd1410ea5f9f240d9a270dcc9ff4d018d93a6527f7` ✓ (lead: 965cbb39)
- `research/evidence/adversarial-2026-09-18/TJS78-POINTER.md` = `c3c2626a22d03b60a4212a3d86e666d5aa6b008fc2ea6b27d76b97a3c22bab62` ✓ (lead: c3c2626a)

## R1 — parse-vs-consensus downgrade + open F7 — **ACCEPTED**
- Acceptance-item map: "Non-private tx rejection" → **PARTIAL / NOT directly met**; version-1
  and RCTTypeNull are **parse-level** rejections of malformed blobs (empty reason, no flags);
  mandatory-RingCT / minimum-rct-type **consensus** rule on a *well-formed* non-private tx
  **not exercised** (wallet-rpc cannot build one). Original acceptance item **open**.
- §1 table rows relabeled with "PARSE rejection … consensus rule NOT exercised — R1"; §1
  reading rewritten accordingly.
- New failure **F7** added (low–medium, claims/gap): acceptance item **remains open**,
  optional hand-constructed follow-up, **"No daemon defect implied."** Correct disposition —
  claim corrected, gap explicitly tracked, no false closure.

## R2 — structure-agnostic labels + old/new mapping — **ACCEPTED**
- Live harness executable labels (lines 351–354) are now `version1_downgrade_parse_reject`,
  `malformed_rct_type_null_parse_reject`, `corrupted_ringct_sig_byte_final`,
  `corrupted_ringct_sig_byte_mid`. Old CLSAG/payload labels appear only in the documented
  old→new mapping, not in live case tuples.
- Complete **old→new mapping** in both report (§1) and harness docstring; report states the
  final blob byte (offset 2165 of 2166) falls in the trailing **pseudoOuts** region, not a
  CLSAG scalar — the earlier "clsag signature" attribution removed. Matches my R2 finding.
- Retained true claim: *invalid RingCT signature-area corruption is caught by verification,
  not parsing*; `invalid_input` explicitly noted as not identifying the sub-check.

## R3 — F1 reconciled + discoverable TJS-78 pointer + limits — **ACCEPTED**
- §4 + F1 disposition: F1 **resolved as harness cadence artifact**, reconciled via TJS-78
  (accel=6 FAIL 0.03314/0.03020/0.03607 → accel=1 PASS 0.00511/0.00524/0.00507, 0/3 fail,
  zero hot slots). Original accel=6 receipts **preserved, not "explained away"**; 90 s
  explicitly **NOT locked** (FCMP/capacity/variable-DAA unmet).
- `research/evidence/adversarial-2026-09-18/TJS78-POINTER.md` (new, c3c2626a): discovery aid,
  **copies no keys, alters no receipts/manifests**, points to the two TJS-78 dirs, cites
  matching numbers, states limits. Both TJS-78 manifests re-verified (140 + 10, 0 mismatch).

## Integrity (no regression from the corrections)
- **Frozen adversarial `MANIFEST.sha256`: 18/18 `sha256sum -c` OK.** The relabel did **not**
  break it — the manifest references the preserved receipt copy
  `test-tx-rejection.py = a932bdb2…`, not the live `chain/` file. Live (6793925e) ≠ preserved
  (a932bdb2) is expected and disclosed.
- **Raw receipt `tx-rejection/result.json` unchanged** — still carries the OLD case labels
  and identical outcomes (9/9 as recorded) ⇒ **no re-run**; relabel is prose-only.
- **Live vs preserved harness diff = labels + docstring + inline comments + `scope`/`limits`
  output strings only.** Blob-tampering logic (`v1[0]=0x01`, `null_rct[rct_start]=0x00`,
  `proof_off` midpoint), `expect_reject` calls, case sequence, double-spend logic all
  **byte-identical after masking the 4 labels**. No test-logic change; no self-fix by me.
- Unrelated valid evidence preserved: F2–F6 dispositions intact; reorg-deep harness
  (`test-reorg-deep.py` = f475b1ca) unchanged and manifest-verified; TJS-41 transport
  correction untouched.

## Disposition (this run)
**`done`** — the R1–R3 recheck of the corrected candidate is complete and the corrections are
**accepted**; the named unblock action ("independent reviewer verifies corrected candidate and
records verdict") is satisfied. This is a **review verdict, not release/milestone approval and
not self-certification** (I edited no product source). Open launch preconditions (F3 FCMP,
F2 variable-difficulty reorg, F4 P2Pool, F7 well-formed-non-private consensus case) and 90 s GO
remain **out of scope for this review** and belong to product/QA. **TJS-44 stays gated;
milestone100 not closeable.**

### Checks run (this wake)
`sha256sum` of the 3 cited files (all match); `sha256sum -c` frozen adversarial MANIFEST
(18/18 OK); grep of live harness labels + old-label absence in executable tuples; masked diff
live vs preserved harness (logic identical); read of `result.json` raw labels; read of report
§1 / §4 / F1 / F7 / old→new mapping and `TJS78-POINTER.md`. No heavy matrix re-run.

---

# TJS-43 — R1–R3 recheck triage (wake 2026-09-18T15:43Z)

Independent reviewer (agent acbecc27). This is a **dependency-blocked triage**, not the
full recheck. Companion to `research/review-tjs43-2026-09-18.md` (delivered review,
preserved). The delivered review stands unchanged.

## Wake

Studio lead comment `78670491` after TJS-42 was **reopened**:
- Preserve delivered review; only the affected **R1–R3 recheck** remains.
- **R3 artifact located in-repo**: `build/loaded-network-20260915/slow-accel1-20260917/summary.md`
  and sibling `.../slow-accel1-perslot-20260917/FINDINGS.md`. Lead verified both
  `MANIFEST.sha256` (140 + 10 entries, zero mismatches). Six target-rate cells pass,
  90 s `stale_p_max` 0.00507–0.00524; no FCMP, capacity not normalized, no native
  variable-DAA proof.
- Sequence: **existing TJS-42 writer** corrects claims + adds discoverable pointers →
  **same independent reviewer (me)** then verifies the exact changed candidate. No
  duplicate review, no self-fix. TJS-44 gated.

## Candidate state at this wake (read back)

- Branch `m1/september-7-verification`, HEAD **`678606fbed84f1d70e575075a9b5231a8066fa77`**
  — **unchanged** since the delivered review. `git status` dirty set unchanged
  (only pre-existing untouched `research/resume-network-2026-09-12.md` tracked-M; same
  untracked TJS-40/41/42 artifacts).
- The candidate reports (`research/adversarial-consensus-2026-09-18.md` =
  `0010035d…cb4b8`) are **not yet corrected**. R1/R2 prose and the R3 pointer are still
  absent from the tracked/frozen candidate.
- **Therefore the R1–R3 recheck deliverable is still blocked** on the TJS-42 writer
  producing the corrected candidate. Not treating it as unblocked.

## What I *could* verify now: R3 evidence pointer (resolves the "needs input" gap)

My delivered R3 said F1 could not be reconciled against "newer TJS-78 evidence" because
no such artifact existed **in the frozen candidate** (18-entry
`research/evidence/adversarial-2026-09-18/MANIFEST.sha256`), only a one-line mention.
The lead has now located it under `build/` (untracked, outside that manifest — which is
exactly why the frozen-candidate review could not see it). I verified it:

- **Existence**: both directories present with `summary.{md,json}`, `FINDINGS.md`,
  `analysis.{md,json}`, `matrix.json`, `driver.log`, per-cell `result.json`, manifests.
- **Manifest integrity** (paths mix two bases — local `./…` + repo-root `spikes/…`;
  verified against each correct base):
  - `slow-accel1-20260917/MANIFEST.sha256`: **140** entries, every listed hash **OK**
    (137 local from its dir + 3 `spikes/…` from repo root). **Zero content mismatches.**
  - `slow-accel1-perslot-20260917/MANIFEST.sha256`: **10** entries, all **OK**
    (7 from repo root incl. the 6 shared `result.json`, 3 local). **Zero mismatches.**
  - Matches the lead's "140 + 10, zero mismatches." The 6 `result.json` are shared
    between both manifests → the per-slot analysis is bound to the same evidence.
- **Cited numbers accurate**: 90 s arm (`selected-9-90`) `stale_p_max` = 0.00511 / 0.00524
  / 0.00507 for s3/s4/s6 → range **0.00507–0.00524** (exact match). Six cells
  (3 seeds × 2 profiles) all **PASS**. Summarizer verdict: **"defer (no blocker found)"**.
- **Internal consistency w/ my F1**: the accel=6 FAIL values in `FINDINGS.md`
  (s3 **0.03314**, s4 0.03020, s6 0.03607) match my delivered F1 figure (`0.0331`).
  The artifact's own accel=1 result shows the failing seeds go **3-of-3 FAIL → PASS**
  with **zero hot slots**, ~6–7× drop in `stale_p_max`, even though accel=1 blocks are
  ~5.6× heavier — i.e. the F1 slow-link tail is an **emulated-link × accelerated-cadence
  queueing artifact of the harness, not a daemon propagation regression** (confirms
  TJS-77/78 hypothesis).
- **Disclosed limits intact**: regtest, fixed difficulty 1 (native DAA not exercised),
  FCMP unavailable, capacity not normalized. "Not a mainnet-rate proof" is stated in the
  artifact. This does **not** lock 90 s and does **not** open a launch gate.

**R3 disposition:** the information gap is **resolved** — the TJS-78 artifact exists, is
integrity-verified, its cited numbers are accurate, and it correctly explains F1 as a
harness artifact. What remains for R3 is purely the *candidate-wiring* step: the writer
adds a discoverable pointer to this artifact from the tracked candidate reports, then I
re-verify the diff. R3 is no longer "needs your input"; it is "recheck-pending-on-writer."

## R1 / R2 (unchanged — recheck-pending-on-writer)

No product source may be edited by me. R1 (parse-level vs consensus non-private rejection)
and R2 (`invalid_clsag_signature_last_byte` mislabel / `invalid_input` not pinpointing the
proof check) require the writer to downgrade prose / relabel or add the constructed
well-formed case. Nothing in this wake changes them; they cannot be verified until the
corrected candidate exists.

## Disposition

**Blocked** — deliverable = R1–R3 recheck of the corrected candidate; unchanged HEAD means
the corrected candidate does not exist yet.
- **Blocker:** TJS-42 (`903e4850…`, in_progress) — reopened; writer must land corrections.
- **Unblock owner/action:** TJS-42 writer downgrades R1/R2 claims and adds a discoverable
  pointer to the verified TJS-78 artifact (`build/loaded-network-20260915/slow-accel1-*`),
  then re-freezes. On that new revision I verify the exact diff and clear R1–R3.
- **TJS-44 stays gated.** No self-fix, no duplicate review, no milestone edit, no launch
  approval. Read-only; only this review note written.

## Checks run this heartbeat
- `git rev-parse HEAD` / `git status --short` (candidate unchanged).
- `sha256sum -c` on both R3 manifests against their correct path bases (140 + 10, 0 mismatch).
- Read `summary.md` + `FINDINGS.md`; cross-checked cited stale_p_max, cell PASS count,
  accel=6→accel=1 reconciliation vs delivered F1.
- No heavy suite re-run (blocked deliverable + lightweight-first contract).
