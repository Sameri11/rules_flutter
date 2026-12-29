#!/usr/bin/env bash
set -euo pipefail

root="$(cd "$(dirname "$0")/../.." && pwd)"
fixture="$root/tests/archive_consumer"
mode="${1:?usage: archive_consumer_check.sh checked|fresh}"
work="$(mktemp -d "${RUNNER_TEMP:-${TMPDIR:-/tmp}}/archive-consumer.XXXXXX")"
cleanup() {
  if [[ -n "${fresh_root:-}" ]]; then rm -rf "$fresh_root"; fi
  rm -rf "$work"
}
trap cleanup EXIT

if [[ "$mode" == fresh ]]; then
  command -v flutter >/dev/null
  fresh_root="$work/fresh"
  mkdir -p "$fresh_root"
  flutter create --empty --org com.example --platforms android "$fresh_root/hello_bazel"
  app="$fresh_root/hello_bazel"
  for path in .bazelversion .bazelrc MODULE.bazel BUILD.bazel android/app/BUILD.bazel test/widget_test.dart; do
    mkdir -p "$app/$(dirname "$path")"
    cp "$fixture/$path" "$app/$path"
  done
elif [[ "$mode" == checked ]]; then
  app="$fixture"
else
  echo "unknown mode: $mode" >&2
  exit 2
fi

cd "$app"
if [[ "$mode" == fresh && -e MODULE.bazel.lock ]]; then
  echo "fresh app unexpectedly has a MODULE.bazel.lock" >&2
  exit 1
fi
if [[ "$mode" == checked && ! -e MODULE.bazel.lock ]]; then
  echo "checked app is missing MODULE.bazel.lock" >&2
  exit 1
fi
shasum -a 256 pubspec.lock MODULE.bazel
bazel() {
  command bazel --nohome_rc --remote_cache= --remote_executor= \\
    --remote_upload_local_results=false --remote_accept_cached=false "$@"
}
reject() {
  local log="$work/$1.log" expected="$2" rc=0
  shift 2
  "$@" >"$log" 2>&1 || rc=$?
  if [[ "$rc" -ne "$expected" ]]; then
    tail -50 "$log"
    echo "expected exit $expected, got $rc" >&2
    exit 1
  fi
}

if [[ "$mode" == fresh ]]; then
  bazel build //android/app:app_unsigned.apk
  bazel test //:tests
else
  lock_mode="${BAZEL_LOCKFILE_MODE:-error}"
  bazel build //android/app:app_unsigned.apk "--lockfile_mode=$lock_mode"
  bazel test //:tests "--lockfile_mode=$lock_mode"
fi

bazel build //android/app:app_unsigned.apk --lockfile_mode=error
shasum -a 256 bazel-bin/android/app/app_unsigned.apk
bazel build //android/app:app -c fastbuild --@rules_flutter_core//flutter:mode=debug --lockfile_mode=error
shasum -a 256 bazel-bin/android/app/app.apk
suite=(test //:tests --lockfile_mode=error --nocache_test_results --test_output=errors)
bazel "${suite[@]}"
cp test/widget_test.dart "$work/widget_test.dart"
restore_test() { cp "$work/widget_test.dart" test/widget_test.dart; }
trap 'restore_test; cleanup' EXIT
perl -0pi -e 's/Hello World!/Goodbye World!/g' test/widget_test.dart
reject negative 3 bazel "${suite[@]}"
grep -F 'the app greets the user' "$work/negative.log"
grep -F 'Found 0 widgets with text "Goodbye World!"' "$work/negative.log"
restore_test
trap cleanup EXIT
bazel "${suite[@]}"
python3 - "$root" <<'PY'
import sys
from pathlib import Path
sys.path.insert(0, str(Path(sys.argv[1]) / "tools/ci"))
import committed_lock_guard as guard
lock = Path("MODULE.bazel.lock")
violations = guard.check_lock(str(lock), lock.read_text())
if violations:
    raise SystemExit("\n".join(violations))
PY
