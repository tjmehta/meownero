# Reconcile recovered network commits against the current tree — September 15, 2026

Read-only git reconciliation for TJS-13 (M2). Nothing was built, staged,
committed, switched, reset or cherry-picked. The only write is this note.
Agent-reviewed; not an external audit.

## Revision binding

| Item | Value |
|---|---|
| Checked-out branch | `m1/september-7-verification` |
| HEAD | `17bb881c2470add06129ac69aa72fae89a8d52b3` |
| `swarm/20260912-network` tip | `c1f8d05a4d5c841f6ecfe54a09a4cd2fca3750ed` |
| Merge base of the two | `39070e8` (Fix wallet fork validation and verify the local foundation checkpoint) |
| `main` | `e8881cf` (behind HEAD; not touched) |
| Worktree before/after | untracked only: `.codex/`, `.mcp.json`, `chain/test-authorities.sh.tmp.1647189.55b20b892d45`, plus this note |

`git cherry -v HEAD swarm/20260912-network` at this HEAD:

```
- 174b723  test(network): add bounded P2P benchmark and guarded clean-build provenance
- 1c0705b  Resume frozen clean15 build and stage selected network profiles
- 3659e7b  Verify and archive both complete historical clean15 build receipts
+ 5aeabb6  Add guarded incremental selected-profile build and native test runner
+ c1f8d05  Record recovered selected build failure and preserved provenance
```

Patch-id equivalents of the three `-` commits on HEAD (`git patch-id --stable`):
`174b723` = `924f367`, `1c0705b` = `15cd331`, `3659e7b` = `720c548`.

Method: for every path in `git diff-tree -r` of each `+` commit, compare the
commit's blob id with `HEAD:<path>`; "identical" means equal blob ids. Hashes
of the missing clean15 manifest were checked by recomputing SHA-256 over the
HEAD blobs it names.

## Commit `5aeabb6` — guarded incremental selected-profile build and native test runner

| Path | In commit | HEAD status | Comparison | Disposition |
|---|---|---|---|---|
| `research/evidence/clean15-2026-09-12/MANIFEST.sha256` | A | **missing** (never in HEAD lineage; `git log --all` shows only `5aeabb6`) | 32 entries; 31 of 31 hashable entries match the HEAD blobs they name (recomputed SHA-256); the 32nd names `collection.json`, also missing | Genuinely missing file, but its content is fully consistent with HEAD. Restore verbatim (patch below) or accept absence; nothing at HEAD references it |
| `research/evidence/clean15-2026-09-12/collection.json` | A | **missing** | Collector run-context receipt (UTC time, 512 MiB/no swap, 1 CPU, `--network none`, read-only inputs, `tracked_source_manifests_match: true`, `collector_sha256` `3af0eba8…`). That collector hash equals HEAD's `spikes/network-benchmark/clean15-provenance.py` | Genuinely missing; only the run-context record is unrecoverable from HEAD. Restore verbatim (patch below) or accept absence |
| `research/evidence/selected-network-2026-09-12/pipeline-tests.log` | A | present (`baddcea`) | identical | Superseded by HEAD |
| `research/evidence/selected-network-2026-09-12/runner-review.log` | A | present (`baddcea`) | identical | Superseded by HEAD |
| `research/evidence/selected-network-2026-09-12/shellcheck-initial.log` | A | present (`baddcea`) | identical | Superseded by HEAD |
| `research/evidence/selected-network-2026-09-12/shellcheck.log` | A | present (`baddcea`) | identical | Superseded by HEAD |
| `spikes/network-benchmark/README.md` | M | present (`05f60d4`, earlier `baddcea`) | HEAD is a later revision: +27/−7 vs commit. Every `5aeabb6` section survives; HEAD adds the recovery status line, `MEOW_PROFILE_SOURCE_ONLY` mode, DNS-phase split, `merge-native-results.py`, phase-exit files, and the link to `recovery-network-2026-09-13.md` | Superseded by HEAD (evolved, no content lost) |
| `spikes/network-benchmark/build-profile.sh` | A | present (`baddcea`) | HEAD is a later revision: +48/−13. Adds guard wrapper and `MEOW_JOBS` assertions, `finish_run` trap that writes `build.exit` on every exit, split offline/DNS containers with `offline.exit`/`dns.exit`, expected-test list, `merge-native-results.py`, `original_source` staging. All `5aeabb6` behaviour retained | Superseded by HEAD |
| `spikes/network-benchmark/stage-profile-build.py` | A | present (`baddcea`) | HEAD is a later revision: +30/−5. Adds `original_source()` source-only mode, gamma fixture overlay and lock, `unlink(missing_ok=True)`, `source_only` receipt fields | Superseded by HEAD |

## Commit `c1f8d05` — recovered selected build failure and preserved provenance

All 33 evidence files under `research/evidence/selected-network-failure-2026-09-12/`
are present at HEAD (introduced by `baddcea`) and byte-identical: `SHA256SUMS`,
`collect.py`, `driver.exit`, `driver.log`, `driver.pid`, `driver.sh`, `phase.txt`,
`summary.json`, and under `selected-9-90/`: `BUILDER_IMAGE_ID`, `build.exit`,
`cgroup-cpu.max`, `cgroup-memory.events`, `cgroup-memory.max`, `cgroup-memory.peak`,
`cgroup-memory.swap.max`, `cmake.log`, `consensus.log`, `consensus.xml`,
`container.cid`, `container.exit`, `difficulty.log`, `difficulty.xml`,
`fixture-source-lock.json`, `fixtures.patch`, `floor.log`, `floor.xml`,
`full-native.log`, `full-native.xml`, `issuance.patch`, `make.log`,
`profile-inputs.json`, `run.log`, `source.diff`. Disposition for all 33:
superseded by HEAD.

| Path | In commit | HEAD status | Comparison | Disposition |
|---|---|---|---|---|
| `research/resume-network-2026-09-12.md` | M (+70) | present, blob `19e1ef7` (from `15cd331`) | HEAD lacks the 70-line section "Recovered selected-build checkpoint — September 13, 2026 UTC" that `c1f8d05` inserted (blob `ff1493f`). No other change | **Narrative gap.** The raw evidence is tracked and identical, and `summary.json` carries the same facts (`FAIL_SELECTED_NATIVE_TESTS`, 1,237 run / 7 failures, the seven test names, `149160 vs 120960`). Lost at HEAD: the prose diagnosis (90-vs-120 conversion, 111,870 s recomputation, "not an approved fix" caveat), the cgroup reading (peak 3,563,675,648 bytes, no OOM), and any narrative link to the failure directory. `recovery-index-2026-09-13.md` summarises the gamma finding in two sentences; no tracked `.md` outside `research/evidence/` links `selected-network-failure-2026-09-12/`. Proposed patch below; TJ decides |

## Verdict

- HEAD supersedes `5aeabb6`: the four logs are identical and the three
  scripts/docs are later revisions that keep every `5aeabb6` behaviour and add
  the September 13 recovery changes. Cherry-picking `5aeabb6` would conflict on
  all three and regress them.
- HEAD contains all of `c1f8d05`'s evidence byte-for-byte. Cherry-picking it
  would only re-add the 70 narrative lines.
- Two real gaps, both file-level and both optional for build/test correctness:
  1. `clean15-2026-09-12/MANIFEST.sha256` and `collection.json` are absent. No
     script or document at HEAD reads them, so nothing is broken; their absence
     means the archived clean15 receipts lack the collector's own manifest and
     run-context record.
  2. The failed selected 9/90 run's narrative diagnosis is absent from the
     resume note, and no narrative document links its evidence directory.
- The recovery index's warning that the "active selected build" status was
  stale is resolved by HEAD's `recovery-network-2026-09-13.md` and `05f60d4`;
  nothing in the two swarm commits needs to reach HEAD for that.
- `swarm/20260912-network` can remain as an archive branch; no branch action
  is required.

## Proposed file-level patches (for TJ; not applied)

**Gap 1 — restore the two clean15 receipt files verbatim from `5aeabb6`.**
Equivalent to `git checkout 5aeabb6 -- research/evidence/clean15-2026-09-12/MANIFEST.sha256 research/evidence/clean15-2026-09-12/collection.json`.
Verification after restore: `cd research/evidence/clean15-2026-09-12 && sha256sum -c MANIFEST.sha256` must report 32 OK, and
`sha256sum ../../../spikes/network-benchmark/clean15-provenance.py` must print `3af0eba8c144362f597cdebe5925bbedf74b92dd92260207a6781632b3e7ca1d`.

`research/evidence/clean15-2026-09-12/collection.json` (SHA-256 `717ec7dbc3525a094dd02f5954630ede82297d6c069181155de0061cbd2a455c`):

```json
{
  "time_utc": "2026-09-13T01:04:57.126190+00:00",
  "memory_bytes": 536870912,
  "memory_swap_bytes": 536870912,
  "cpus": 1,
  "network": "none",
  "inputs_read_only": true,
  "git_optional_locks": false,
  "tracked_source_manifests_match": true,
  "collector_sha256": "3af0eba8c144362f597cdebe5925bbedf74b92dd92260207a6781632b3e7ca1d"
}
```

`research/evidence/clean15-2026-09-12/MANIFEST.sha256` (32 lines; obtain with
`git show 5aeabb6:research/evidence/clean15-2026-09-12/MANIFEST.sha256`; every
entry except `collection.json` was re-verified against HEAD in this note).

**Gap 2 — reinsert the failed-run narrative into the resume note.**
Exact patch: `git diff HEAD c1f8d05 -- research/resume-network-2026-09-12.md`
(70 insertions after line 10, zero deletions). Because the September 13 recovery
later fixed the DNS split and gamma fixture, prefix the reinserted section with
one sentence pointing to `recovery-network-2026-09-13.md` so a reader does not
mistake the September 12 failure for current status. Alternative smaller patch:
add one paragraph to `resume-network-2026-09-12.md` linking
`evidence/selected-network-failure-2026-09-12/summary.json` and the recovery
report. Either keeps the original failure preserved rather than silently dropped.

## Limits

Read-only comparison at one revision; blob equality and recomputed SHA-256 only.
No build, test, or reproduction was run, so this note does not change any
launch-gate disposition: runtime parity, funded wallet/fee/aggregate, loaded
intended-crypto P2P and independent-platform reproduction remain open.
