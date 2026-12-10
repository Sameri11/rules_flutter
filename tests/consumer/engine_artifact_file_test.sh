#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 1 ]]; then
  echo "expected exactly one downloaded artifact, got $#" >&2
  exit 1
fi
case "$1" in
  */flutter_embedding_debug-1.0.0-*.pom) ;;
  *) echo "unexpected artifact path: $1" >&2; exit 1 ;;
esac
grep -q '<packaging>jar</packaging>' "$1"
