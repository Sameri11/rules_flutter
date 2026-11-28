# Developer tools

The core module exposes the provisioned SDK through two `bazel run` targets:

- `bazel run @rules_flutter_core//flutter -- <args>` runs Flutter's CLI.
- `bazel run @rules_flutter_core//flutter:dart -- <args>` runs Dart.

Both resolve the SDK from the registered Flutter toolchain. Select its version
with `flutter.sdk(version = "…")` in `MODULE.bazel`. To use another registered
SDK for one command, pass `--extra_toolchains=<toolchain-label>` to Bazel. The
wrapper runs from `BUILD_WORKING_DIRECTORY` when Bazel sets it and forwards
arguments, stdin, and the tool's exit status.

The wrapper supports these Flutter commands:

- `flutter analyze`, `flutter devices`, and `flutter gen-l10n`;
- `flutter pub get`, `flutter pub upgrade`, `flutter pub outdated`,
  `flutter pub add`, `flutter pub remove`, and `flutter pub deps`;
- `flutter attach --debug-url=<device-vm-service-url>` to an app already
  running on a device.

`flutter run`, `flutter drive`, and `flutter install` are not yet supported by
the wrapper because the provisioned SDK does not include the device artifacts
they need. Use host Flutter for device operations for now.

`bazel test` owns test execution; Flutter's test command is not a supported
workflow here.

To attach to an app started outside the wrapper, such as a Bazel-built APK
installed with `adb install`, supply the VM-service URL announced by the device:

```sh
bazel run @rules_flutter_core//flutter -- attach -d <id> --debug-url=http://127.0.0.1:<device-port>/<auth-code>/
```

Use the **device VM-service port** from the announced URL, not a host port
created by manually forwarding the service; Flutter performs its own forwarding.

The Dart wrapper also supports `dart analyze`, `dart format`, `dart devtools`,
`dart pub get`, `dart pub upgrade`, `dart pub outdated`, `dart pub add`,
`dart pub remove`, `dart pub deps`, and `dart run build_runner build`.

The wrapper rejects `upgrade`, `downgrade`, `channel`, `precache`,
`update-packages`, and `build`. These commands update or replace the SDK or
conflict with Bazel's build graph. Select another version with
`flutter.sdk(version = "…")` in `MODULE.bazel`; use `bazel build` for app builds.

The wrapper also rejects `test`, which could download missing device artifacts
into the SDK. Use `bazel test` for tests.

The wrappers do not create a workspace. Use host `flutter create` before
adopting Bazel rules in a new project. Host Flutter is also needed for device
operations (`run`, `drive`, `install`) and IDE setup; see [installation](install.md).
