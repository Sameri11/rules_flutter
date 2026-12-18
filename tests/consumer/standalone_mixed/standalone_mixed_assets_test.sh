#!/usr/bin/env bash
set -euo pipefail

android=$1
fake=$2
hand_written=$3

fail() {
  echo "FAIL: $*" >&2
  exit 1
}

for tree in "$android" "$fake"; do
  for file in assets/standalone-marker.txt packages/hook_package/assets/hook_package_marker.txt AssetManifest.bin FontManifest.json NOTICES.Z; do
    [[ -f "$tree/$file" ]] || fail "$tree is missing $file"
  done
done

diff -r "$fake" "$hand_written" >/dev/null || fail "the hand-written fake bundle differs from the core's"

neutral_files() {
  (cd "$1" && find -L . -type f ! -path './shaders/*' ! -name NativeAssetsManifest.json | LC_ALL=C sort)
}
[[ "$(neutral_files "$android")" == "$(neutral_files "$fake")" ]] || fail "the platform-neutral file sets differ"
while IFS= read -r relative; do
  cmp -s "$android/$relative" "$fake/$relative" || fail "$relative differs between platforms"
done < <(neutral_files "$android")

android_manifest="$(find "$android" -path '*/flutter_assets/NativeAssetsManifest.json' -print -quit)"
fake_manifest="$(find "$fake" -path '*/flutter_assets/NativeAssetsManifest.json' -print -quit)"
[[ -n "$android_manifest" ]] || fail "android manifest is missing"
[[ -n "$fake_manifest" ]] || fail "fake manifest is missing"
grep -q '"native-assets":{}' "$android_manifest" || fail "android manifest unexpectedly contains native assets"
grep -q 'package:hook_package/fake.dart' "$fake_manifest" || fail "fake manifest is missing its native asset"
grep -q 'libfake.so' "$fake_manifest" || fail "fake manifest is missing its native library"
[[ -f "$android/shaders/stretch_effect.frag" ]] || fail "android is missing its stretch_effect shader"
[[ ! -e "$fake/shaders/stretch_effect.frag" ]] || fail "the fake bundle compiled a shader its descriptor does not list"
for tree in "$android" "$fake"; do
  [[ -s "$tree/shaders/ink_sparkle.frag" ]] || fail "$tree is missing its ink_sparkle shader"
done
! cmp -s "$android/shaders/ink_sparkle.frag" "$fake/shaders/ink_sparkle.frag" || fail "ink_sparkle is identical, so the fake platform's shader arguments were not used"
echo "OK: standalone bundles for android and fake from one core"
