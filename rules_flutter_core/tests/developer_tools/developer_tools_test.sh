#!/usr/bin/env bash
set -euo pipefail
runfiles="${TEST_SRCDIR:?TEST_SRCDIR is not set}"
flutter="$runfiles/$1"
dart="$runfiles/$2"
fixture="$runfiles/$3"
tools_config="$runfiles/$4"
export HOME="$TEST_TMPDIR/home"
export PUB_CACHE="$TEST_TMPDIR/pub_cache"
export FLUTTER_SUPPRESS_ANALYTICS=true
mkdir -p "$HOME" "$PUB_CACHE"

sdk_marker="$runfiles/_main/flutter_dev_tools/sdk_version.json"
sdk_version="$(python3 -c 'import os, sys; print(os.path.realpath(sys.argv[1]))' "$sdk_marker")"
sdk_root="$(dirname "$(dirname "$(dirname "$sdk_version")")")"
case "$(uname -s)" in
  Darwin) host=darwin-x64 ;;
  Linux) host=linux-x64 ;;
  *) echo "Unsupported host for cache entry test" >&2; exit 1 ;;
esac
test -d "$sdk_root/bin/cache/artifacts/engine/fake-release/$host"
test "$(cat "$sdk_root/bin/cache/fake-platform.stamp")" = "$(cat "$sdk_root/bin/cache/engine.stamp")"
if [[ -w "$sdk_root/bin/cache" ]]; then
  echo "SDK cache should be sealed" >&2
  exit 1
fi
sdk_listing() {
  find "$sdk_root" -print | LC_ALL=C sort | shasum -a 256
}
before="$(sdk_listing)"
stamp="$TEST_TMPDIR/sdk-stamp"
touch "$stamp"
python3 - "$sdk_root" "$tools_config" <<'PY'
import json
import os
import sys
from urllib.parse import unquote, urlparse

root, expected = sys.argv[1:]
link = os.path.join(root, "packages/flutter_tools/.dart_tool/package_config.json")
assert os.path.islink(link), f"not a symlink: {link}"
assert os.path.realpath(link) == os.path.realpath(expected), f"wrong config target: {link}"
with open(link) as config:
    packages = json.load(config)["packages"]
assert packages, "empty tools package config"
for package in packages:
    uri = urlparse(package["rootUri"])
    assert not uri.scheme and not uri.netloc, f"non-relative rootUri: {package}"
    path = os.path.join(os.path.dirname(link), unquote(uri.path), "pubspec.yaml")
    assert os.path.isfile(path), f"missing pubspec: {package['name']}: {path}"
PY

check_sdk_tree() {
  status=$?
  trap - EXIT
  after="$(sdk_listing)"
  if [[ "$before" != "$after" ]]; then
    echo "Flutter SDK file listing changed while running developer tools" >&2
    status=1
  fi
  newer="$(find "$sdk_root" -newer "$stamp" -print)"
  if [[ -n "$newer" ]]; then
    echo "Flutter SDK files changed after the test began:" >&2
    printf '%s\n' "$newer" >&2
    status=1
  fi
  exit "$status"
}
trap check_sdk_tree EXIT

if FLUTTER_ROOT="$sdk_root" FLUTTER_ALREADY_LOCKED=true \
    "$dart" --packages="$tools_config" "$runfiles/_main/flutter_dev_tools/flutter_tools.snapshot" \
    --no-version-check precache --android >"$TEST_TMPDIR/precache.out" 2>&1; then
  echo "A cache download unexpectedly succeeded" >&2
  exit 1
fi
if ! grep -Ei 'permission denied|failed to create (a )?directory|read-only' "$TEST_TMPDIR/precache.out" >/dev/null; then
  cat "$TEST_TMPDIR/precache.out" >&2
  exit 1
fi

"$dart" --version
version_output="$("$flutter" --version --machine)"
flutter_root="$(python3 -c 'import json, sys; print(json.load(sys.stdin)["flutterRoot"])' <<< "$version_output")"
flutter_root="$(python3 -c 'import os, sys; print(os.path.realpath(sys.argv[1]))' "$flutter_root")"
if [[ "$flutter_root" != "$sdk_root" ]]; then
  echo "Flutter reported root $flutter_root; expected $sdk_root" >&2
  exit 1
fi
"$flutter" devices --machine >"$TEST_TMPDIR/devices.json"
work="$TEST_TMPDIR/pub_fixture"
mkdir -p "$work"
cp "$fixture" "$work/pubspec.yaml"
(cd "$work" && "$dart" pub get --offline)

for blocked in upgrade downgrade channel precache update-packages build assemble; do
  output="$TEST_TMPDIR/$blocked.out"
  if "$flutter" "$blocked" >"$output" 2>&1; then
    echo "flutter $blocked unexpectedly succeeded" >&2
    exit 1
  fi
  grep -F "flutter.sdk(version =" "$output" >/dev/null
  grep -F "bazel build" "$output" >/dev/null
done

for blocked in drive install widget-preview; do
  output="$TEST_TMPDIR/$blocked.out"
  if "$flutter" "$blocked" >"$output" 2>&1; then
    echo "flutter $blocked unexpectedly succeeded" >&2
    exit 1
  fi
  grep -F "flutter $blocked can download device or web artifacts" "$output" >/dev/null
  grep -F "Use host Flutter for this command for now" "$output" >/dev/null
done
output="$TEST_TMPDIR/run.out"
if "$flutter" run >"$output" 2>&1; then
  echo "flutter run unexpectedly succeeded" >&2
  exit 1
fi
grep -F "declare a flutter_run target and use bazel run" "$output" >/dev/null
output="$TEST_TMPDIR/attach.out"
status=0
"$flutter" attach --debug-url=http://127.0.0.1:1234/ >"$output" 2>&1 || status=$?
test "$status" -eq 2
grep -F "flutter attach is not supported: the source tree lacks Bazel-generated Dart and the BUILD's Dart defines." "$output" >/dev/null
output="$TEST_TMPDIR/test.out"
if "$flutter" test >"$output" 2>&1; then
  echo "flutter test unexpectedly succeeded" >&2
  exit 1
fi
grep -F "flutter test can download device or web artifacts" "$output" >/dev/null
grep -F "Use bazel test for tests" "$output" >/dev/null
expect_run_rejected() {
  local name="$1"
  shift
  output="$TEST_TMPDIR/$name.out"
  if "$flutter" "$@" run >"$output" 2>&1; then
    echo "flutter $* run unexpectedly succeeded" >&2
    exit 1
  fi
  grep -F "declare a flutter_run target and use bazel run" "$output" >/dev/null
}
expect_run_rejected wrap-column --wrap-column 100
expect_run_rejected device-id-separated -d x
expect_run_rejected device-id-grouped-separated -vd x
expect_run_rejected device-id-attached -dx
expect_run_rejected device-id-attached-ending-d -dx9d
expect_run_rejected device-id-grouped-attached-ending-d -vdx9d
expect_run_rejected device-id-attached-name -dandroid
expect_run_rejected verbose-device-id-separated -v -d x
output="$TEST_TMPDIR/flagged-build.out"
if "$flutter" -v -d x build apk >"$output" 2>&1; then
  echo "flutter -v -d x build unexpectedly succeeded" >&2
  exit 1
fi
grep -F "flutter.sdk(version =" "$output" >/dev/null

