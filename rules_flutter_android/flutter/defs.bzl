"""Supported convenience BUILD API for Flutter Android consumer modules.

## FLUTTER_ANDROID

```starlark
load("@rules_flutter_android//flutter:defs.bzl", "FLUTTER_ANDROID")
```

The Android platform descriptor. Manually wired assets read three of its fields:

* `target_platforms`: the Bazel platform labels, one per ABI in `ABIS`. Pass it as
  the `target_platforms` of `flutter_assets`.
* `shader_targets`: the shader sources for the Android bundle. Pass it as the
  `shader_targets` of `flutter_standalone_assets`.
* `shader_compiler_args`: the shader compiler flags for Android. Pass it as the
  `shader_args` of `flutter_standalone_assets`.

The `slices_rule` and `neutral_files_rule` fields are described under their own
headings on this page.

## FLUTTER_DEBUG_UNCOMPRESSED_ASSETS

```starlark
load("@rules_flutter_android//flutter:defs.bzl", "FLUTTER_DEBUG_UNCOMPRESSED_ASSETS")
```

The entries that the default `nocompress_extensions` of `flutter_android_app` adds
in debug builds: `kernel_blob.bin`, `isolate_snapshot_data` and `vm_snapshot_data`.
Release builds add none of them. Include this list when you set
`nocompress_extensions` yourself and still need the debug defaults.
"""

load("@rules_flutter_core//flutter:composition.bzl", _core_flutter_assets = "flutter_assets")
load("//flutter/private:android_app.bzl", _FLUTTER_DEBUG_UNCOMPRESSED_ASSETS = "FLUTTER_DEBUG_UNCOMPRESSED_ASSETS", _flutter_android_app = "flutter_android_app", _flutter_android_deployable = "flutter_android_deployable")
load("//flutter/private:android_platform.bzl", _FLUTTER_ANDROID = "FLUTTER_ANDROID")
load("//flutter/private:compile_sdk.bzl", _flutter_android_compile_sdk_library = "flutter_android_compile_sdk_library")
load("//flutter/private:plugin_deps_guards.bzl", _flutter_plugin_deps_guards = "flutter_plugin_deps_guards")
load("//flutter/private:recipe.bzl", _flutter_native_contribution = "flutter_native_contribution")

_ANDROID_NATIVE_BUILD_ENV = Label("//flutter:native_build_env")

FLUTTER_ANDROID = _FLUTTER_ANDROID

def flutter_assets(
        name,
        target_platforms,
        native_build_env = _ANDROID_NATIVE_BUILD_ENV,
        *,
        pubspec,
        package_config,
        pub_srcs,
        **kwargs):
    """Declares a public FlutterAssets action with Android target slices.

    Args:
      name: Name of the generated target.
      target_platforms: Android target platforms whose slices are bundled.
      native_build_env: Native build environment label. Defaults to this module's
        `native_build_env`, which exports the Android SDK location to native build hooks.
      pubspec: The flutter_pubspec target for the app.
      package_config: The pub hub's project_package_config.json.
      pub_srcs: The pub hub's all target, as a list of labels.
      **kwargs: Forwarded to the core flutter_assets rule. `target_slices`, a list
        of targets made by `FLUTTER_ANDROID.slices_rule`, reuses those slices.
        Without it the macro declares `<name>_target_slices` from `target_platforms`.
    """
    if "target_slices" not in kwargs:
        slices_name = name + "_target_slices"
        FLUTTER_ANDROID.slices_rule(
            name = slices_name,
            target_platforms = target_platforms,
        )
        kwargs["target_slices"] = [":" + slices_name]
    _core_flutter_assets(
        name = name,
        native_build_env = native_build_env,
        pubspec = pubspec,
        package_config = package_config,
        pub_srcs = pub_srcs,
        **kwargs
    )

flutter_android_app = _flutter_android_app
flutter_android_deployable = _flutter_android_deployable
flutter_plugin_deps_guards = _flutter_plugin_deps_guards
flutter_native_contribution = _flutter_native_contribution
flutter_android_compile_sdk_library = _flutter_android_compile_sdk_library

FLUTTER_DEBUG_UNCOMPRESSED_ASSETS = _FLUTTER_DEBUG_UNCOMPRESSED_ASSETS
