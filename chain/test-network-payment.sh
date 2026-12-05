#!/usr/bin/env bash
# Cross-node private payment + seed recovery over a real two-daemon P2P network.
# Two monerod peers (regtest, exclusive-node), a wallet-rpc on each, disposable
# keys, no external networking or host ports. All heavy work is serialized under
# the shared heavy lock with the >=5 GiB available preflight.
# Usage: bash chain/test-network-payment.sh <built-source> <new-output-directory>
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
SRC=$(realpath "${1:?verified built source required}")
WORK=$(realpath -m "${2:?new output directory required}")
mkdir -m 700 "$WORK"   # refuse reuse, including preserved evidence directories

exec 9>/tmp/meownero-swarm-20260912-heavy.lock
flock -w 120 9 || { echo 'priority heavy job busy; retry later' >&2; exit 75; }
available_kib=$(awk '/MemAvailable:/ {print $2}' /proc/meminfo)
(( available_kib >= 5 * 1024 * 1024 )) || { echo 'need >=5 GiB available RAM' >&2; exit 75; }

IMG=$(docker image inspect "${MEOW_BUILDER_IMAGE:-meownero-chain-builder}" --format '{{.Id}}')
NAME="meow-network-payment-$$"
trap 'docker rm -f "$NAME" >/dev/null 2>&1 || true' EXIT

printf '%s\n' "$IMG" > "$WORK/BUILDER_IMAGE_ID"
git -C "$SRC" rev-parse HEAD 'HEAD^{tree}' > "$WORK/SOURCE_REVISIONS"
sha256sum "$SRC/build/release/bin/monerod" "$SRC/build/release/bin/monero-wallet-rpc" \
  > "$WORK/BINARY_SHA256"
sha256sum "$HERE/test-network-payment.py" "$HERE/test-network-payment.sh" \
  "$SRC/src/cryptonote_config.h" > "$WORK/INPUT_SHA256"

# Two daemons (regtest generateblocks: no RandomX dataset) plus four wallet-rpc
# processes; single job under the shared heavy lock, >=5 GiB preflight holds.
docker run --rm --name "$NAME" --network none --memory 4g --memory-swap 4g \
  --cpus 2 --pids-limit 256 --cap-drop ALL --security-opt no-new-privileges \
  --user "$(id -u):$(id -g)" \
  -v "$SRC:/src:ro" -v "$HERE:/harness:ro" -v "$WORK:/work" \
  "$IMG" timeout 900 python3 -B -u /harness/test-network-payment.py \
  | tee "$WORK/harness.stdout.log"
