#!/usr/bin/env bash
set -u
repo_root="$(cd "$(dirname "$0")/../.." && pwd)" || exit 1
cd "$repo_root/examples/pub_plugins" || exit 1

status=1
for attempt in 1 2; do
  if bazel test -c fastbuild --@rules_flutter_core//flutter:mode=debug \
      --lockfile_mode="${BAZEL_LOCKFILE_MODE:-error}" --test_output=all \
      //android/app:pub_plugins_smoke_integration_test \
      //android/app:permissions_permissions_granted_test \
      //android/app:permissions_permissions_ungranted_test; then
    status=0
    break
  fi
  echo "attempt $attempt failed" >&2
done

if [ "$status" -eq 0 ]; then
  python3 "$repo_root/tools/ci/run_pub_plugins_run.py" || status=$?
fi
if [ "$status" -eq 0 ]; then
  python3 "$repo_root/tools/ci/run_pub_plugins_watch.py" || status=$?
fi
if [ "$status" -ne 0 ]; then
  adb logcat -d > "${GITHUB_WORKSPACE:-$repo_root}/pub_plugins_device_logcat.txt" || true
fi
exit "$status"
