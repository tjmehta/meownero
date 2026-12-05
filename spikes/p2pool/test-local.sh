#!/usr/bin/env bash
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
POOL=$(realpath "${1:?built patched P2Pool source}")
NODE=$(realpath "${2:?accepted selected daemon source}")
OUT=$(realpath -m "${3:?new output directory}")
SECONDS_LIMIT=${4:-0}
# Execute frozen copies: edits to the checkout must not change a running shell.
if [[ ${MEOWNERO_F4_RUN_SNAPSHOT:-} != "$OUT" ]]; then
  mkdir -m 700 "$OUT"
  cp "$HERE/test-local.sh" "$HERE/test-local.py" "$HERE/local_miner.py" "$HERE/export-public-chain.py" "$OUT/"
  export MEOWNERO_F4_RUN_SNAPSHOT="$OUT"
  exec bash "$OUT/test-local.sh" "$POOL" "$NODE" "$OUT" "$SECONDS_LIMIT"
fi
exec 9>/tmp/meownero-swarm-20260912-heavy.lock
flock -n 9 || { echo 'Heavy lock busy'; exit 75; }
awk '/MemAvailable/ { if ($2 < 5*1024*1024) exit 1 }' /proc/meminfo
cat /proc/meminfo > "$OUT/memory-before.txt"
IMAGE=sha256:10a15debf7142412a29cb4cd77fd1bdfa6081b24b94a867b3c19e62ec7061c3e
NAME=meow-f4-local-$$
sha256sum "$POOL/build-local/p2pool" "$POOL/build-local/librandomx.so" "$NODE/build/release/bin/monerod" "$NODE/build/release/bin/monero-wallet-rpc" > "$OUT/BINARY_SHA256"
[[ $(sha256sum "$NODE/build/release/bin/monerod" | cut -d' ' -f1) == b79cb49dbea95c0eeff7dca8c945d65f4fab3d49fb626fcbe7a9343569d4a2c1 ]]
sha256sum "$HERE/test-local.py" "$HERE/test-local.sh" "$HERE/local_miner.py" "$HERE/export-public-chain.py" > "$OUT/HARNESS_SHA256"
git -C "$POOL" diff --binary > "$OUT/PROFILE.patch"
finish() {
  local code=$?
  trap - EXIT
  docker inspect --format '{{json .State}}' "$NAME" > "$OUT/container-state.json" || true
  docker rm -f "$NAME" >/dev/null 2>&1 || true
  printf '%s\n' "$code" > "$OUT/run.exit"
  exit "$code"
}
trap finish EXIT
docker run --name "$NAME" --network none --memory 4g --memory-swap 4g --cpus 2 \
  --pids-limit 384 --cap-drop ALL --security-opt no-new-privileges --ulimit core=0 \
  --user "$(id -u):$(id -g)" --tmpfs "/private:rw,size=128m,mode=700,uid=$(id -u),gid=$(id -g)" \
  -e PYTHONDONTWRITEBYTECODE=1 -v "$POOL:/pool:ro" -v "$NODE:/node:ro" \
  -v "$HERE:/harness:ro" -v "$OUT:/work" -w /work "$IMAGE" \
  timeout "$((SECONDS_LIMIT+3600))" python3 -u /harness/test-local.py --seconds "$SECONDS_LIMIT" \
  2>&1 | tee "$OUT/run.log"
