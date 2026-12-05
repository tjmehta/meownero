# Rollback & recovery runbook (alpha, provisional lineage) — local networks only

**Scope:** operator procedures for recovering node and wallet state on a
private/devnet after a reorganization, a bad import, or a lost wallet file.
There is no public network and nothing here is a launch instruction. Every
procedure below is either **demonstrated on the selected 9/90 candidate** (cited
evidence) or **inherited unchanged from upstream Monero and explicitly marked
not-yet-exercised on Meownero**. Companion to `docs/ops/operator.md`.

Candidate this runbook is verified against: branch `m1/september-7-verification`,
HEAD `678606fbed84f1d70e575075a9b5231a8066fa77`; `monerod`
`b79cb49dbea95c0eeff7dca8c945d65f4fab3d49fb626fcbe7a9343569d4a2c1` (selected
9/90, reproduced under TJS-40). See `research/acceptance-tjs44-2026-09-18.md`.

## 0. Height and supply definitions (read first — two "heights" exist)

The RPC exposes two different counts; conflating them is a common error.

- **`h` ≡ `get_info.height`** — the RPC height, which **counts the genesis block**.
  A genesis-only chain reports `h = 1`.
- **top block index ≡ `get_last_block_header.height` = `h − 1`** — genesis has
  index 0.
- **Coinbase-bearing blocks = `h − 1`** — the genesis coinbase is zero-amount, so
  it contributes no supply.

Witnessed formulas on the selected **9/90** chain (subsidy `R = 9,000,000,000,000`
atomic = 9 MEOW), asserted equal on both peers in the cross-node run
(`research/evidence/tjs44-integration-2026-09-18/`, `h = 125`) and the funded run
(`research/evidence/tjs44-2026-09-18/funded-selected-9-90/`, `h = 209`,
`coinbase_blocks = 208`, `emission = 208 × R = 1,872,000,000,000,000`):

- **emission** `= (h − 1) × R`. Verify with
  `get_coinbase_tx_sum {"height":0,"count":h}` → `emission_amount`.
- **cumulative_difficulty** `= h` on a fixed-difficulty-1 devnet (each block adds
  1; genesis carries 1). Equivalently `top_index + 1`.

For the **historical 0.9/120 family** substitute `R = 900,000,000,000` (0.9 MEOW);
the two subsidies are not interchangeable. These are devnet, fixed-difficulty-1
relations; mainnet difficulty is variable (an open launch item).

## 1. Chain reorganization (automatic rollback) — DEMONSTRATED

The daemon rolls back and reconnects automatically: it always follows the branch
with strictly greater cumulative work, keeps first-seen on an exact tie, and
orphans displaced blocks. Operators do not intervene; they observe.

- **Watch:** `REORGANIZE` / `HEIGHT` lines in the node log; `get_info`
  (`height`, `cumulative_difficulty`, `top_block_hash`).
- **Invariant to expect after a reorg (per §0, `h = get_info.height`):** on every
  node `emission_amount == (h − 1) × R` (`R = 9,000,000,000,000` selected 9/90;
  `900,000,000,000` historical 0.9/120) and `cumulative_difficulty == h` at
  floor-1 devnet work. Verify with `get_coinbase_tx_sum {"height":0,"count":h}`.
- **Evidence (candidate binary):** two peers reorganize and reconverge to an
  identical tip with equal emission/cumulative-difficulty
  (`research/evidence/tjs44-integration-2026-09-18/`); depth-3 reorg across a real
  P2P link converges in ~0.35 s with healthy relay afterward
  (`research/evidence/tjs44-2026-09-18/p2p-selected-9-90/`); depth-6 and depth-12
  rollback/reconnect in both regtest and native-DAA mode, with supply and work
  invariants intact and no silent depth cap
  (`research/evidence/adversarial-2026-09-18/reorg-deep/`; TJS-42 §2).
- **Bound:** all reorg evidence is floor-1 work (heavier == longer). Behavior
  under **real variable difficulty** and against an adversary with meaningful
  hashrate is an **open launch precondition** (TJS-42 F2/F3), not covered here.

## 2. Restart preserves the selected tip — DEMONSTRATED

Stopping and restarting `monerod` re-selects the deepest heaviest tip from the
LMDB database; no re-sync of already-validated blocks is required and the chain
does not silently revert to a shorter branch.

- **Evidence:** restart-preserves-tip PASS in both regtest and native-DAA mode
  after depth-6/12 reorgs (TJS-42 §2, `reorg-deep/`).
- **Procedure:** `monerod ... exit` (or SIGTERM), then relaunch with the **same
  `--data-dir`**. Confirm `get_info.top_block_hash` is unchanged.

## 3. Manual node rollback (`pop_blocks`) — INHERITED, NOT EXERCISED HERE

Upstream Monero exposes a manual rollback for a node that has accepted a branch
an operator wants to drop (e.g. to re-sync from a peer):

```
# roll the local top back N blocks, then let P2P re-sync the heavier branch
curl -s http://127.0.0.1:19081/pop_blocks -d '{"nblocks":N}' -H 'Content-Type: application/json'
```

- **Status on Meownero:** the `pop_blocks` RPC is inherited unchanged from the
  pinned Monero v0.18.5.1 source; it was **not exercised in this task**. Treat it
  as upstream-documented behavior pending a Meownero-side demonstration. Prefer
  §1 (let cumulative-work selection do the rollback) whenever a heavier peer
  branch is reachable.
- **Data-dir snapshot/restore** (cold rollback): stop the node, copy the
  `--data-dir` (LMDB `data.mdb`) aside, and restore the copy to return to an
  earlier committed state. Standard filesystem operation; **not exercised on
  Meownero in this task**. No checkpoints or snapshots ship with the binary.

## 4. Wallet recovery from seed — DEMONSTRATED

A wallet file is disposable: the 25-word mnemonic plus a chain rescan
reconstructs the wallet's balance and its incoming (and, for a wallet that
spent, outgoing) transfer records. The checks below assert the RPC-reported
balance and transfer fields (`txid`, `amount`, `fee`), not a byte-for-byte
wallet-file comparison.

```
# monero-wallet-rpc (devnet)
restore_deterministic_wallet {"restore_height":0,"seed":"<25 words>","filename":"recovered","password":"<pw>"}
# then, on a fresh chain, force a full scan:
rescan_blockchain {"hard":true}
```

CLI caveat (`docs/ops/operator.md`): a freshly restored wallet estimates its
refresh height from the hard-fork table and the clock; on a fresh chain run
`set refresh-from-block-height 0` then `rescan_bc hard`.

- **Evidence (candidate binary):**
  - **Cross-node:** a receiver wallet on node B is restored from its seed on
    node B; the restored copy's balance and incoming `(txid, amount)` rows equal
    the original's, and it then spends back to node A with the spend observed on
    node A (`research/evidence/tjs44-integration-2026-09-18/`, TJS-44).
  - **Single-node:** restore from seed at height 0 recovers matching balance and
    incoming rows **and** the outgoing spend's `txid`/`fee` from the chain rescan
    alone; the restored wallet then spends, and a close/reopen reproduces the same
    balance, incoming-row count and outgoing-row count
    (`research/evidence/tjs44-2026-09-18/funded-selected-9-90/`;
    first in TJS-41, `research/wallet-funded-2026-09-18.md`).
  - Received private-payment restore is also demonstrated in `demos/private-payment/`.
- **Bound:** RPC path only; interactive `monero-wallet-cli` restore is untested
  (TJS-41 limits). Never reuse Monero keys on Meownero.

## 5. What this runbook does NOT cover (launch gates, named)

- Rollback economics under **real variable difficulty** and a meaningful-hashrate
  adversary (selfish mining, timestamp+difficulty coupling, eclipse) — TJS-42 F2.
- **Matched-capacity, intended-crypto (FCMP)** partition/reorg — FCMP is absent
  from the pinned source — TJS-42 F3 (blocks any GO).
- Checkpoint/snapshot distribution, release signing, incident-response paging —
  M3 deliverables; no signer or authority is appointed.
- Cross-host / independent-toolchain build reproduction (apt pinning open, TJS-40
  limits).

These are human/M2–M3 launch gates and are not closeable by this runbook.
