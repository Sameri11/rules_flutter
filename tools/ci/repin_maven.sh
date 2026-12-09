#!/usr/bin/env bash
# Usage: tools/ci/repin_maven.sh [with BAZEL set to the desired Bazel executable].
set -euo pipefail

root="$(git rev-parse --show-toplevel)"
BAZEL="${BAZEL:-bazel}"
repin() {
  local module="$1"
  shift
  (
    cd "$root/$module"
    for hub in "$@"; do
      printf 'Repinning %s @%s\n' "$module" "$hub"
      REPIN=1 "$BAZEL" run "@$hub//:pin"
    done
  )
}

repin examples/no_plugins bazel_worker_maven rules_android_maven android_ide_common_30_1_3 flutter_maven
repin examples/demo_app bazel_worker_maven rules_android_maven android_ide_common_30_1_3 flutter_maven
repin examples/local_plugin bazel_worker_maven rules_android_maven android_ide_common_30_1_3 flutter_maven
repin examples/pub_plugins bazel_worker_maven rules_android_maven android_ide_common_30_1_3 flutter_maven flutter_maven_debug
repin rules_flutter_android rules_android_maven android_ide_common_30_1_3 bazel_worker_maven
repin tests/consumer bazel_worker_maven rules_android_maven android_ide_common_30_1_3 flutter_maven hand_wired_release hand_wired_debug plugin_maven
repin tests/namespace_dynamic bazel_worker_maven rules_android_maven android_ide_common_30_1_3
