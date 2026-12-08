#!/usr/bin/env bash
set -u
repo_root="$(cd "$(dirname "$0")/../.." && pwd)" || exit 1
cd "$repo_root/examples/pub_plugins" || exit 1

status=1
for attempt in 1 2; do
  if bazel test -c fastbuild --@rules_flutter_core//flutter:mode=debug \
      --lockfile_mode="${BAZEL_LOCKFILE_MODE:-error}" --test_output=all \
      //android/app:pub_plugins_smoke_integration_test; then
    status=0
    break
  fi
  echo "attempt $attempt failed" >&2
done

if [ "$status" -eq 0 ]; then
  status=1
  if bazel build -c fastbuild --@rules_flutter_core//flutter:mode=debug \
      --lockfile_mode="${BAZEL_LOCKFILE_MODE:-error}" //android/app:permissions; then
    apk_outputs="$(bazel cquery -c fastbuild --@rules_flutter_core//flutter:mode=debug \
      --lockfile_mode="${BAZEL_LOCKFILE_MODE:-error}" --output=files //android/app:permissions)"
    apks="$(printf '%s\n' "$apk_outputs" | awk -F/ '$NF == "permissions.apk"')"
    if [ "$(printf '%s\n' "$apks" | awk 'NF { count++ } END { print count+0 }')" -ne 1 ]; then
      echo "expected exactly one permissions.apk output" >&2
      exit 1
    fi
    apk="$apks"
    for attempt in 1 2; do
      # Seed old app data and grants to exercise the clean-start uninstall.
      if ! adb install -g "$apk" ||
          ! adb shell "run-as com.example.pub_plugins sh -c 'mkdir -p app_flutter && printf stale > app_flutter/previous-run'"; then
        echo "failed to seed permission fixture" >&2
        break
      fi
      if bazel test -c fastbuild --@rules_flutter_core//flutter:mode=debug \
          --lockfile_mode="${BAZEL_LOCKFILE_MODE:-error}" --cache_test_results=no --test_output=all \
          //android/app:permissions_permissions_ungranted_test &&
          bazel test -c fastbuild --@rules_flutter_core//flutter:mode=debug \
            --lockfile_mode="${BAZEL_LOCKFILE_MODE:-error}" --cache_test_results=no --test_output=all \
            //android/app:permissions_permissions_granted_test; then
        status=0
        break
      fi
      echo "attempt $attempt failed" >&2
    done
  fi
fi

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
