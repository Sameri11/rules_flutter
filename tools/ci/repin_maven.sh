#!/usr/bin/env bash
# Usage: tools/ci/repin_maven.sh [with BAZEL set to the desired Bazel executable].
set -euo pipefail

root="$(git rev-parse --show-toplevel)"
BAZEL="${BAZEL:-bazel}"
pins="$(python3 "$root/tools/ci/maven_lock_guard.py" --list)"
while IFS=' ' read -r module hub lock_file; do
  (
    cd "$root/$module"
    case "$lock_file" in
      //:*) lock_path="${lock_file#//:}" ;;
      //*:* ) lock_path="${lock_file#//}"; lock_path="${lock_path/:/\/}" ;;
      *) printf 'Unsupported lock_file label: %s\n' "$lock_file" >&2; exit 1 ;;
    esac
    mkdir -p "$(dirname "$lock_path")"
    touch "$lock_path"
    printf 'Repinning %s @%s\n' "$module" "$hub"
    REPIN=1 "$BAZEL" run "@$hub//:pin"
  )
done <<< "$pins"
