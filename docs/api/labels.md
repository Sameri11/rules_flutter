# Public labels

This page lists the 16 public labels that you set on the command line, select
on, or name in your own build files. It does not list every target that a
module exposes. Each label is public in the `flutter` package of its module.

For the rules and macros that use these labels, see [the index](README.md).

## Flags

### mode

- Label: `@rules_flutter_core//flutter:mode`
- Kind: string flag.
- Values: `release` (default) or `debug`. [`MODES`](core_modes.md#modes) lists them.
- Use: `--@rules_flutter_core//flutter:mode=debug`.

Selects the Flutter runtime mode. It is separate from `--compilation_mode`.
The [`mode_debug`](#mode_debug) and [`mode_release`](#mode_release) settings
are true for each value. Android libraries follow the mode too: the
[`embedding_jar`](#embedding_jar) and [`engine_libs`](#engine_libs) labels
select by it. With `mode=release`, Android packaging that goes through
`flutter_android_inputs` must be built with `-c opt`; otherwise the build fails.
The example apps set `mode=release` in their `.bazelrc`.

### check_pub_lock

- Label: `@rules_flutter_core//flutter:check_pub_lock`
- Kind: bool flag.
- Values: `true` (default) or `false`.
- Use: `--@rules_flutter_core//flutter:check_pub_lock=false`.

Turns the pub lock check on or off for every hub and package that declares it.
While the check is on, each consumed lock is checked with the selected
`@flutter_sdk`, using offline Pub. With the check off, a Git package that a
Bzlmod module replaces needs no upstream access. See
[pub dependencies](../pub-dependencies.md).

### git

- Label: `@rules_flutter_core//flutter:git`
- Kind: label flag.
- Default: `@host_git//:git`, the Git executable from the host.
- Use: `--@rules_flutter_core//flutter:git=<git-label>`.

Selects the Git executable for the lock-check action only. Git packages are
still fetched with the host `git` binary. A Git lock requires host Git, including
on remote executors. Set this flag to use another Git for the lock check. See
[pub dependencies](../pub-dependencies.md).

### test_kernel_compiler

- Label: `@rules_flutter_core//flutter:test_kernel_compiler`
- Kind: string flag.
- Values: `worker` (default) or `frontend_server`.
- Use: `--@rules_flutter_core//flutter:test_kernel_compiler=frontend_server`.

`worker` compiles each test's debug kernel with the test-kernel driver, as a
persistent worker. The driver's Dart SDK archive is a sha256-verified download
from the GitHub `dart-lang/sdk` repository at the selected Flutter SDK's Dart
revision. Hosted packages come from pub.dev. Redirect those hosts with
`--downloader_config` when they are blocked. `frontend_server` runs one compile
action per test. If the driver does not compile against the selected SDK, the
build prints a warning and uses `frontend_server` for that SDK.

### test_kernel_memory_mb

- Label: `@rules_flutter_core//flutter:test_kernel_memory_mb`
- Kind: int flag.
- Default: `2048`.
- Accepted values: up to `8192`.
- Use: `--@rules_flutter_core//flutter:test_kernel_memory_mb=<megabytes>`.

Sets the memory reserved for each test-kernel action that uses the `worker`
compiler. The value is rounded up to 1024, 2048, 3072, 4096, 6144 or 8192 MB.
A value above 8192 fails the build. `frontend_server` actions do not read it.

## Tools

### flutter

- Label: `@rules_flutter_core//flutter:flutter`
- Kind: executable target (`dev_tool`).
- Use: `bazel run @rules_flutter_core//flutter -- <args>`.

Runs Flutter's CLI from the registered SDK. The shorthand
`@rules_flutter_core//flutter` names this target. The pub guide uses it for
`pub get` in one package: `cd <root> && bazel run @rules_flutter_core//flutter -- pub get`.

### dart

- Label: `@rules_flutter_core//flutter:dart`
- Kind: executable target (`dev_tool`).
- Use: `bazel run @rules_flutter_core//flutter:dart -- <args>`.

Runs Dart from the registered SDK. See [developer tools](../developer-tools.md).

### pub_get_all

- Label: `@rules_flutter_core//flutter:pub_get_all`
- Kind: executable target.
- Use: `bazel run @rules_flutter_core//flutter:pub_get_all`.

Runs `pub get` for every declared lock root, in sorted order. A root is the
directory of each `pub.lock` tag that the root module declares: the package of
its `lock` label, or `.` when the lock sits at the workspace root. The launcher
runs `pub get` with the selected SDK's Flutter tool in each root. See
[pub dependencies](../pub-dependencies.md).

## Toolchain types

### toolchain_type

- Label: `@rules_flutter_core//flutter:toolchain_type`
- Kind: toolchain type, an alias of the Flutter SDK toolchain type.

List it in the `toolchains` of your rule to read the SDK. The core module
registers the SDK toolchain in `MODULE.bazel`, so consumers do not register it.
This page does not document the fields of the toolchain's provider; they may
change, so do not depend on them.

### target_toolchain_type

- Label: `@rules_flutter_core//flutter:target_toolchain_type`
- Kind: toolchain type, an alias. Its toolchains provide `FlutterTargetToolchainInfo`.

A platform ruleset declares one [`flutter_target_toolchain`](core_target_toolchain.md#flutter_target_toolchain)
per target slice, and registers each with `toolchain()` under this type. Each
registration is constrained to the platform it serves. Core rules read the
data through the provider. The Android module registers its toolchains this way.

### aot_toolchain_type

- Label: `@rules_flutter_core//flutter:aot_toolchain_type`
- Kind: toolchain type, an alias. Its toolchains provide `FlutterAotToolchainInfo`.

A platform ruleset declares one [`flutter_aot_toolchain`](core_target_toolchain.md#flutter_aot_toolchain)
per AOT compiler, and registers it under this type, constrained to its
platform. When no registered AOT toolchain matches the target platform, the
build stops with: "No Flutter AOT toolchain is registered for this target
platform. Ensure the platform ruleset has installed its gen_snapshot payload."

## Mode settings

### mode_debug

- Label: `@rules_flutter_core//flutter:mode_debug`
- Kind: config setting, true when `mode` is `debug`.

Use it as a key of `select()`. The Android build docs use it to add
`FLUTTER_DEBUG_UNCOMPRESSED_ASSETS` to `nocompress_extensions` in debug builds
only. See [Android builds](../android-builds.md).

### mode_release

- Label: `@rules_flutter_core//flutter:mode_release`
- Kind: config setting, true when `mode` is `release`.

Use it as a key of `select()`, as in [Android builds](../android-builds.md).

## Android libraries

### engine_libs

- Label: `@rules_flutter_android//flutter:engine_libs`
- Kind: filegroup of Android engine libraries.

Selects the engine libraries for the ABI and mode of the build. Each of
`arm64-v8a`, `x86_64` and `armeabi-v7a` selects its release or debug
libraries. Other configurations select none. If you package an APK yourself,
take the engine libraries from this label. See [Android builds](../android-builds.md).

### embedding_jar

- Label: `@rules_flutter_android//flutter:embedding_jar`
- Kind: filegroup of the Flutter embedding jar.

Selects the debug or release embedding jar, by mode. Use it as the `jars` of a
`java_import`, with [`flutter_embedding_deps`](android_composition.md#flutter_embedding_deps)
for the `deps`. The checked hand-wired fixture does this in
[`tests/consumer/hand_wired_app`](../../tests/consumer/hand_wired_app/BUILD.bazel).

### native_build_env

- Label: `@rules_flutter_android//flutter:native_build_env`
- Kind: target of the rule [`native_build_env`](android_native_build_env.md#native_build_env).

Exports the Android SDK location (`ANDROID_HOME` and `ANDROID_SDK_ROOT`) to
native build hooks. Set it on [`flutter_core`](core_defs.md#flutter_core) when
an app package has a `hook/build.dart`. Without it, the build fails with
"native_build_env is required because staged package ... declares hook/build.dart".

The Android descriptor supplies no default. The Android
[`flutter_assets`](android_defs.md#flutter_assets) macro passes this label by
default. `flutter_core` accepts one label for every platform, a dict keyed by
platform name, or `None` to use each descriptor's value.
See [native assets](../native-assets.md).
