#!/usr/bin/env bash
# Reproduce protocol blockers on the accepted 9/90 daemon. Not a payout test.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(realpath "$HERE/../..")
P2POOL=$(realpath "${1:?pinned P2Pool source required}")
SRC=$(realpath "${2:?accepted selected-9-90 built source required}")
WORK=$(realpath -m "${3:?new output directory required}")
mkdir -m 700 "$WORK"
IMAGE=sha256:10a15debf7142412a29cb4cd77fd1bdfa6081b24b94a867b3c19e62ec7061c3e
EXPECTED=b79cb49dbea95c0eeff7dca8c945d65f4fab3d49fb626fcbe7a9343569d4a2c1
NAME=meow-tjs187-f4-$$
exec 9>/tmp/meownero-swarm-20260912-heavy.lock
# Yield rather than waiting behind another workload.
flock -n 9 || { echo 'Shared heavy lock busy; no process launched.' >&2; exit 75; }
awk '/MemAvailable/ { if ($2 < 5*1024*1024) exit 1 }' /proc/meminfo || {
  echo 'Less than 5 GiB available; no process launched.' >&2; exit 75;
}
cat /proc/meminfo > "$WORK/memory-before.txt"
docker ps --format '{{.Names}} {{.Status}}' > "$WORK/containers-before.txt"
docker image inspect "$IMAGE" --format '{{.Id}}' > "$WORK/BUILDER_IMAGE_ID"
sha256sum "$SRC/build/release/bin/monerod" > "$WORK/BINARY_SHA256"
[[ $(cut -d' ' -f1 "$WORK/BINARY_SHA256") == "$EXPECTED" ]] || {
  echo 'Daemon does not match accepted candidate.' >&2; exit 1;
}
git -C "$ROOT" rev-parse HEAD 'HEAD^{tree}' > "$WORK/REPO_REVISIONS"
git -C "$ROOT" status --short > "$WORK/REPO_STATUS"
git -C "$SRC" rev-parse HEAD 'HEAD^{tree}' > "$WORK/SOURCE_REVISIONS"
git -C "$SRC" diff --no-ext-diff --no-textconv --binary HEAD > "$WORK/SOURCE_OVERLAY.patch"
sha256sum "$WORK/SOURCE_OVERLAY.patch" > "$WORK/SOURCE_OVERLAY_SHA256"
sha256sum "$HERE/reproduce-f4.sh" "$HERE/devnet_probe.py" "$HERE/source_probe.py" \
  "$HERE/upstream.json" > "$WORK/INPUT_SHA256"
printf '%q ' bash "$0" "$P2POOL" "$SRC" "$WORK" > "$WORK/COMMAND"
printf '\n' >> "$WORK/COMMAND"
finish() {
  local code=$?
  trap - EXIT
  if docker inspect "$NAME" >/dev/null 2>&1; then
    docker inspect --format '{{json .State}}' "$NAME" > "$WORK/container-state.json"
    docker rm -f "$NAME" >/dev/null
  fi
  printf '%s\n' "$code" > "$WORK/run.exit"
  exit "$code"
}
trap finish EXIT
docker run --name "$NAME" --network none --memory 1g --memory-swap 1g --cpus 2 \
  --pids-limit 128 --cap-drop ALL --security-opt no-new-privileges --ulimit core=0 \
  --user "$(id -u):$(id -g)" -e PYTHONDONTWRITEBYTECODE=1 \
  -v "$P2POOL:/p2pool:ro" -v "$SRC:/src:ro" -v "$HERE:/harness:ro" \
  -v "$WORK:/work" "$IMAGE" timeout 240 sh -c \
  'python3 /harness/source_probe.py /p2pool /work && python3 /harness/devnet_probe.py --expected-reward 9000000000000' \
  2>&1 | tee "$WORK/run.log"
