#!/usr/bin/env bash
set -euo pipefail

group=""
group_files=0
group_count=0

for arg in "$@"; do
  case "$arg" in
    --*)
      if [[ -n "$group" && "$group_files" -eq 0 ]]; then
        echo "no shared libraries for $group" >&2
        exit 1
      fi
      group="$arg"
      group_files=0
      group_count=$((group_count + 1))
      ;;
    *)
      for file in $arg; do
        case "$file" in
          *.so) ;;
          *)
            echo "non-.so engine_libs entry for $group: $file" >&2
            exit 1
            ;;
        esac
        group_files=$((group_files + 1))
      done
      ;;
  esac
done

if [[ "$group_count" -ne 6 || "$group_files" -eq 0 ]]; then
  echo "expected shared-library files for all six ABI/mode groups" >&2
  exit 1
fi
