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
    --lockfile_mode="$mode" --cache_test_results=no --test_output=all //android/app:demo_app_sqlite_device_test_test

cd "$repo_root/tests/consumer"
run_link_fixture() {
  bazel build -c opt --@rules_flutter_core//flutter:mode=release \
    --lockfile_mode="$mode" --android_platforms=@rules_android//:x86_64 \
    //standalone_link:apk || return
  adb logcat -c || return
  adb install -r bazel-bin/standalone_link/apk_unsigned.apk || return
  adb shell monkey -p com.example.standalone_link 1 || return
  timeout 60 bash -c 'until adb logcat -d | grep -q STANDALONE_LINK_ALPHA=; do sleep 1; done'
}
run_test standalone_link_alpha run_link_fixture
