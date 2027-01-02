# Changelog

## Unreleased

Nothing yet.

## v0.0.0

Rehearsal-only section.

## v0.1.0

Development preview, and the first versioned release. This is a
community-maintained project, not affiliated with Google or the Flutter project.

### What works

Android is the only supported app platform at this time.

- Android release and debug APKs, for `arm64-v8a`, `x86_64` and `armeabi-v7a`.
- Flutter SDK, engine artifacts and pub packages provisioned by Bazel from
  pinned downloads.
- Android plugins with Java, Kotlin or CMake code, path and Git dependencies,
  and pub workspaces.
- Unit and widget tests as Bazel tests, with goldens and sharding.
- Integration tests on an Android device or emulator.
- Experimental: running an app on a device with hot reload.

CI tests Bazel 9.2.0 and Flutter 3.50.1 on Linux x64 and macOS 15 arm64. Stable
Flutter 3.47.0 or newer is accepted.

### Limits

- No app bundles, profile builds or product flavors.
- Release APKs are unsigned. Sign them outside the build.
- The Android SDK and NDK must be installed on the machine.
- Plugins with custom build logic, or with Gradle dependencies the rules cannot
  read, need extra configuration by hand.

See [supported versions and limitations](https://sameri11.github.io/rules_flutter/compatibility/) for the full
list.
