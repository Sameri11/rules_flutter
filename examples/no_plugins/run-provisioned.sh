#!/bin/bash
set -euo pipefail
# Supply the built launcher runfiles and APK from the same Bazel output base.
tools="${FLUTTER_TOOLS_RUNFILES:?set FLUTTER_TOOLS_RUNFILES}/_main/flutter_dev_tools"
export FLUTTER_ROOT="$(dirname "$(dirname "$(dirname "$(realpath "$tools/sdk_version.json")")")")"
export FLUTTER_ALREADY_LOCKED=true
cd "$(dirname "$0")"
exec "$tools/dart" --packages="$tools/flutter_tools_package_config.json" "$tools/flutter_tools.snapshot" --no-version-check run --no-pub "--use-application-binary=${FLUTTER_APP_BINARY:?set FLUTTER_APP_BINARY}" "$@"
