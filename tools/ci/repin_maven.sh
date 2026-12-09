#!/usr/bin/env bash
# Usage: tools/ci/repin_maven.sh [with BAZEL set to the desired Bazel executable].
set -euo pipefail

root="$(git rev-parse --show-toplevel)"
BAZEL="${BAZEL:-bazel}"
pins="$(python3 "$root/tools/ci/maven_lock_guard.py" --list)"
while IFS=' ' read -r module hub; do
  (
    cd "$root/$module"
    printf 'Repinning %s @%s\n' "$module" "$hub"
    REPIN=1 "$BAZEL" run "@$hub//:pin"
  )
done <<< "$pins"
