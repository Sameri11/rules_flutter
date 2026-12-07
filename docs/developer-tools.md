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
  `flutter pub add`, `flutter pub remove`, and `flutter pub deps`.

The plain wrapper rejects `run` and `attach`; use the run target below. It also
rejects `drive`, `install`, and `widget-preview`; use host Flutter for those.

## Run an app

In the package containing `pubspec.yaml`, declare a run target for the
deployable emitted by `flutter_android_app`:

```starlark
load("@rules_flutter_core//flutter:defs.bzl", "flutter_run")

flutter_run(name = "run_android", app = "//android/app:app_deployable")
```

For a hand-written Android binary, declare the deployable explicitly:

```starlark
load("@rules_flutter_android//flutter:defs.bzl", "flutter_android_deployable")

flutter_android_deployable(name = "app_deployable", app = ":app", core = "//:core")
```

Another platform adds its own deployable and `run_<platform>` target.

Run `bazel run @rules_flutter_core//flutter -- pub get` in that package first.
Then run `bazel run -c fastbuild --@rules_flutter_core//flutter:mode=debug
//:run_android -- -d <device-id>`. Additional flags after `--` go to Flutter. Debug
supports hot reload and restart; release uses `-c opt` and release mode. Set
`args` for default Flutter flags.

In debug mode, the run target compiles from a source overlay under the Bazel
output base so its entrypoint, defines and generated Dart match the debug
kernel.
Flutter's built-in `FLUTTER_*` defines are populated during run but remain empty
in the Bazel kernel. The launcher prints the overlay path; `bazel clean --expunge` or
deleting that directory resets it.

The APK must include the device's native ABI. Under ABI translation, such as an
`arm64-v8a` APK on an `x86_64` emulator, `flutter run` can wait indefinitely for
the app's VM service.

### Watch mode

Install [ibazel](https://github.com/bazelbuild/bazel-watcher); watch mode has
been tested with v0.33.0. Add a configuration to the workspace `.bazelrc`:

```bazelrc
build:flutter_debug --@rules_flutter_core//flutter:mode=debug
```

Then start the app on a device:

```sh
ibazel run --config=flutter_debug --compilation_mode=fastbuild //:run_android -- -d <device-id>
```

Flutter owns the terminal: use `r` for hot reload, `R` for hot restart, and
`q` to quit Flutter. ibazel v0.33.0 keeps watching after `q` but does not start
Flutter again; press Ctrl-C twice to stop it, then run it again. While Flutter
owns the foreground, Ctrl-C first stops Flutter; two more presses stop the
watcher.

| Change | Watch status |
|---|---|
| Dart source, an asset, or a pure-Dart package | No status; use Flutter's reload or restart as needed. |
| Generated Dart rebuilt | `generated Dart rebuilt: press r to reload` |
| A plugin added or removed, plugin native code, Android code, manifest, resources, or a native library | `native change built: stop the watcher (Ctrl-C) and run it again to reinstall` |
| SDK or run configuration | `configuration changed: stop the watcher (Ctrl-C) and run it again to restart` |

If the platform cannot supply a native fingerprint, every successful rebuild
prints the restart line. Failed builds leave the running session alone.
Flutter compiles reloads from the source workspace independently of Bazel's
build pipeline; a successful Bazel rebuild is not itself a hot reload.

`flutter_run` is a macro that adds ibazel's notification tag. Use the public
`flutter_run_rule` with the same attributes instead if you want ibazel's normal
restart-on-build behavior. Flutter's keys are unavailable in that mode; every
rebuild restarts and reinstalls the app.

## SDK cache

The provisioned SDK's cache directories are now read-only. An unexpected
Flutter download fails with a permission error instead of modifying the Bazel
repository. If a new SDK release needs entries not yet supplied by the rules,
the root module can temporarily opt out with
`flutter.sdk(version = "…", unsafe_writable_cache = True)`, or a machine can
pass `--repo_env=RULES_FLUTTER_UNSAFE_WRITABLE_CACHE=1`. Either change refetches
the SDK. Each wrapper and run command warns while the cache is writable:
downloads are unpinned and can cause refetches or race concurrent builds.

Platform rulesets contribute cache checks with `flutter.cache_entry(directories
= [...], stamps = [...])` on the core extension. Directory paths are relative
to `bin/cache` and `{host}` expands to the engine host directory. Each stamp
contains the pinned engine revision. Deployable rules return the public core
`FlutterDeployInfo(artifact = <File>, run_sources = <FlutterRunSourcesInfo>)`;
`flutter_run` uses these for the prebuilt application and its source inputs.
Platforms can also supply `reinstall_fingerprint = <File>` to distinguish
changes that require reinstalling from source-only edits.

To attach to an app started separately, such as a Bazel-built APK installed
with `adb install`, use its run target and the VM-service URL from the device:

```sh
bazel run -c fastbuild --@rules_flutter_core//flutter:mode=debug //:run_android -- attach -d <id> --debug-url=http://127.0.0.1:<device-port>/<auth-code>/
```

The run target's mode must match the installed app.

Use the **device VM-service port** from the announced URL, not a host port
created by manually forwarding the service; Flutter performs its own forwarding.
The plain Flutter wrapper no longer supports `attach`. The run target supplies
the same source overlay, entrypoint and defines used for running the app.

The Dart wrapper also supports `dart analyze`, `dart format`, `dart devtools`,
`dart pub get`, `dart pub upgrade`, `dart pub outdated`, `dart pub add`,
`dart pub remove`, `dart pub deps`, and `dart run build_runner build`.

The wrapper rejects `upgrade`, `downgrade`, `channel`, `precache`,
`update-packages`, `build`, and `assemble`. These commands update or replace the SDK or
conflict with Bazel's build graph. Select another version with
`flutter.sdk(version = "…")` in `MODULE.bazel`; use `bazel build` for app builds.

The wrapper also rejects `test`, which can download device or web artifacts into
the SDK. Use `bazel test` for tests.

The wrappers do not create a workspace. Use host `flutter create` before
adopting Bazel rules in a new project. Host Flutter is also needed for
`drive`, `install`, `widget-preview` and IDE setup; see [installation](install.md).
