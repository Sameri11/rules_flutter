# Android apps

This guide describes the current checkout API for composing Flutter artifacts
with Android Bazel rules. For installation and a standalone archive starter, see
[Installing rules_flutter](install.md); the archive example predates the current
platform descriptor API, so do not combine its files with this configuration.

## Core and Android app targets

Declare `flutter_core` once for the app package and name the Android platform
descriptor. The Android app target composes those artifacts with the native
Android app configuration. The plugin-free example
[`examples/no_plugins`](../examples/no_plugins/) has the complete current
configuration, including the module setup.

At the package root, load `FLUTTER_ANDROID` and `flutter_core` and configure the
platform explicitly:

```python
load("@rules_flutter_android//flutter:defs.bzl", "FLUTTER_ANDROID")
load("@rules_flutter_core//flutter:defs.bzl", "flutter_core")

flutter_core(
    name = "core",
    assets = [],
    platforms = [FLUTTER_ANDROID],
    pub = "@pub",
    visibility = ["//android/app:__pkg__"],
)
```

When production sources include a staged `hook/build.dart`, set
`native_build_env = "@rules_flutter_android//flutter:native_build_env"` on
`flutter_core`. The Android descriptor supplies no native build environment by
default. See [Native assets](native-assets.md) for build hooks and recipes.

For an existing Android project, preserve its manifest and source layout. In
`android/app/BUILD.bazel`, define the app target with
`flutter_android_app`, point it at `//:core`, provide the app's
`applicationId` through `manifest_values`, and wire the existing `MainActivity`
source as an Android library dependency. The
[`examples/no_plugins/android/app/BUILD.bazel`](../examples/no_plugins/android/app/BUILD.bazel)
file is the concrete configuration: it defines `flutter_android_inputs`, passes
that target as `inputs` to the app rule, and has the native activity depend on
`:no_plugins_inputs`.

The app rule also declares `<name>_deployable`, which can be passed to a
`flutter_run` target in the Flutter package.

For an app declared as `flutter_android_app(name = "app", ...)`, the public
packaging labels are `:app.apk`, `:app_unsigned.apk`, and `:app_deploy.jar`.
In debug mode, `:app.apk` is signed and includes the JIT kernel, while
`:app_unsigned.apk` includes it before zipaligning and signing. In release mode,
all three labels are symlinks to the existing `android_binary` outputs; release
APK bytes and signing are unchanged. The macro's underlying `:app_binary` target
is private.

The `:app` target exposes `ApkInfo` with `signed_apk` and `unsigned_apk` set to
the same kernel-bearing outputs, plus the native-library and output-group
providers used by Flutter's APK check. It does not forward the other
`android_binary` providers, such as pre-dex jars, ProGuard mappings,
instrumentation metadata, feature flags, or baseline profiles. Consumers that
need those providers must declare their own `android_binary` rather than depend
on the private `:app_binary` implementation target.

`bazel run :app` and `bazel mobile-install :app` are unsupported. Use
`flutter_run` on `:app_deployable` for installation.

An app with no pub plugins can set `plugins = None` on `flutter_android_inputs`.
For plugin resolution and package-specific Android wiring, see
[Plugins](plugins.md). Consumers own their Maven dependency installation; do
not copy a generated Maven classpath from an example. See
[Android builds](android-builds.md) for release/debug modes and ABI selection.

## Hand-wired packaging

The convenience Android app rule is optional. A consumer can compose the core
output groups with stock Android rules, such as `android_binary`, when it needs
its own packaging graph. `flutter_android_inputs` declares a full asset tree at
`:<name>_bundle`, including the debug kernel; a stock `android_binary` using
that default output remains complete.

To append the kernel after Android asset packaging, declare a
`flutter_android_kernel_overlay` from
`@rules_flutter_android//flutter:composition.bzl`. Give `android_binary` the
`:<name>_kernel_free_bundle` target as `assets`, then set the overlay's
`binary` to that `android_binary` and its `kernel_free_bundle` to the same
`:<name>_kernel_free_bundle` target. The overlay signs the APK again, so pass it
the binary's `debug_key`, `debug_signing_keys`, `debug_signing_lineage_file`,
`key_rotation_min_sdk` and `zipalign_alignment` when the binary sets them. An
overlay named `app` declares `:app.apk`, `:app_unsigned.apk` and
`:app_deploy.jar`, like the convenience rule. The checked
[`tests/consumer/hand_wired_app`](../tests/consumer/hand_wired_app/BUILD.bazel)
fixture illustrates plugin, Java, and Maven wiring; it is not a complete APK.
For a composed APK example, see
[`tests/consumer/composed_app`](../tests/consumer/composed_app/).

The core output groups `flutter_assets` and `flutter_aot` (empty in debug mode)
are available to hand-wired consumers. Android engine libraries and embedding
are owned by the Android ruleset. Use its public targets and helpers rather than
reconstructing or copying generated dependency lists.

## Existing app configuration notes

- Keep `MainActivity` in the Android app's native source graph and declare its
  source explicitly in the Bazel target.
- Use one `flutter_core` declaration per app package; host tests can share it.
- Keep `pubspec.lock` committed and declare consumer path dependencies through
  `path_deps`.
- The app's Android SDK/NDK toolchains, Maven graph, and Flutter/pub setup belong
  to the consumer module. See [installation](install.md).
- The Android backend is the only implemented app platform. Signing release
  APKs is outside Bazel; see [compatibility](compatibility.md).
