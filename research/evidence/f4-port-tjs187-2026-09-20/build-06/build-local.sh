#!/usr/bin/env bash
# Full local-only P2Pool port build. Dependencies must already be pinned/fetched.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
SRC=$(realpath "${1:?patched full source required}")
OUT=$(realpath -m "${2:?new receipt directory required}")
if [[ ${MEOWNERO_F4_BUILD_SNAPSHOT:-} != "$OUT" ]]; then
  mkdir -m 700 "$OUT"
  cp "$HERE/build-local.sh" "$HERE/test-profile.py" "$HERE/test-template-rollback.py" "$HERE/source_probe.py" "$HERE/test-profile-admission.py" "$OUT/"
  export MEOWNERO_F4_BUILD_SNAPSHOT="$OUT"
  exec bash "$OUT/build-local.sh" "$SRC" "$OUT"
fi
exec 9>/tmp/meownero-swarm-20260912-heavy.lock
flock -n 9 || { echo 'Heavy lock busy'; exit 75; }
awk '/MemAvailable/ { if ($2 < 5*1024*1024) exit 1 }' /proc/meminfo
cat /proc/meminfo > "$OUT/memory-before.txt"
IMAGE=sha256:10a15debf7142412a29cb4cd77fd1bdfa6081b24b94a867b3c19e62ec7061c3e
NAME=meow-p2pool-build-$$
git -C "$SRC" rev-parse HEAD > "$OUT/SOURCE_HEAD"
git -C "$SRC" diff --binary > "$OUT/PROFILE.patch"
git -C "$SRC" submodule status > "$OUT/SUBMODULES"
printf '%s\n' "$IMAGE" > "$OUT/BUILDER_IMAGE_ID"
sha256sum "$HERE/build-local.sh" "$HERE/test-profile.py" "$HERE/test-template-rollback.py" "$HERE/source_probe.py" "$HERE/test-profile-admission.py" > "$OUT/HARNESS_SHA256"
finish() {
  local code=$?
  trap - EXIT
  docker inspect --format '{{json .State}}' "$NAME" > "$OUT/container-state.json" || true
  docker rm -f "$NAME" >/dev/null 2>&1 || true
  printf '%s\n' "$code" > "$OUT/build.exit"
  exit "$code"
}
trap finish EXIT
docker run --name "$NAME" --network none --memory 4g --memory-swap 4g --cpus 2 \
  --pids-limit 256 --cap-drop ALL --security-opt no-new-privileges --ulimit core=0 \
  --user "$(id -u):$(id -g)" -e PYTHONDONTWRITEBYTECODE=1 -v "$SRC:/src" -v "$HERE:/harness:ro" -v "$OUT:/receipts" -w /src "$IMAGE" \
  timeout 1800 sh -ec '
    cmake -S external/src/libuv -B build-deps/uv -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=OFF -DLIBUV_BUILD_SHARED=OFF
    cmake --build build-deps/uv -j1
    cmake -S external/src/curl -B build-deps/curl -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=OFF -DBUILD_CURL_EXE=OFF -DBUILD_TESTING=OFF -DBUILD_LIBCURL_DOCS=OFF -DBUILD_MISC_DOCS=OFF -DCURL_USE_OPENSSL=OFF -DCURL_USE_LIBSSH2=OFF -DCURL_USE_LIBPSL=OFF -DCURL_ZLIB=OFF -DCURL_BROTLI=OFF -DCURL_ZSTD=OFF -DUSE_LIBIDN2=OFF -DUSE_NGHTTP2=OFF -DHTTP_ONLY=ON
    cmake --build build-deps/curl -j1
    cmake -S . -B build-local -DCMAKE_BUILD_TYPE=Release -DWITH_LTO=OFF -DWITH_UPNP=OFF -DWITH_GRPC=OFF -DWITH_TLS=OFF -DWITH_MERGE_MINING_DONATION=OFF -DUV_INCLUDE_DIR=/src/external/src/libuv/include -DUV_LIBRARY=/src/build-deps/uv/libuv.a -DUV_LIBRARY_DEBUG=/src/build-deps/uv/libuv.a -DCURL_INCLUDE_DIR=/src/external/src/curl/include -DCURL_LIBRARY=/src/build-deps/curl/lib/libcurl.a -DCURL_LIBRARY_DEBUG=/src/build-deps/curl/lib/libcurl.a
    cmake --build build-local -j1
    c++ -shared -o build-local/librandomx.so -Wl,--whole-archive build-local/external/src/RandomX/librandomx.a -Wl,--no-whole-archive -pthread
    python3 /harness/test-profile.py /src /receipts/profile-unit
    python3 /harness/test-template-rollback.py /src /receipts/template-rollback
    python3 /harness/test-profile-admission.py /src/build-local/p2pool /receipts/admission
  ' \
  2>&1 | tee "$OUT/build.log"
sha256sum "$SRC/build-local/p2pool" > "$OUT/BINARY_SHA256"
