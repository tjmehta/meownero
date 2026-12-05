#!/usr/bin/env bash
# TJS-224 independent F4 verification wrapper: two real selected 9/90 daemons, real P2P
# reorganization that orphans pool-paid blocks, exact maturity boundary, pool restart and
# wallet behaviour, using the TJS-187 candidate P2Pool binary unchanged (hash pinned).
# Usage: bash chain/test-f4-payout-reorg.sh <patched-p2pool-source-with-build-local> <selected-9-90-built-source> <new-output-dir>
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=${MEOW_TJS224_ROOT:-$(realpath "$HERE/..")}
POOL=$(realpath "${1:?built patched P2Pool source}")
NODE=$(realpath "${2:?accepted selected daemon source}")
OUT=$(realpath -m "${3:?new output directory}")
WRITER="$ROOT/spikes/p2pool"
# Execute a frozen copy so edits to the checkout cannot change a running shell.
if [[ ${MEOW_TJS224_SNAPSHOT:-} != "$OUT" ]]; then
  mkdir -m 700 "$OUT"
  cp "$HERE/test-f4-payout-reorg.sh" "$HERE/test-f4-payout-reorg.py" "$OUT/"
  export MEOW_TJS224_SNAPSHOT="$OUT" MEOW_TJS224_ROOT="$ROOT"
  exec bash "$OUT/test-f4-payout-reorg.sh" "$POOL" "$NODE" "$OUT"
fi
exec 9>/tmp/meownero-swarm-20260912-heavy.lock
flock -n 9 || { echo 'Heavy lock busy'; exit 75; }
awk '/MemAvailable/ { if ($2 < 7*1024*1024) exit 1 }' /proc/meminfo
cat /proc/meminfo > "$OUT/memory-before.txt"
IMAGE=sha256:10a15debf7142412a29cb4cd77fd1bdfa6081b24b94a867b3c19e62ec7061c3e
NAME=meow-tjs224-reorg-$$
EXPECTED_P2POOL=bbc3240607bf40bd3db7e13f011ccf9eda431dddd751918a3ebf4e3aaf129fad
EXPECTED_MONEROD=b79cb49dbea95c0eeff7dca8c945d65f4fab3d49fb626fcbe7a9343569d4a2c1
sha256sum "$POOL/build-local/p2pool" "$POOL/build-local/librandomx.so" "$NODE/build/release/bin/monerod" "$NODE/build/release/bin/monero-wallet-rpc" > "$OUT/BINARY_SHA256"
[[ $(sha256sum "$POOL/build-local/p2pool" | cut -d' ' -f1) == "$EXPECTED_P2POOL" ]]
[[ $(sha256sum "$NODE/build/release/bin/monerod" | cut -d' ' -f1) == "$EXPECTED_MONEROD" ]]
sha256sum "$OUT/test-f4-payout-reorg.py" "$OUT/test-f4-payout-reorg.sh" "$WRITER/local_miner.py" > "$OUT/HARNESS_SHA256"
git -C "$POOL" diff --binary > "$OUT/PROFILE.patch"
sha256sum "$OUT/PROFILE.patch" > "$OUT/PROFILE_SHA256"
git -C "$ROOT" rev-parse HEAD > "$OUT/REPO_HEAD"
git -C "$NODE" rev-parse HEAD 'HEAD^{tree}' > "$OUT/SOURCE_REVISIONS"
docker image inspect "$IMAGE" --format '{{.Id}}' > "$OUT/BUILDER_IMAGE_ID"
printf '%q ' bash "$0" "$POOL" "$NODE" "$OUT" > "$OUT/COMMAND"; printf '\n' >> "$OUT/COMMAND"
finish() {
  local code=$?
  trap - EXIT
  docker inspect --format '{{json .State}}' "$NAME" > "$OUT/container-state.json" 2>/dev/null || true
  docker rm -f "$NAME" >/dev/null 2>&1 || true
  printf '%s\n' "$code" > "$OUT/run.exit"
  exit "$code"
}
trap finish EXIT
docker run --name "$NAME" --network none --memory 6g --memory-swap 6g --cpus 2 \
  --pids-limit 512 --cap-drop ALL --security-opt no-new-privileges --ulimit core=0 \
  --user "$(id -u):$(id -g)" --tmpfs "/private:rw,size=128m,mode=700,uid=$(id -u),gid=$(id -g)" \
  -e PYTHONDONTWRITEBYTECODE=1 -v "$POOL:/pool:ro" -v "$NODE:/node:ro" -v "$WRITER:/writer:ro" \
  -v "$OUT:/work" -w /work "$IMAGE" \
  timeout "${MEOW_TJS224_TIMEOUT:-5400}" python3 -u /work/test-f4-payout-reorg.py 2>&1 | tee "$OUT/run.log"
