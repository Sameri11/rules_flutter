"""Supported convenience BUILD API for Flutter Android consumer modules.

## FLUTTER_ANDROID

Android descriptor for flutter_core. Manual bundles use target_platforms,
shader_targets and shader_compiler_args.

## FLUTTER_DEBUG_UNCOMPRESSED_ASSETS

Asset names to leave uncompressed when packaging a debug APK.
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
      native_build_env: Native build environment label.
      pubspec: The flutter_pubspec target for the app.
      package_config: The pub hub's project_package_config.json.
      pub_srcs: The pub hub's all target, as a list of labels.
      **kwargs: Forwarded to the core flutter_assets rule. Pass target_slices
        to reuse declared slices instead of creating them from target_platforms.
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
