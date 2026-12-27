#!/usr/bin/env bash
# Install the community build of upstream 3237c1496bb7566637d2bacf51c67d8c984d4e56.
set -euo pipefail
test "$(uname -sm)" = 'Linux x86_64' && grep -qw avx2 /proc/cpuinfo || {
  echo "Rattle requires Linux x86-64 with AVX2" >&2
  exit 1
}
dest=${1:?supply a directory for the toolchain}
bazel=$(cat "$(dirname "$0")/../.bazelversion")
mkdir -p "$dest"
cd "$dest"
fetch() {
  if ! test -f "$1"; then
    curl -fsSL --retry 3 "$2" -o "$1.part"
    mv "$1.part" "$1"
  fi
  echo "$3  $1" | sha256sum -c -
}
fetch bazel "https://releases.bazel.build/$bazel/release/bazel-$bazel-linux-x86_64" \
  7f775b54bbec487efaf0f49ccda1d2ed02cd34f582edfdd6aeeec76e39ef585c
chmod +x bazel
archive=rattle-0.2.0-linux-x86_64.tar.gz
fetch "$archive" "https://github.com/rattle-tools/rattle-toolchain/releases/download/v0.2.0/$archive" \
  a6bd5c569f2d0d807fcdf1638fa00a08abf07a3fa051013fc587f759c2a55da7
tar xzf "$archive"
echo "f33002fbf311d44a0c1d4df229dbcbed5bdb06e401a992fb12f615fdc35747e0  rattle-0.2.0-linux-x86_64/rattle/build/rattle" | sha256sum -c -
printf 'export BAZEL=%q RATTLE_HOME=%q\n' "$PWD/bazel" "$PWD/rattle-0.2.0-linux-x86_64"
