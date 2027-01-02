# rules_flutter

[![CI](https://github.com/Sameri11/rules_flutter/actions/workflows/ci.yml/badge.svg)](https://github.com/Sameri11/rules_flutter/actions/workflows/ci.yml)

Bazel rules for building Flutter apps. Build Dart code and Flutter assets with
Bazel, then compose them with platform-native Bazel rules.

[Documentation](https://sameri11.github.io/rules_flutter/)

Android is currently the only supported app platform. This is a
community-maintained development preview, not affiliated with Google or the
Flutter project.

## Android quickstart

Install Bazel 9.2.0, Android SDK platform 36 and build-tools 36.0.0, and
Android NDK 28 or newer. Set `ANDROID_HOME` and `ANDROID_NDK_HOME`.
`flutter.sdk(version = "3.50.1")` provisions Flutter through Bazel; stable
Flutter 3.47.0 or newer is supported. Use host Flutter 3.50.1 for the
`flutter create` command.

Create the empty Android app:

```sh
flutter create --empty --org com.example --platforms android hello_bazel
cd hello_bazel
mkdir -p test
```

Copy these six files from [`tests/archive_consumer`](tests/archive_consumer/)
into the app, keeping the same paths: `.bazelversion`, `.bazelrc`,
`MODULE.bazel`, `BUILD.bazel`, `android/app/BUILD.bazel`, and
`test/widget_test.dart`. Keep the generated Android sources, `pubspec.yaml`,
and `pubspec.lock`.

Run the unsigned release build and the host widget suite:

```sh
bazel build //android/app:app_unsigned.apk
bazel test //:tests
```

Bazel updates `MODULE.bazel.lock` as needed. Review and commit it with
`pubspec.lock`. Later builds and tests use the same commands.

The optional Android device launch is experimental; it does not change the
supported release-build or widget-test steps above. Use an arm64-v8a device.
Replace `emulator-5554` with the device ID reported by
`bazel run @rules_flutter_core//flutter -- devices`. The
app greets you with `Hello World!`; after editing `lib/main.dart`, press `r` to
hot reload and `q` to quit.

```sh
bazel run @rules_flutter_core//flutter -- pub get
bazel run -c fastbuild --@rules_flutter_core//flutter:mode=debug //:run_android -- -d emulator-5554
```

## Guides

- [Install and configure the rules](docs/install.md)
- [Look up public rules, macros, providers, and labels](docs/api/README.md)
- [Run Dart and Flutter developer tools](docs/developer-tools.md)
- [Configure an Android app without plugins](docs/android-app.md)
- [Add Flutter plugins](docs/plugins.md)
- [Use path and Git dependencies or Pub workspaces](docs/pub-dependencies.md)
- [Configure recipes and Dart native assets](docs/native-assets.md)
- [Build and install Android variants](docs/android-builds.md)
- [Run Dart and Flutter host tests](docs/host-tests.md)
- [Run Android integration tests](docs/android-integration-tests.md)
- [Check supported versions and limitations](docs/compatibility.md)
- [See what changed in each version](CHANGELOG.md)
