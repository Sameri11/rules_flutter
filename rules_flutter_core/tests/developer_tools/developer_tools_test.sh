#!/usr/bin/env bash
set -euo pipefail
runfiles="${TEST_SRCDIR:?TEST_SRCDIR is not set}"
flutter="$runfiles/$1"
dart="$runfiles/$2"
fixture="$runfiles/$3"
export HOME="$TEST_TMPDIR/home"
export PUB_CACHE="$TEST_TMPDIR/pub_cache"
export FLUTTER_SUPPRESS_ANALYTICS=true
mkdir -p "$HOME" "$PUB_CACHE"

sdk_marker="$runfiles/_main/flutter_dev_tools/sdk_version.json"
sdk_version="$(python3 -c 'import os, sys; print(os.path.realpath(sys.argv[1]))' "$sdk_marker")"
sdk_root="$(dirname "$(dirname "$(dirname "$sdk_version")")")"
sdk_listing() {
  find "$sdk_root" -print | LC_ALL=C sort | shasum -a 256
}
before="$(sdk_listing)"
stamp="$TEST_TMPDIR/sdk-stamp"
touch "$stamp"

"$dart" --version
version_output="$("$flutter" --version --machine)"
flutter_root="$(python3 -c 'import json, sys; print(json.load(sys.stdin)["flutterRoot"])' <<< "$version_output")"
flutter_root="$(python3 -c 'import os, sys; print(os.path.realpath(sys.argv[1]))' "$flutter_root")"
if [[ "$flutter_root" != "$sdk_root" ]]; then
  echo "Flutter reported root $flutter_root; expected $sdk_root" >&2
  exit 1
fi
work="$TEST_TMPDIR/pub_fixture"
mkdir -p "$work"
cp "$fixture" "$work/pubspec.yaml"
(cd "$work" && "$dart" pub get --offline)

for blocked in upgrade downgrade channel precache update-packages build; do
  output="$TEST_TMPDIR/$blocked.out"
  if "$flutter" "$blocked" >"$output" 2>&1; then
    echo "flutter $blocked unexpectedly succeeded" >&2
    exit 1
  fi
  grep -F "flutter.sdk(version =" "$output" >/dev/null
  grep -F "bazel build" "$output" >/dev/null
done

for blocked in run drive install; do
  output="$TEST_TMPDIR/$blocked.out"
  if "$flutter" "$blocked" >"$output" 2>&1; then
    echo "flutter $blocked unexpectedly succeeded" >&2
    exit 1
  fi
  grep -F "flutter $blocked needs device artifacts" "$output" >/dev/null
  grep -F "host Flutter for running on a device" "$output" >/dev/null
done
output="$TEST_TMPDIR/test.out"
if "$flutter" test >"$output" 2>&1; then
  echo "flutter test unexpectedly succeeded" >&2
  exit 1
fi
grep -F "flutter test needs device artifacts" "$output" >/dev/null
grep -F "Use bazel test for tests" "$output" >/dev/null
output="$TEST_TMPDIR/flagged-run.out"
if "$flutter" -v -d x run >"$output" 2>&1; then
  echo "flutter -v -d x run unexpectedly succeeded" >&2
  exit 1
fi
grep -F "flutter run needs device artifacts" "$output" >/dev/null
output="$TEST_TMPDIR/flagged-build.out"
if "$flutter" -v -d x build apk >"$output" 2>&1; then
  echo "flutter -v -d x build unexpectedly succeeded" >&2
  exit 1
fi
grep -F "flutter.sdk(version =" "$output" >/dev/null

after="$(sdk_listing)"
if [[ "$before" != "$after" ]]; then
  echo "Flutter SDK file listing changed while running developer tools" >&2
  exit 1
fi
newer="$(find "$sdk_root" -newer "$stamp" -print)"
if [[ -n "$newer" ]]; then
  echo "Flutter SDK files changed after the test began:" >&2
  printf '%s\n' "$newer" >&2
  exit 1
fi
