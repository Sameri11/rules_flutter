#!/usr/bin/env bash
set -euo pipefail
repo_root="$(cd "$(dirname "$0")/../.." && pwd)"
mode="${BAZEL_LOCKFILE_MODE:-error}"

run_test() {
  local label="$1"
  shift
  if "$@"; then
    echo "DEVICE_TEST_PASS: $label"
  else
    echo "DEVICE_TEST_FAIL: $label" >&2
    adb logcat -d > "${GITHUB_WORKSPACE:-$repo_root}/${label// /_}_device_logcat.txt" || true
    return 1
  fi
}

cd "$repo_root/examples/demo_app"
run_test demo_app_sqlite \
  bazel test -c fastbuild --@rules_flutter_core//flutter:mode=debug \
    --lockfile_mode="$mode" --cache_test_results=no --test_output=all //:sqlite_device_test

cd "$repo_root/tests/consumer"
run_test standalone_link_alpha \
  bazel test -c opt --@rules_flutter_core//flutter:mode=release \
    --lockfile_mode="$mode" --cache_test_results=no \
    --android_platforms=@rules_android//:x86_64 --test_output=all \
    //standalone_link:alpha_device_test
