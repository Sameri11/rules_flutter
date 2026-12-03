#!/usr/bin/env bash
set -euo pipefail
runfiles="${TEST_SRCDIR:?}"
dart="$runfiles/$1"
probe="$runfiles/$2"
marker="$runfiles/_main/flutter_dev_tools/sdk_version.json"
version="$(python3 -c 'import os,sys; print(os.path.realpath(sys.argv[1]))' "$marker")"
sdk="$(dirname "$(dirname "$(dirname "$version")")")"
"$dart" --packages="$sdk/packages/flutter_tools/.dart_tool/package_config.json" "$probe" "$sdk"
