Blocked on TJ: none.

Verdict: **accept** exact candidate `eb81b9296fe5d0eb8a077e9a415c84e590fadb07` for the bounded, local FCMP++/CARROT transaction construction and isolated core-admission slice. Required findings: **none**. This is an independent agent review of compiled and executed artifacts, not an external audit or release authorization. The accepted prerequisite boundary from [TJS-753](/TJS/issues/TJS-753) remains closed. [TJS-751](/TJS/issues/TJS-751) owns the later integration gates.

Changed: only reviewer-owned evidence and probes under `research/evidence/vanguard-transaction-tjs758-2026-09-26/` and the extracted candidate under `build/tjs758-candidate`. No shared implementation edits, branch switch, reset, commit, image modification or external push. `preservation-final.json` confirms the shared HEAD/status and accepted upstream registration were preserved. The runner temporarily registered its transaction test as designed, then restored the two accepted test registrations.

Verified: the exact archive, a deliberate fresh target build, two original replays, eight receipt-refusal controls, source review of actual wallet/core calls and two reviewer-derived adversarial replays. All completed successfully. The author's tests were independently executed and supplemented; acceptance does not rest on author receipts.

| Acceptance condition | Independent evidence |
| --- | --- |
| Exact reviewed bytes | `candidate.tar`, created with `git archive eb81b9296fe5d0eb8a077e9a415c84e590fadb07`; archive extraction has clean detached Git metadata using local object alternates. Diff against implementation `fb592a02ef7e0917532c1c915f8696b8af43f9dc` contains only 91 report/evidence files. |
| Fresh transaction target compilation | Removed only the executable and four objects under `build/vanguard/tests/vanguard_transaction` while holding the established lock. `fresh-target-removals.json` records former hashes. `fresh-reproduction/make.log` records compilation of transaction_tests.cpp, verify.cpp, chaingen.cpp and fcmp_pp.cpp, then linking. |
| Reused dependencies disclosed | Prepared upstream, Rust cache and existing libraries were reused. All 36 static-library hashes stayed unchanged. This is a fresh target compile on the same host/image, not a cold dependency build or independent-platform reproduction. |
| Actual wallet construction | Pinned upstream `tests/core_tests/fcmp_pp.cpp:409` calls `make_carrot_transaction_proposals_wallet2_transfer`; line 436 calls `finalize_all_fcmp_pp_proofs`. Wallet `tx_builder.cpp:1213` constructs membership proofs, and lines 1258-1273 verify SAL and input proofs. Output type assertions and successful core replay verify three CARROT outputs in each transaction. |
| Range/value checks | Core `tx_verification_utils.cpp:825` checks FCMP/range layout and invokes semantic verification. `ringct/rctSigs.cpp:1447-1457` compares output commitments plus fee with pseudo outputs. Reviewer logs distinguish fee/commitment sum-check failure from range-proof verification failure. |
| Trusted root and depth | Candidate reads `BlockchainDB::get_tree_root_at_blk_idx`. Independently inspected core `blockchain.cpp:93-120`, which checks reference eligibility, reads the DB root and checks claimed depth. `tx_verification_utils.cpp:432-483` builds proof-verification input from that root. Invalid upper/lower references and a serialized depth mismatch reach core and fail. |
| Parsed-invalid vs malformed | Both exact runs pass 53 named checks. Two malformed whole blobs fail parsing. Six mutations parse and fail core. Per-case logs in the reviewer runs independently record parser success, `accepted=0`, and `verification_failed=1` for all twelve parseable mutations. |
| State preservation | Exact tests check pool count, height and tip. Reviewer probes additionally check the DB root/depth, original input remains unspent, and each parsed rejected transaction is absent from the chain. These pass after every rejection. |
| Valid admission/confirmation | Positive controls remain valid after all probes. Original transaction enters the pool, is included in the next block, leaves the pool and marks its key image spent. Final chain height is 140. |
| Containment and preservation | Actual command receipts use network-disabled containers, pinned image, no pulls, 2 CPUs, 4 GiB memory/swap, one compiler process, 256 PIDs, disabled core dumps, bounded runtime and the shared heavy lock. Probe containers mount upstream read-only. All memory-limit/OOM counters are zero. |

Pins verified locally: upstream `e151643c5269c83bf24a83b2548e2493876026b2`, its five locked submodules, oxide `31c26d96eaadbba910ffe3613ad8b4cf9c598a93`, Cargo.lock SHA-256 `6a8e9217b94169e26a8f595cb528d72c19dc2f5484e903c57328c594d62f8239`, builder `sha256:10a15debf7142412a29cb4cd77fd1bdfa6081b24b94a867b3c19e62ec7061c3e`, Rust `1.93.0 (254b59607 2026-01-19)`, GCC `13.3.0` from Ubuntu `13.3.0-6ubuntu2~24.04.1`. `provenance-before.json` contains local image metadata and cached library hashes. Reviewed upstream call-path files are retained under `reviewed-upstream/`.

Reviewer probes are distinct derived source, not a claim that the original candidate contains these checks. `prepare-probes.py` creates `adversarial/probe.cpp` and `probe.patch`; `run-probes.py` compiles only that object, reuses the freshly compiled unchanged helper objects, and links the cached libraries. Each of its two fresh executions passes **123 checks**. Six added parseable mutations alter the proof input tuple, the first SAL byte, key image, pseudo-output commitment, output commitment and a pre-fork reference block. The SAL offset is the pinned `FCMP_PP_INPUT_TUPLE_SIZE_V1`, corroborated by `fcmp_pp_types.cpp:231-270`. Additional direct boundary checks reject a changed message, key image, pseudo output and altered root bytes, with a positive control afterward. The altered-root case proves rejection of those bytes; it does not establish rejection of every alternate valid root.

The tagged core log provides rejection-stage evidence. In `adversarial/run1/core.log`, lines 1771-1776 show parsing failures, 1788 shows the fee sum failure, 1796-1800 shows range failure, 1815/1823 shows high-reference/depth failure, 1837-1845 shows SAL mutation rejected through core input validation, 1846-1854 shows substituted key-image rejection, 1857/1865 shows commitment sum failures, and 1874 shows the pre-fork reference failure. These observations do not distinguish an internal FCMP proof decode failure from an algebraic failure where upstream reports only input-proof failure.

| Measured stage | Wall seconds | Cgroup peak bytes | Exit |
| --- | ---: | ---: | ---: |
| Fresh original target compile/link | 65.94 | 1,479,446,528 | 0 |
| Exact run 1 | 11.84 | 596,168,704 | 0 |
| Exact run 2 | 12.59 | 592,388,096 | 0 |
| Reviewer probe compile/link | 15.56 | 1,161,293,824 | 0 |
| Reviewer run 1 | 11.74 | 595,755,008 | 0 |
| Reviewer run 2 | 13.05 | 592,932,864 | 0 |

Each exact transaction is 5,433 bytes, with a 4,256-byte proof, one input, three outputs, reference block 138 and two DB tree layers. Generation took 7.58/8.52 seconds; core initialization/replay/cleanup took 3.82/3.66 seconds. These aggregate warm-host measurements are not throughput or isolated verification latency.

Commands, from the exact archive except the reviewer scripts:

```sh
python3 -B vanguard/run-transaction.py --src <repo>/build/vanguard-src --out <repo>/research/evidence/vanguard-transaction-tjs758-2026-09-26/fresh-reproduction
python3 -B vanguard/verify-transaction.py <repo>/research/evidence/vanguard-transaction-tjs758-2026-09-26/fresh-reproduction
python3 -B vanguard/test-transaction-refusals.py <repo>/research/evidence/vanguard-transaction-tjs758-2026-09-26/fresh-reproduction
python3 -B research/evidence/vanguard-transaction-tjs758-2026-09-26/prepare-probes.py
python3 -B research/evidence/vanguard-transaction-tjs758-2026-09-26/run-probes.py
```

For refusal tests, TMPDIR pointed to this Paperclip run's owned scratch directory. Raw Docker argv and measured exits are in each receipt. `verification.log` and `refusals.log` record successful reconciliation and all eight refusal cases. Both committed author evidence bundles were also reconciled, with results in `author-verifications.log`.

| Artifact | SHA-256 |
| --- | --- |
| Exact candidate archive | `2c4ac1208e3d8909625e4114c2a7dd8fa935a67152efbd9112a37ded10701044` |
| Fresh executable, 24,632,304 bytes | `d9ac913cc6fef87eec110f2cdae3d127c31a3246de13c35065088b42bad5abd2` |
| Fresh evidence manifest | `d9537525c10d7cc4b844583960d4467249782adf84180840e7f025604a4a3a58` |
| Exact results, each run | `ede53effc1764462c13e5505bd2d06c46d17cbc683d62bb97a266d0d11bac1ca` |
| Exact valid transaction, run 1 | `4bfd2ab3c36b0741b9de6942e4219803311d7ababa99c630b4336761e118b402` |
| Exact valid transaction, run 2 | `eaffabc585b11803f375bb313916942ce0a9a7a822070f8d989f83b9e3dd9c91` |
| Reviewer probe source | `acc8c8619d78effce22deeeb6248266c1b01f7988162bd5f711e6ab18afe2852` |
| Reviewer executable | `eef1e58d8309a681af5770a647185d85f8f424fdca3a78039ff021f57e63d439` |
| Reviewer results, each run | `4b00e026adb6e99078c0f31bf05eca7f07e9da2263bb0f4c976a51a47cd8ded4` |

The fresh executable matches the author's hash. Transaction bytes differ because proofs use fresh randomness. A prior independent execution is retained in `reproduction/`; it is supplementary. The first attempted target cleanup used the archive as its repository root, failed to write its removal record and removed no files. The subsequent explicit cleanup removed exactly the five target-owned outputs and produced the fresh build above. A final status assertion initially expected the evidence directory to be newly listed, although the baseline already included it; comparing the complete status confirmed preservation. Neither setup error is counted as a candidate failure.

Unconfirmed and later gates: two-node sync, delayed/reordered delivery and catch-up; reorg, stale-root/cache rollback, pool revalidation and key-image rollback; CARROT restore/rescan and subsequent spend, including after reorg; multiple input counts/depths, duplicate spends, broader range/balance edge cases and invalid blocks; representative cold/warm construction/verification/admission/block performance and bounded loaded-network behavior. This replay spends a historical Bulletproof+ output into CARROT outputs, not a restored CARROT wallet. No P2P or RPC service is instantiated. None of these later gates is accepted here.

Receipt checks reconcile self-produced files rather than attest execution. The verifier does not authenticate its commit/binary metadata; this review binds them separately to the archive, actual build and observed binary. No security-readiness, mainnet, external audit or independent-platform reproducibility claim follows. Accepted v0 activation/recipes, builder image and boundary source remain unchanged.

Observed behavior: a fresh exact-candidate target rebuild reproduced the author's binary and outcomes; added proof-binding and state-preservation controls also passed. No required fix is returned to the parent. The next owner is the TJS-751 implementation lead for the documented later integration gates.
