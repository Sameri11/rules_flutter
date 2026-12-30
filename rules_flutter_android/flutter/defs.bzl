"""Supported convenience BUILD API for Flutter Android consumer modules.

## FLUTTER_ANDROID

Android descriptor for flutter_core. Manual bundles use target_platforms,
shader_targets and shader_compiler_args.

## FLUTTER_DEBUG_UNCOMPRESSED_ASSETS

Asset names to leave uncompressed when packaging a debug APK.
"""

load("@rules_android//providers:providers.bzl", "ApkInfo")
load("@rules_flutter_core//flutter:composition.bzl", _core_flutter_assets = "flutter_assets")
load("@rules_flutter_core//flutter:defs.bzl", "FlutterDeployInfo", "FlutterRunSourcesInfo", _flutter_platform = "flutter_platform", _flutter_target_slices_rule = "flutter_target_slices_rule", _platform_neutral_files_rule = "platform_neutral_files_rule")
load("//flutter:abis.bzl", "ABIS")
load("//flutter/private:abis.bzl", "bazel_platform")
load("//flutter/private:android.bzl", "android_assets_platform_transition", "android_neutral_transition")
load("//flutter/private:android_app.bzl", _FLUTTER_DEBUG_UNCOMPRESSED_ASSETS = "FLUTTER_DEBUG_UNCOMPRESSED_ASSETS", _flutter_android_app = "flutter_android_app")
load("//flutter/private:compile_sdk.bzl", _flutter_android_compile_sdk_library = "flutter_android_compile_sdk_library")
load("//flutter/private:plugin_deps_guards.bzl", _flutter_plugin_deps_guards = "flutter_plugin_deps_guards")
load("//flutter/private:recipe.bzl", _flutter_native_contribution = "flutter_native_contribution")

# Clear outer split settings so each descriptor applies exactly its own target slice.
# rules_android's bytecode_transformer option is not an output: a consumer that
# sets it gets a second kernel and bundle configuration instead of sharing the
# split's host-neutral configuration.
_ANDROID_SLICE_OUTPUTS = [
    "//command_line_option:Android configuration distinguisher",
    "//command_line_option:android_compiler",
    "//command_line_option:android_platforms",
    "//command_line_option:compiler",
    "//command_line_option:dynamic_mode",
    "//command_line_option:platforms",
]

def _android_slice_transition_impl(_settings, attr):
    return {
        str(platform): {
            "//command_line_option:Android configuration distinguisher": "main",
            "//command_line_option:android_compiler": None,
            "//command_line_option:android_platforms": [],
            "//command_line_option:compiler": None,
            "//command_line_option:dynamic_mode": "default",
            "//command_line_option:platforms": [str(platform)],
        }
        for platform in attr.target_platforms
    }

_android_slice_transition = transition(
    implementation = _android_slice_transition_impl,
    inputs = [],
    outputs = _ANDROID_SLICE_OUTPUTS,
)

# One configuration keeps shared files from being rebuilt for each outer Android split.
_android_neutral_files = _platform_neutral_files_rule(android_neutral_transition)

_android_target_slices = _flutter_target_slices_rule(_android_slice_transition)

_ANDROID_NATIVE_BUILD_ENV = Label("//flutter:native_build_env")

FLUTTER_ANDROID = _flutter_platform(
    name = "android",
    target_platforms = [bazel_platform(abi) for abi in ABIS],
    constraint = Label("@platforms//os:android"),
    slices_rule = _android_target_slices,
    neutral_files_rule = _android_neutral_files,
    shader_targets = [
        Label("@rules_flutter_core//flutter:ink_sparkle_frag"),
        Label("@rules_flutter_core//flutter:stretch_effect_frag"),
    ],
    shader_compiler_args = [
        "--sksl",
        "--runtime-stage-gles",
        "--runtime-stage-gles3",
        "--runtime-stage-vulkan",
    ],
)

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
        _android_target_slices(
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

def flutter_android_app(name, **kwargs):
    """Declares an Android app and its `<name>_deployable` run target.

    Args:
      name: the app target name.
      **kwargs: arguments forwarded to the Android app.
    """
    _flutter_android_app(name = name, debug_platforms = [FLUTTER_ANDROID], **kwargs)
    core = kwargs.get("core")
    if core == None:
        inputs = native.package_relative_label(kwargs["inputs"])
        core = inputs.same_package_label(inputs.name + "_bundle")
    flutter_android_deployable(
        name = name + "_deployable",
        app = ":" + name,
        core = core,
        visibility = kwargs.get("visibility"),
        tags = kwargs.get("tags") or [],
        testonly = kwargs.get("testonly", False),
        target_compatible_with = kwargs.get("target_compatible_with", []),
    )

def _deployable_impl(ctx):
    apk = ctx.attr.app[ApkInfo].signed_apk
    fingerprint = ctx.actions.declare_file(ctx.label.name + ".fingerprint")
    dart = ctx.toolchains["@rules_flutter_core//flutter:toolchain_type"].flutter.dart
    ctx.actions.run(
        executable = dart,
        inputs = [apk, ctx.file._fingerprint_tool],
        outputs = [fingerprint],
        arguments = [ctx.file._fingerprint_tool.path, apk.path, fingerprint.path],
        mnemonic = "FlutterReinstallFingerprint",
    )
    (core,) = ctx.attr.core
    run_sources = core[FlutterRunSourcesInfo] if FlutterRunSourcesInfo in core else None
    return [FlutterDeployInfo(artifact = apk, reinstall_fingerprint = fingerprint, run_sources = run_sources)]

flutter_android_deployable = rule(
    implementation = _deployable_impl,
    attrs = {
        "app": attr.label(mandatory = True, providers = [ApkInfo]),
        "core": attr.label(mandatory = True, cfg = android_assets_platform_transition),
        "_fingerprint_tool": attr.label(default = Label("//flutter:reinstall_fingerprint.dart"), allow_single_file = True),
    },
    toolchains = ["@rules_flutter_core//flutter:toolchain_type"],
)

flutter_plugin_deps_guards = _flutter_plugin_deps_guards
flutter_native_contribution = _flutter_native_contribution
flutter_android_compile_sdk_library = _flutter_android_compile_sdk_library

FLUTTER_DEBUG_UNCOMPRESSED_ASSETS = _FLUTTER_DEBUG_UNCOMPRESSED_ASSETS
