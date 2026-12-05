# Local P2Pool work

## TJS-187 full executable profile port (September 20)

The selected 9-MEOW/90-second local profile is implemented in
[`meownero-local.patch`](meownero-local.patch), against the exact upstream and
dependency revisions in [`full-source-lock.json`](full-source-lock.json).
Implementation evidence and remaining acceptance work are recorded in
[`f4-port-tjs187-2026-09-20.md`](../../research/f4-port-tjs187-2026-09-20.md).
This experiment has not passed independent review or QA and is not a public
pool configuration. The historical compatibility evidence below is preserved.

```sh
python3 spikes/p2pool/prepare-local.py build/YOUR_NEW_SOURCE_DIRECTORY
bash spikes/p2pool/build-local.sh build/YOUR_NEW_SOURCE_DIRECTORY/source build/YOUR_NEW_BUILD_RECEIPTS
bash spikes/p2pool/test-local.sh \
  build/YOUR_NEW_SOURCE_DIRECTORY/source \
  build/repro-selected-20260918/selected-9-90/first/source \
  build/YOUR_NEW_TEST_RECEIPTS 1200
```

Preparation fetches public pinned sources. Build and integration use the existing
immutable builder image, shared heavy lock, >=5 GiB available RAM, 4 GiB memory
with no swap, two CPUs, no container network and no published ports. Build uses
one compiler job. The test daemon must match the accepted selected binary hash.
Test wallets live only in a private tmpfs; process cleanup destroys their keys.
The default zero-second invocation is startup-only; a nonzero mining limit runs
the asserted payout lifecycle and can fail if the bounded proof-of-work budget
is insufficient. The mining limit covers shared-coinbase discovery; the wrapper
adds a 3600-second wall-clock allowance for reconnect and wallet confirmation
work. Each confirmation has a 1200-second/five-million-nonce ceiling. Both mining
workers remain within the same two-CPU cap. No fixed-difficulty daemon mode is
used. Confirmation mining
uses explicitly recorded future timestamps allowed by the unchanged daemon.

`test-profile.py SOURCE OUTPUT` compiles exact source slices for reward penalty
and bootstrap-header lookup checks. Its container and wakeup fixtures do not
prove thread safety, transport or consensus validation. `test-local.py` executes
the actual linked pool, daemon, wallets and RandomX miners for those integration
paths. `--full-validation` is mandatory in this harness. The actual pool binary
links upstream curve/torsion checks; the historical sliced decoder below does
not describe this executable.

The v2 local sharechain identity includes a bootstrap payout rule: until the
first nonzero RandomX seed height, PPLNS uses twice the difficulty of the exact
previous mainchain block. Only an RPC header matching hash and expected height
supplies this value. Missing headers leave shares pending. Above that boundary,
the existing seed-height rule applies. This changes pool payout accounting and
requires independent security review, including fork/reorg and epoch-boundary
behavior; it does not change daemon consensus or the minimum valid share work.

## Historical compatibility gate

**Blocked for Meownero pool onboarding. No working pool is claimed.** Current
P2Pool needs changes to its address serialization, subsidy construction and
sidechain validation/identity before it can mine Meownero correctly. This spike
executes the narrow compatibility boundary without modifying production patches.

The [track report](../../research/swarm-mining-2026-09-12.md) maps the exact gaps
and distinguishes executed checks from source inspection.

## Selected 9/90 and fallback 12/120 source adaptation

The historical runner below predates the selected issuance policy. The new
[resumed report](../../research/resume-mining-2026-09-12.md) records an isolated
mainnet profile adaptation of the pinned reward and address routines, unchanged
fork lookup linked against Meownero's table, and genesis/sharechain refusal.
It remains **incompatible as a full pool**; no P2Pool process or payout is tested.

```sh
bash spikes/p2pool/run-selected.sh \
  /tmp/meow-swarm-mining-p2pool-source \
  /tmp/meownero-wallet-verified-source-20260912 \
  <repo>/spikes/selected-issuance \
  /tmp/meownero-mining-selected-YOUR_UNIQUE_SUFFIX
```

The coordinator's overlays are read-only inputs, applied and reversed only in
the new output directory. All consumed upstream/overlay files are hash-pinned.
This bounded source compilation uses the authorized lightweight exception:
512 MiB, no swap, half a CPU, low CPU shares, one compiler job and no network.
It does not take the heavy lock from network reproduction. Do not expand it
into a full build without the shared lock and required resource preflight.

Regular mainnet prefix 120 fits the pinned one-byte/95-character decoder.
The adapter retains checksum and curve-point checks, rejects other payout
address types, and omits only upstream's informational FCMP torsion warning.
Neither FCMP checks nor testnet/stagenet varint-prefix support are implemented.
Generated diffs expose every routine change. Experimental profile IDs are test
domains, **not production P2Pool consensus IDs or chosen launch identities**.

## Reproduce historical controls

Use fresh, unique output directories. The daemon source argument is mounted
read-only; the harness writes only to its output directory. No private keys are
needed: the public address is the existing disposable test fixture.

```sh
bash spikes/p2pool/fetch.sh /tmp/meow-swarm-mining-source-YOUR_UNIQUE_SUFFIX
bash spikes/p2pool/run.sh \
  /tmp/meow-swarm-mining-source-YOUR_UNIQUE_SUFFIX/source \
  /tmp/meownero-wallet-verified-source-20260912 \
  /tmp/meow-swarm-mining-results-YOUR_UNIQUE_SUFFIX
```

Requirements: existing Docker builder image in `run.sh`, curl, Python 3, flock.
No host package installation. The pinned archive includes the hardfork tables;
submodule checkout is unnecessary because this is **not a full P2Pool build**.
The fetch step downloads public source over HTTPS. Tests have `--network none`,
loopback-only listeners inside the container, no published ports, one compiler
process, two CPUs maximum, 1 GiB memory/swap combined, and the shared heavy lock.
The compilation is only two small routines; there is no large build requiring
the 5 GiB availability precondition. Do not extend this runner into a large build
without enforcing that precondition.

`source_probe.py` verifies 19 source hashes, extracts two exact upstream function
bodies, links unchanged upstream hardfork tables, and checks seven cases. Other
parser findings are explicitly **static source guards**, not execution of the
complete wallet/share parser. Generated code retains upstream copyright notice.

`devnet_probe.py` starts the already verified daemon in native mainnet mode with
an empty disposable data directory and networking disabled. It checks P2Pool's
required RPC fields, compares the compiled routines with actual miner data,
submits templates with incompatible coinbase amounts as negative controls,
accepts the original template, and receives a real ZMQ mining notification.
These amount substitutions are not serialized P2Pool shares or pool templates.

Exit 0 means **the expected incompatibilities and positive controls were
verified**. Both result JSON files deliberately contain `"compatible": false`.
Changed source hashes, unexpected daemon behavior or missing notifications fail
the runner. It never starts a P2Pool process or authorizes onboarding.

## Required future integration

A reviewed P2Pool fork would need an explicit Meownero chain profile and genesis
binding; varint address prefixes; flat-reward construction and consistent output
size accounting; Meownero fork-height validation; separate sharechain identity
and isolated peer discovery; and tests of share acceptance, competing share
chains, payouts and wallet recovery. Mainchain difficulty remains daemon-owned.
Low-hashrate share difficulty and PPLNS behavior require measurement. These are
P2Pool-side consensus changes, beyond an RPC shim. This spike makes none of those
changes in its historical runner and supplies no launch configuration. The
selected runner above supplies only the documented isolated adaptations.
