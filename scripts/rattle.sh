#!/bin/bash
# Builds, proves and tests the tools with Rattle.
#
#   scripts/rattle.sh build            proves both programs, and writes build/ffmpeg and build/ffprobe
#   scripts/rattle.sh prove            proves only libavproved, which has contracts
#   scripts/rattle.sh test [NAME...]   builds, then compares with the FFmpeg that is installed
#   scripts/rattle.sh bazel ARGS...    any other command
#
# RATTLE_HOME is a checkout of github.com/anthropics/rattle whose rattle/build/rattle exists. Its
# README says how to get that. BAZEL is the Bazel to use, whose version is in .bazelversion.

set -euo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
cd "$here"

bazel() {
  local command=$1
  shift
  if [ ! -x "${RATTLE_HOME:-}/rattle/build/rattle" ]; then
    echo "error: set RATTLE_HOME to a checkout of Rattle that has rattle/build/rattle" >&2
    exit 2
  fi
  # BAZEL_STARTUP and BAZEL_FLAGS are lists of more options.
  # shellcheck disable=SC2086
  command "${BAZEL:-bazel}" ${BAZEL_STARTUP:-} "$command" ${BAZEL_FLAGS:-} \
    --override_module=rattle="$(realpath "$RATTLE_HOME/rattle")" "$@"
}

build() {
  bazel build //fftools/ffmpeg //fftools/ffprobe
  mkdir -p build
  install -m 755 bazel-bin/fftools/ffmpeg/ffmpeg bazel-bin/fftools/ffprobe/ffprobe build/
}

case "${1:-}" in
  build) build ;;
  prove) bazel build //libavproved:avproved ;;
  primitives) bazel build //tests/primitives && bazel-bin/tests/primitives/primitives ;;
  test)
    build
    bazel build //tests/primitives
    bazel-bin/tests/primitives/primitives
    python3 tests/output_safety.py build/ffmpeg
    python3 tests/interop.py build
    python3 tests/conformance.py build
    python3 tests/compare.py --ours build "${@:2}"
    ;;
  bazel) bazel "${@:2}" ;;
  *)
    sed -n '2,/^$/s/^# \{0,1\}//p' "$here/scripts/rattle.sh" >&2
    exit 2
    ;;
esac
