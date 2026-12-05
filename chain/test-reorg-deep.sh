#!/usr/bin/env bash
# Deeper reorganizations (depth 6 and 12) and a sustained partition on the real
# selected daemon, in regtest and native-DAA (mainnet floor-1) modes. Explicit
# RPC block delivery, empty blocks, disposable fixture address, no networking.
# Usage: bash chain/test-reorg-deep.sh <built-source> <new-output-directory> [regtest|mainnet|both]
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
SRC=$(realpath "${1:?verified built source required}")
WORK=$(realpath -m "${2:?new output directory required}")
WHICH=${3:-both}
case "$WHICH" in regtest|mainnet|both) ;; *) echo 'mode must be regtest, mainnet or both' >&2; exit 1;; esac
mkdir -m 700 "$WORK"   # refuse reuse, including preserved evidence directories
IMG=$(docker image inspect "${MEOW_BUILDER_IMAGE:-meownero-chain-builder}" --format '{{.Id}}')
printf '%s\n' "$IMG" > "$WORK/BUILDER_IMAGE_ID"
git -C "$SRC" rev-parse HEAD 'HEAD^{tree}' > "$WORK/SOURCE_REVISIONS"
sha256sum "$SRC/build/release/bin/monerod" > "$WORK/BINARY_SHA256"
sha256sum "$HERE/test-reorg-deep.py" "$HERE/test-reorg-deep.sh" > "$WORK/INPUT_SHA256"

run_mode() {
  local mode=$1 secs=$2 name="meow-reorg-deep-$1-$$"
  docker run --rm --name "$name" --network none --memory 2g --memory-swap 2g \
    --cpus 2 --pids-limit 256 --cap-drop ALL --security-opt no-new-privileges \
    --user "$(id -u):$(id -g)" \
    -v "$SRC:/src:ro" -v "$HERE:/harness:ro" -v "$WORK:/work" \
    "$IMG" timeout "$secs" python3 -B -u /harness/test-reorg-deep.py "$mode" \
    | tee "$WORK/harness-$mode.stdout.log"
}

if [ "$WHICH" = regtest ] || [ "$WHICH" = both ]; then run_mode regtest 600; fi
if [ "$WHICH" = mainnet ] || [ "$WHICH" = both ]; then run_mode mainnet 1200; fi
exit 0
