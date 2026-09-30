# TJS-1038 independent exact-commit QA: restore verifier fix

## Blocked on TJ

None.

## Verdict

**The two TJS-1032 verifier gaps are fixed for the tested receipts.** The exact
`e4eee48` candidate rejects a rehashed false monerod hash and a rehashed
divergent confirmed tip with the named assertions below. Both original restore
bundles pass, as do all six writer commands. This is a bounded receipt-verifier
PASS with a residual authenticity limit: a self-consistent false confirmed tip
still passes. The verifier reconciles claims; it does not prove the recorded
chain tip or inspect executed binary bytes. This is agent-reviewed evidence,
not an external audit or a security, performance, mainnet, or release verdict.

## Exact candidate and provenance

| Item | Exact SHA-1 or SHA-256 |
| --- | --- |
| Original restore candidate | `9057e7bc220b5b690e978b69f3dcb583402807ce` |
| TJS-1032 evidence base | `40be047b6ed89745c94d22b3a36537b138bc91ee` |
| TJS-1032 QA parent | `bb7176dfbe2fd030e76682124c091269613b4e5e` |
| Candidate under test | `e4eee48e9f56281b8f2c19b6f7847349b45f6db3` |
| TJS-1010 bundle manifest | `24b4ecdb2bac9f4b4114e1745632ce1dcb89217c917684c7a735b618a8f1ac2a` |
| TJS-1032 restore bundle manifest | `21ecbfb2b8c043e59dfba7af5daf8f2c1820f6c41d21bd25554ac5eafc111f10` |

`git diff --stat 40be047 e4eee48 -- vanguard/` reports only
`verify-daemon-restore.py`, `test-daemon-restore-refusals.py`, and
`test-daemon-p2p-refusals.py`. `git diff --name-status bb7176d e4eee48`
additionally reports only the writer's research note. No scenario runner or
P2P verifier changed, so the assigned no-rebuild/no-rerun condition holds.
The QA was run in a separate worktree cut from `e4eee48`; no writer file was
edited.

`vanguard/verify-daemon-restore.py:12-17` stores fixed expected SHA-256 and
byte sizes in versioned code outside `research/evidence/`. At lines 64-66, the
receipt's binary object must equal these literals. `ROOT` comes from the
verifier's own path; no bundle field, manifest, environment variable, or CLI
option supplies or overrides the expected binary pins. The values equal the
independent TJS-1032 rebuild recorded in
`research/vanguard-daemon-restore-tjs1032-2026-09-30.md:59-60` and
`research/evidence/vanguard-daemon-restore-tjs1032-2026-09-30/comparison.json`:

| Binary | SHA-256 | Bytes |
| --- | --- | ---: |
| monerod | `5ba64f2e04e21550575b396b250bcebba01471c4246d74d88e679f06cee86509` | 29,872,608 |
| monero-wallet-rpc | `cf2ea70c353c5124e86f2bfac46da28fad2993af28636ab28ca7ea9db81678f2` | 33,545,392 |

These pins validate *receipt claims* against independently rebuilt output
hashes. The bundle has no executable to hash, and the verifier does not inspect
the bytes that actually ran. The prior fresh rebuild and four-run comparison
support the identity of these exact archived receipts; the verifier alone is
not a standalone execution-provenance check.

## Command ledger

All paths below are relative to the QA worktree at exact `e4eee48`. All
commands were network disabled and did not start the daemon scenario.

| Command | Exit and observation |
| --- | --- |
| `git diff --stat 40be047 e4eee48 -- vanguard/` | 0; only the three verifier/test files above |
| `sha256sum research/evidence/vanguard-daemon-restore-tjs1010-2026-09-29/MANIFEST.sha256 research/evidence/vanguard-daemon-restore-tjs1032-2026-09-30/bundle/MANIFEST.sha256` | 0; both expected hashes above |
| `sha256sum -c MANIFEST.sha256` in `research/evidence/vanguard-daemon-restore-tjs1010-2026-09-29` | 0; 33/33 files OK |
| `sha256sum -c MANIFEST.sha256` in `research/evidence/vanguard-daemon-restore-tjs1032-2026-09-30/bundle` | 0; 33/33 files OK |
| `python3 -B vanguard/verify-daemon-restore.py research/evidence/vanguard-daemon-restore-tjs1010-2026-09-29` | 0; `PASS_DAEMON_RESTORE_RECEIPT_RECONCILIATION` |
| `python3 -B vanguard/verify-daemon-restore.py research/evidence/vanguard-daemon-restore-tjs1032-2026-09-30/bundle` | 0; same PASS |
| `python3 -B vanguard/test-daemon-restore-refusals.py research/evidence/vanguard-daemon-restore-tjs1010-2026-09-29` | 0; six expected refusals; `PASS_DAEMON_RESTORE_HASH_CONSISTENT_REFUSALS` |
| `python3 -B vanguard/test-daemon-restore-refusals.py research/evidence/vanguard-daemon-restore-tjs1032-2026-09-30/bundle` | 0; same six expected refusals and PASS |
| `python3 -B vanguard/test-daemon-p2p-refusals.py` | 0; missing-pool and unspent-key-image separately refused, then `PASS_DAEMON_P2P_HASH_CONSISTENT_REFUSAL` |
| `python3 -B vanguard/test-daemon-p2p-refusals.py research/evidence/vanguard-daemon-restore-tjs1032-2026-09-30/p2p-step0` | 0; same two separate refusals and PASS |

The six restore-test refusals, on **each** bundle, were `monerod-hash` →
`binary pin mismatch: monerod`, `wallet-rpc-hash` →
`binary pin mismatch: monero-wallet-rpc`, `confirmed-tip` and `pooled-tip` →
`cross-daemon tip divergence`, `final-tip` →
`final tip/confirmed snapshot mismatch`, and `confirmed-event-block` →
`final tip/confirmed event mismatch`. The two P2P refusal cases each reached
`key image chain-state transition` on both targets.

## Independent negative controls and tip binding

The original TJS-1032 `tamper.py` was rerun **from this worktree**, targeting
the TJS-1010 bundle with `PAPERCLIP_RUN_SCRATCH_DIR` set to the run scratch
directory and destination
`research/evidence/vanguard-daemon-restore-tjs1038-2026-09-30/tamper-results.json`.
The exact commands were:

```sh
PAPERCLIP_RUN_SCRATCH_DIR=<agent-scratch> python3 -B research/evidence/vanguard-daemon-restore-tjs1032-2026-09-30/tamper.py research/evidence/vanguard-daemon-restore-tjs1010-2026-09-29 research/evidence/vanguard-daemon-restore-tjs1038-2026-09-30/tamper-results.json
PAPERCLIP_RUN_SCRATCH_DIR=<agent-scratch> python3 -O -B research/evidence/vanguard-daemon-restore-tjs1032-2026-09-30/tamper.py research/evidence/vanguard-daemon-restore-tjs1010-2026-09-29 research/evidence/vanguard-daemon-restore-tjs1038-2026-09-30/tamper-results.json
```

The first command exited 1 at its old line-73 assertion, because that assertion
expected the two gap cases to pass. The second exited 0 and wrote the per-case
outcomes with the script's assertions disabled. Its final printed
`PASS_TJS1032_TAMPER_CONTROLS_AND_VERIFIER_GAPS` is stale and **not** the QA
verdict. The per-case verifier results are decisive:

| TJS-1032 case | Verifier exit | Exact assertion |
| --- | ---: | --- |
| receipt-rehashed | 1 | `AssertionError: exact-commit source mismatch: vanguard/daemon-restore.py` |
| bundle-file | 1 | `AssertionError: manifest mismatch: run1/public/result.json` |
| binary-hash-rehashed | 1 | `AssertionError: binary pin mismatch: monerod` |
| divergent-confirmed-tips-rehashed | 1 | `AssertionError: cross-daemon tip divergence` |

The added [QA mutation script](evidence/vanguard-daemon-restore-tjs1038-2026-09-30/qa-tamper.py)
and [results](evidence/vanguard-daemon-restore-tjs1038-2026-09-30/qa-tamper-results.json)
used the same TJS-1010 bundle. Exact command:
`PAPERCLIP_RUN_SCRATCH_DIR=<agent-scratch> python3 -B research/evidence/vanguard-daemon-restore-tjs1038-2026-09-30/qa-tamper.py research/evidence/vanguard-daemon-restore-tjs1010-2026-09-29 research/evidence/vanguard-daemon-restore-tjs1038-2026-09-30/qa-tamper-results.json`.
Exit 0; each mutated manifest passed `sha256sum -c MANIFEST.sha256`.

| QA mutation absent from writer's test | Mutated manifest SHA-256 | Verifier result |
| --- | --- | --- |
| Both confirmed daemon tips, `final_tip`, the confirmed event state, and event block changed to the same wrong hash | `1de73620c47a06c3672adc9c1bf3abc2486ac1ead053e6d5830b455a63d9e113` | Exit 0, `PASS_DAEMON_RESTORE_RECEIPT_RECONCILIATION` |
| Only the confirmed event state's two tips changed, leaving `final_tip` equal to the confirmed result snapshot and leaving event block intact | `3a89fba638941be95cfadbccc78b8cd97047da1e7c47a247ad05d4f8d69650c6` | Exit 1, `AssertionError: final tip/confirmed event mismatch` |

`verify-daemon-restore.py:101-105` therefore rejects a pooled-only divergence
and a `final_tip` inconsistent with the confirmed snapshot. Lines 126-129 reject
an event state tip or event block inconsistent with `final_tip`; line 147 also
compares the full confirmed event state to the result snapshot. Equal-but-wrong
confirmed tips pass when all the linked receipt fields are changed together.
**Residual gap:** lines 101-105 and 126-129 bind *internal claims*, but do not
anchor the tip hash to independently inspected daemon chain data. This does not
undo the two targeted fixes; it limits what a verifier PASS proves. If a future
gate needs independently authenticated chain-tip provenance, it needs an
external anchor or direct executable/chain-state observation.

The saved QA result files have SHA-256 values:
`tamper-results.json` `d30e1a94a421ba8099339ac5c465e915af05ecaadd99db9a6f0470af463a9407`;
`qa-tamper.py` `9ce0be69668d7feb5e6abe763f6962879fc245418a71c67cc6b8323dfcb8eb03`;
`qa-tamper-results.json` `a6f09579768e6e167e3ca26770479ecce1760c48bea8fc3279febb76ca30e256`.

## Remaining scope

No fresh scenario rerun or rebuild was required or performed. Performance under
load, fee paths, and mining payouts remain outside this verdict. No merge, push,
deployment, public network, mainnet, or release action was taken.
