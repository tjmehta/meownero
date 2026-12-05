# TJS-187: local P2Pool profile port and payout evidence

The final writer candidate passes the real local noncustodial payout lifecycle.
Two miners produced peer-verified shares; one pool coinbase paid both wallets;
the outputs matured; a fresh seed-restored wallet recovered the same address,
incoming history and balance, then spent to the other wallet. Exact balance,
fee and issuance checks pass. The complete run, wrapper, container and all
owned child processes exited zero. Independent review and QA are still pending;
F4 is not closed and this is not public-launch or FCMP acceptance.

The original `f4-tjs187-2026-09-20.md`, its archive and all 61 manifest entries
remain unchanged. No stale ended-run Paperclip credentials were used. This is
an authorized local implementation in the existing repository/session; studio
lead owns board reconciliation and review routing.

## Final candidate

Repository HEAD is `4ab9148d560004b85fce6376593cafa3f7a69cab`, with uncommitted
local work. Other workers' changes were preserved. The executable P2Pool base is
`9bac5bdd6c5a729a2c3824430c2aeb6049faa8e4`. The authoritative adaptation is
`spikes/p2pool/meownero-local.patch`, SHA-256
`0b28c5d96d33de90436ec7cdce2d58bf5af8c29d2a3f0c98202d57bde89dede6`.
It matches the actual tested source diff and applies against the pinned base
using a private Git index, without changing the live index or worktree.

| Input/output | SHA-256 |
| --- | --- |
| Final P2Pool executable | `bbc3240607bf40bd3db7e13f011ccf9eda431dddd751918a3ebf4e3aaf129fad` |
| RandomX shared library used by miners | `fcfc40a1f511674b268ccc1ec4d044549bab7bfecd36e8fd37fbe9f54811033f` |
| Unchanged accepted selected daemon | `b79cb49dbea95c0eeff7dca8c945d65f4fab3d49fb626fcbe7a9343569d4a2c1` |
| Selected wallet RPC | `5782abee489e8b245b42fd237ece34d6df1c67929c552960755fab41de3a921a` |
| Immutable builder image | `10a15debf7142412a29cb4cd77fd1bdfa6081b24b94a867b3c19e62ec7061c3e` |

Exact dependency revisions and BoringSSL archive digest are recorded in
`spikes/p2pool/full-source-lock.json`, also copied into the evidence bundle.
Dependencies include actual RandomX, libuv, HTTP-only curl, cppzmq, rapidjson,
robin-hood-hashing and parent-pinned BoringSSL. TLS, UPnP, gRPC and merge-mining
donation are disabled for this offline experiment. No cryptographic mock is
linked into the executable. This does not prove TLS or FCMP readiness.

## Implemented behavior

- Decode standard mainnet prefix-120 addresses using real checksum/curve/torsion
  validation; refuse stock, subaddress, testnet and stagenet payout profiles.
- Construct nine-MEOW subsidies with the existing quadratic size penalty,
  explicit arithmetic guards and conservative eight-byte amount sizing under
  the upstream output-value bound. Excessive splits fail instead of truncating.
- Use the selected genesis and hardfork table (v1 at genesis, v16 from height 1)
  and the 90-second mainchain timing assumption.
- Separate the sharechain identity/domain and default name; reject stock
  mini/nano identities, disable default discovery and require explicit peers.
  Local defaults and admission require a trusted loopback daemon, expected
  genesis, subsidy and target before mining servers start.
- Anchor bootstrap PPLNS work to an exact parent header, as detailed below.
  Maintain actual incoming share validation, RandomX and minimum share work.
- Repair the template rollback path's recursive write-lock acquisition with a
  private copy helper used by both locked assignment and already-locked rollback.
- Execute immutable saved copies of build/test runners; record hashes, bounded
  resource use, process exits and public receipts. Wallet keys remain in tmpfs.

Daemon economics, timing, DAA and privacy consensus were not changed. The full
integration explicitly enables P2Pool's full-validation mode.

## Final runtime and exact accounting

`build/tjs187-port-20260920/payout-05` is the final-candidate acceptance run for
this writer deliverable. It ran from 18:45:32 to 19:12:51 UTC on September 20.
Both original miners have two difficulty-100000 shares witnessed as verified by
the other pool; these witnesses come from real pool logs, not merely stratum
acknowledgements. Original workers performed 175050 and 176533 real hashes before
reconnect. The daemon was stopped and restarted, both miner connections were
recreated, and accepted new jobs advanced next-height 13 to 14 (7 and 12 accepted
submissions after reconnect). Duplicate and invalid-PoW submissions were rejected.

Shared coinbase transaction:
`cdf4d72255e2d47564cf49c7adcfc4dcb0534899ca65f9d30194d5e3d7eab947`.
It pays **4500000000000 atomic (4.5 MEOW) to each wallet**, exactly nine MEOW total.
All thirteen pool-era subsidies were received by these two independent wallets.

After 60 genuine PoW confirmations, both initial balances were fully unlocked.
A fresh wallet restored from the original in-memory mnemonic matched its
address, full incoming receipt history (including that shared coinbase) and
balance. Sixteen additional confirmations provided mature ring-decoy outputs.
The restored wallet then sent one MEOW to the second wallet. Eleven subsequent
blocks confirmed that spend and unlocked its wallet outputs.

Restored-wallet spend transaction:
`894a982f88a5b699c7ee9b8ffa9437871f6ac696a1abca7cf0b27d09a5d99ccb`.
The preserved signed transaction has ring size 16, version 2, RCT type 6
(Bulletproof+) and fee **649800000 atomic (0.0006498 MEOW)**.

| Accounting item | Atomic units |
| --- | ---: |
| Sender initial pool receipts | 88500000000000 |
| Recipient initial pool receipts | 28500000000000 |
| Initial total, 13 × nine MEOW | 117000000000000 |
| Transfer amount | 1000000000000 |
| Fee | 649800000 |
| Sender final balance, fully unlocked | 87499350200000 |
| Recipient final balance, fully unlocked | 29500000000000 |
| Final two-wallet total plus fee | 117000000000000 |
| Whole-chain issuance at height 100 | 900000000000000 |
| Whole-chain fees | 649800000 |

The sender was funded solely by real pool coinbases. This proves spending from
recovered pool funds; it does not publicly identify a particular confidential
input as the shared coinbase output. Later confirmation subsidies and the spend
fee go to a separate test sink, not to either pool wallet.

`verify-local.py` passes all nine lifecycle checks, requires actual cross-peer
share witnesses, reconciles initial/final balances, fee and issuance, checks all
87 confirmation PoW thresholds and matches their blobs/difficulties to the
public daemon export. The synchronous export contains all 101 blocks (genesis
through height 100) and the signed spend. All seven owned daemon/pool/wallet
process exits, container exit and host wrapper exit are zero; no OOM and no
cleanup errors. This post-run local verifier is not independent reviewer/QA
acceptance.

## Focused verification and reproduction

Builds `build-05` and `build-06` produced the final binary and passed:

- 120 reward/penalty vectors, arithmetic guards, exact-hash/height work lookup,
  zero/unknown-work refusal, request deduplication/bounds, and alternate-header
  preservation of canonical height-cache data. These execute exact source slices
  with fixture containers/wakeups, not concurrency or RPC authenticity proofs.
- A regression linked against production objects and actual locks: valid
  template, failed excessive split, rollback and subsequent valid update. It
  also exercises actual address decoding and hardfork boundaries.
- Actual executable refusal of synthetic wrong-target, wrong-genesis and
  wrong-subsidy RPC responses before miner-data/listener startup. These negative
  profiles terminate with the expected refusal; they are not real-chain tests.

Python AST, shell syntax and scoped source whitespace checks pass. Build-06
also verifies the saved-copy build wrapper. These were builds in the existing
prepared tree; no independent clean-build reproducibility claim is made.
`prepare-local.py` encodes the pinned fetch/extract/apply steps; the initial tree
was prepared through equivalent individual steps, and a fresh end-to-end run of
that convenience script has not been performed.

Executed final commands, from the repository root:

```sh
bash spikes/p2pool/build-local.sh \
  build/tjs187-port-20260920/source \
  build/tjs187-port-20260920/build-06
bash spikes/p2pool/test-local.sh \
  build/tjs187-port-20260920/source \
  build/repro-selected-20260918/selected-9-90/first/source \
  build/tjs187-port-20260920/payout-05 1200
python3 spikes/p2pool/verify-local.py build/tjs187-port-20260920/payout-05
```

Use fresh receipt directories for a new run. See `spikes/p2pool/README.md` for
source preparation. The recorded commands are not instructions to overwrite
these completed evidence directories.

Build and runtime use `/tmp/meownero-swarm-20260912-heavy.lock`, >=5 GiB host RAM
preflight, 4 GiB/no-swap/2-CPU containers, no network or published ports, dropped
capabilities, no-new-privileges and disabled core dumps. Build uses one compiler
job. Runtime uses two RandomX VMs sharing a read-only dataset. Observed cgroup
peak was 3847307264 bytes. Resources were sufficient locally; build-mac fallback
was not needed. Owned containers are removed and the heavy lock is released.

The shared-payout discovery budget was 1200 seconds, plus a 3600-second wrapper
allowance for reconnect/confirmations. Each confirmation has a 1200-second and
five-million-nonce ceiling. Confirmations use genuine RandomX and unchanged
native DAA, with explicitly recorded permitted future timestamps (wall clock
+6000 seconds, then +1 second/block). This is accelerated correctness evidence,
not a real-time hashrate, timing, profitability or security benchmark. Pool-era
coinbases use empty transaction templates; later fee-bearing confirmation
blocks are daemon templates. Pool fee-bearing template integration is not shown.

## New pool-accounting security boundary

Stock PPLNS caps work at twice the difficulty of the RandomX seed-height block.
During bootstrap that block is genesis with difficulty 1, while minimum share
work is 100000. This leaves only the newest miner in each window, even after
mainchain difficulty rises. The first real run demonstrated this incompatibility.

The isolated v2 profile uses the exact previous mainchain header's difficulty
only while seed height is zero. At the first nonzero seed height it retains the
stock seed-height rule. Its domain includes this accounting rule, preventing
silent interoperability with v1 or stock pools. The normal payout splitter,
2× cap, minimum share work, real PoW and validation remain in place. This is a
**pool accounting consensus change**, not a daemon consensus change.

A separate bootstrap cache accepts parsed trusted-loopback RPC headers and
requires both the exact parent hash and expected height. Upstream's ordinary
cache also contains template estimates and is not used as this accounting
source. Hash-request responses cannot overwrite canonical height-cache entries.
At most 4096 bootstrap headers and 64 outstanding hash requests are retained.
Unknown context queues a lookup and leaves share validation pending; receipt of
the header retries validation. There is no canonical-height fallback or invented
work. Cache exhaustion, unknown or orphaned context can prevent progress.

The 64-request limit does **not** bound pending sidechain blocks. Their storage
and pruning follow upstream's lifecycle. PoW-valid missing/mismatched contexts
can remain pending. Adversarial accumulation and retry cost are untested.
Independent review must cover trusted header provenance, fork/reorg handling,
retry/locking, resource bounds, first nonzero-seed transition and economic effects
of parent-work anchoring. Real reorg/epoch/full-window/pruning integration and
broader/public deployment are not established by these focused vectors or this
single lifecycle run. No public pool, real-fund spend, external push, launch or
infrastructure change was performed. Test mnemonics/keys were never collected.

## Preserved failed attempts

Raw receipts remain in the bundle; no failed result was rewritten as a pass.
`build-01` lacked system curl/libuv development libraries; subsequent builds use
pinned local dependencies. `payout-01` mined real shares and native-DAA blocks but
failed the shared payout because of the genesis work cap (its old JSON says
PENDING; it is a failed run). `payout-02` exposed recursive rollback locking and
both pools aborted. Early linked rollback fixtures had setup errors before the
production-object regression passed. `payout-03` paid both wallets but exhausted
its original single-worker 300-second confirmation search budget.

`payout-04` completed its baseline-binary wallet lifecycle, but its host wrapper
exited 127 after cleanup because this writer edited the executing shell file.
That failure is preserved and not accepted. Both runners now execute immutable
saved copies. The final candidate also separates noncanonical by-hash header
responses from the canonical height cache. `payout-05` reruns the full lifecycle
on that final binary and the saved-copy wrapper; its exit is zero. Earlier
baseline success is not substituted for final-candidate evidence.

## Evidence and next owner

Frozen public receipts, full compressed logs, exact runner snapshots, patches,
source/dependency pins, build receipts and failure history are in
`research/evidence/f4-port-tjs187-2026-09-20/`, covered by `MANIFEST.sha256`.
The bundle excludes chain databases, wallet files, private/certificate keys and
binaries. Log gzip streams have mtime zero; decompression restores original log
bytes. `research/f4-port-tjs187-2026-09-20.zip` packages the report and evidence.
The run's bridge `result.md` records final report/manifest/archive hashes.
The receipt checker also accepts the bundle's compressed logs:

```sh
python3 research/evidence/f4-port-tjs187-2026-09-20/sources/verify-local.py \
  research/evidence/f4-port-tjs187-2026-09-20/payout-05
```

Studio lead should reconcile TJS-187 and route this exact patch/binary/manifest
to the existing independent reviewer `acbecc27-6617-4e96-9fb1-c7acf46557e1`, then
QA `0b42215e-c278-424b-b68b-7b731047a093`. Review should start at the explicit
bootstrap accounting boundary above. No board mutation or reviewer/QA acceptance
has been fabricated. The local writer deliverable is complete; independent F4
acceptance and other gates, including FCMP, remain open.
