# TJS-187 F4: selected-candidate protocol blocker

F4 remains **OPEN/BLOCKED**. The requested noncustodial pool payout was not
obtained. This run delivers the authorized blocker alternative: an executable
reproducer on the accepted selected daemon, full receipts, and a bounded P2Pool
patch proposal. It does not close F4 or establish a working pool.

## Candidate and preservation

- Repository HEAD: `4ab9148d560004b85fce6376593cafa3f7a69cab`.
- Accepted selected daemon SHA-256:
  `b79cb49dbea95c0eeff7dca8c945d65f4fab3d49fb626fcbe7a9343569d4a2c1`.
- Actual built source:
  `build/repro-selected-20260918/selected-9-90/first/source`.
  Clean source HEAD/tree and the complete tracked overlay are preserved in
  `evidence/f4-tjs187-2026-09-20/live-selected/SOURCE_*`.
  Overlay SHA-256:
  `35423c3bf1865f5bf58c524ba614e9936207e5bfdbbf5b5826a397ae7d8ef68f`.
- Builder image:
  `sha256:10a15debf7142412a29cb4cd77fd1bdfa6081b24b94a867b3c19e62ec7061c3e`.
- P2Pool revision: `9bac5bdd6c5a729a2c3824430c2aeb6049faa8e4`.
  Downloaded archive SHA-256:
  `212f59cc6c3d693917e90f7b863413f8399f21375751a59769c5804f3630dc7d`.
  Existing `spikes/p2pool/upstream.json` and `selected-source-lock.json`
  pin every consumed upstream routine, crypto source, fork table and overlay.
  No new package or unpinned dependency was used. A full pool/submodule build
  was not attempted; these pins are not a full-pool build receipt.

Read README, PLAN, milestones, recovery index, the mining reports and current
TJS-44 acceptance lineage, plus TJS-165 acceptance and TJS-166 corrections.
The bounded F2 acceptance is preserved. No daemon/P2Pool/miner process or
Meownero build container survived at inspection. Unrelated dirty/untracked
files were preserved. No consensus, issuance, timing, DAA or privacy source
was changed. No wallets or private keys were generated or accessed.

## Implemented and observed

`spikes/p2pool/devnet_probe.py` now accepts an expected reward argument while
retaining its historical 0.9-MEOW default. This changes a test assertion only.
It also asserts the known genesis and records the daemon exit code.
`spikes/p2pool/reproduce-f4.sh` checks the accepted daemon hash, takes the
shared heavy lock without waiting, checks at least 5 GiB available RAM,
records source overlays and harness hashes, and runs the existing source probe
plus a live selected-daemon witness.

| Check | Observed result |
|---|---|
| Pinned source reward/fork controls | 7/7, 19 upstream file hashes verified |
| Selected source adaptation | 2,551/2,551 cases, including 2,520 integer-oracle cases |
| Fallback source adaptation | 2,551/2,551 cases; no fallback live daemon launched |
| Stock address decoder | Monero public-address control accepted; Meownero public fixture rejected |
| Selected daemon at height 1 | 9,000,000,000,000 atomic subsidy, version 16, native difficulty 1 |
| Stock computed reward/fork | 35,184,372,088,831 atomic subsidy, version 1 |
| Replace template amount with stock initial reward | `submit_block` error -7; full daemon log says coinbase spends too much |
| Replace template amount with stock tail reward 600,000,000,000 | `submit_block` error -7; full daemon log says coinbase does not use full reward |
| Unmodified daemon template | Accepted; chain advances to height 1; ZMQ reports next mining height 2 |
| Cleanup | Daemon exit 0, container exit 0, OOMKilled false; owned container removed |

The mutated templates are daemon templates with substituted amounts. They are
**not serialized P2Pool templates or submitted pool shares**. The fork mismatch
is observed by compiling the real pinned lookup, not by running a pool parser.
The accepted control pays an existing public fixture for which this run has no
keys. It is not a payout to either of the requested two miners.

Live execution was 2026-09-20 09:46:13–09:46:22 UTC, in an offline container
with no published ports or network access, at most 2 CPUs, 1 GiB RAM and no
container swap, one compiler process, daemon concurrency 1. Preflight
MemAvailable was 12,262,988 KiB. The source-only adaptation used its existing
512-MiB/no-swap, half-CPU runner and completed before the live run. Neither
execution was a full build. No peak-RSS measurement was collected; the memory
cap and OOM flag are the available resource evidence.

## Additional integration finding

The source-pinned arithmetic witness
`evidence/f4-tjs187-2026-09-20/check-output-bound.py` examines
`BlockTemplate::select_mempool_transactions` at pinned `src/block_template.cpp`
lines 823–880. Its rough output estimate starts with five amount bytes per
output and adds `BASE_BLOCK_REWARD / 34359738368`, where the constant is still
0.6 MEOW. For 60 equal shares of a 9-MEOW reward, each amount is 150,000,000,000
atomic and requires six varint bytes. The output contribution is estimated
as **2,357 bytes**, but encoding those amounts with tagged-key outputs needs
**2,400 bytes**, a **43-byte underestimate**. The 12-MEOW profile gives the
same byte deficit. Common transaction framing is excluded from both sides.

This is an arithmetic counterexample to reusing the stock estimate after a
subsidy-only adaptation, not an observed overlarge pool block or live parser
failure. The exact amount sizing later in template creation already calls
`writeVarint`; it is the earlier rough packet-budget estimate that differs.

`proposal-output-bound.patch` replaces this estimate with eight amount bytes
per output. The pinned parser limits outputs to `2^56 - 1`, whose varint fits
in eight bytes. The new bound is 2,520 bytes for the example and conservatively
reduces pool transaction selection capacity. This is a proposal, not applied
to the checked-out pool source or compiled into a pool. `git apply --check`
passes on the pinned source. The arithmetic check passes for both profiles.

## Smallest justified integrated patch proposal

An RPC shim cannot fix the pool's internal template construction and share
validation. Retain upstream output derivation, split accounting, share PoW,
PPLNS and stratum implementation. Add one explicit, local selected-9/90
mainchain profile across these existing boundaries:

1. **Address decoding:** `Wallet::decode` in `src/wallet.cpp`. Port the already
   executed regular-mainnet prefix-120 adaptation with checksum and curve
   checks intact. Refuse unsupported network/address types explicitly. Do not
   silently admit testnet varint prefixes or claim FCMP readiness.
2. **Subsidy and sizing:** `get_base_reward` and
   `BlockTemplate::select_mempool_transactions` in `src/block_template.cpp`.
   Use 9,000,000,000,000 atomic irrespective of the emitted-supply tally;
   retain penalty and fee rules and handle their arithmetic domain explicitly.
   Apply the attached conservative sizing proposal. Do not replace every
   occurrence of `BASE_BLOCK_REWARD` with 9 MEOW: that constant also controls
   the parser's minimum-reward policy and would reject penalized rewards.
3. **Fork and mainchain timing:** `SideChain::network_major_version` in
   `src/side_chain.cpp`, linked hardfork table, and `MONERO_BLOCK_TIME` in
   `src/side_chain.h`. Bind the existing Meownero v1-at-genesis/v16-from-1 table
   and 90-second target. Audit all existing uses in hashrate estimates,
   alternate-chain selection, header horizon and pruning. This changes pool
   assumptions to match the daemon; it must not change daemon consensus.
4. **Profile refusal and peer isolation:** initial RPC validation in
   `src/p2pool.cpp`, consensus-ID input in `SideChain::SideChain`, and discovery
   in `src/p2p_server.cpp`. Refuse the wrong genesis and profile, bind genesis,
   subsidy, target and fork-table digest into the existing consensus-ID input,
   use a separate local pool name, and disable default/mini/nano discovery.
   Both Meownero profiles share genesis, so genesis alone is insufficient.
   The probe's experimental share digest is not a deployable consensus ID.
5. **Share policy:** `pool_block_parser.inl` and `SideChain::check_config`.
   Preserve invalid/duplicate/PoW enforcement. State the pool transaction
   selection policy for penalized rewards below 0.6 explicitly; do not equate
   pool policy with daemon validity. Stock mainnet pool config enforces a
   minimum share difficulty of 100,000. Budget genuine shares at that floor
   first; do not lower daemon DAA or silently relax validation to get a test
   pass. A pool-only test profile, if later needed, must be separately bound
   and disclosed, with its proof limitations reviewed.

This is a P2Pool-side protocol port, not a claim that the attached sizing patch
alone enables payout. Full serializer, sharechain and wallet integration remain
unimplemented. The task explicitly permits stopping at this demonstrated
protocol blocker rather than repeatedly launching an incompatible stock pool.

## Reproduce and independently accept

From the repository root, use unique output directories:

```sh
bash spikes/p2pool/fetch.sh build/f4-review-upstream
bash spikes/p2pool/run-selected.sh \
  build/f4-review-upstream/source build/recovery-network-20260913/source \
  spikes/selected-issuance build/f4-review-slices
bash spikes/p2pool/reproduce-f4.sh \
  build/f4-review-upstream/source \
  build/repro-selected-20260918/selected-9-90/first/source \
  build/f4-review-live
python3 research/evidence/f4-tjs187-2026-09-20/check-output-bound.py \
  build/f4-review-upstream/source
git -C build/f4-review-upstream/source apply --check \
  "$PWD/research/evidence/f4-tjs187-2026-09-20/proposal-output-bound.patch"
```

Exit 0 from the compatibility runners means the **expected incompatibilities**
and positive controls were demonstrated. Both receipts deliberately retain
`compatible: false`. Shell syntax and Python AST checks passed. Host shellcheck
was unavailable. Full logs are preserved as deterministic gzip files, with the
complete RPC transcript and generated source/vector receipts in the evidence
directory. Its manifest binds stored bytes. The source-slice run consumed only
the unchanged public ADDRESS literal from the pre-edit daemon probe; that
original file is separately retained as `harness/slice-address-input.py`.

Independent reviewer acceptance should verify the hashes, actual log causes,
positive control, proposal applicability and the difference between source
arithmetic and real pool execution. QA follows that review and may accept only
the blocker evidence/addendum. Neither role should close F4 on this package.

The eventual F4 acceptance still requires two miners' accepted genuine shares,
invalid/duplicate rejection, direct coinbase outputs and exact accounting,
60-block maturity, a wallet spend, seed-only recovery of the same payout, and
miner/node reconnect. Assert these on actual pool/daemon/wallet processes,
preserving full logs and exact source/dependency/binary pins without seed or
private-key leakage. Payout transaction and amount for this task are **absent**.

Unblock owner: Meownero P2P & Mining Systems. After independent review of this
port boundary, implement and validate the integrated profile above, then run
the complete local payout journey. No public pool, launch, spending, push,
key custody or infrastructure change is authorized. F3/FCMP, F7, independent
toolchain reproduction, 90-second GO and other launch gates remain open.

**Observed behavior:** the current selected daemon rejects stock pool reward
semantics while accepting its own template. **Agent proposal:** integrate a
profile inside the pinned pool and use the conservative output bound. These
facts do not establish decentralized mining readiness.
