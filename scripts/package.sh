#!/usr/bin/env bash
# Run after a successful build and test of this checkout.
set -euo pipefail
cd "$(dirname "$0")/.."
dest=$(mktemp -d)
mkdir -p "$dest/build" "$dest/notices/rattle"
cp build/{ffmpeg,ffprobe} "$dest/build/"
cp libavcodec/COPYING.* "$dest/notices/"
cp README.md VERIFICATION.md COMPATIBILITY.md BENCHMARKS.md THIRD_PARTY.md "$dest/"
if [[ -f LICENSE ]]; then cp LICENSE "$dest/"; fi
(
  cd "$RATTLE_HOME/rattle"
  cp LICENSE NOTICE "$dest/notices/rattle/"
  find library -type f \( -iname 'license*' -o -iname 'copying*' -o -iname 'NOTICE' -o -iname 'NOTICE.txt' \) \
    -exec cp --parents '{}' "$dest/notices/rattle/" \;
)
{
  git rev-parse HEAD
  ffmpeg -version
  "${BAZEL:-bazel}" --version
  sha256sum "$RATTLE_HOME/rattle/build/rattle" | cut -d' ' -f1
  cat "$RATTLE_HOME/TOOLCHAIN.json"
} > "$dest/provenance.txt"
(cd "$dest" && sha256sum build/{ffmpeg,ffprobe} > SHA256SUMS)
tar -czf build/rattle-ffmpeg-linux-x86_64.tar.gz -C "$dest" .
