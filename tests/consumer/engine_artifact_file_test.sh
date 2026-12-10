#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 1 ]]; then
  echo "expected exactly one downloaded artifact, got $#" >&2
  exit 1
fi
if [[ ! "$1" =~ flutter_embedding_debug-1\.0\.0-[[:xdigit:]]{40}\.pom$ ]]; then
  echo "unexpected artifact path: $1" >&2
  exit 1
fi
grep -q '<packaging>jar</packaging>' "$1"
