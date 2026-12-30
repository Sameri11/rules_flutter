"""Supported convenience BUILD API for Flutter consumer modules."""

load("//flutter/private:core.bzl", _default_platform_neutral_files = "platform_neutral_files", _flutter_core = "flutter_core", _platform_neutral_files_rule = "platform_neutral_files_rule")
load("//flutter/private:flutter_test.bzl", _flutter_test = "flutter_test", _flutter_test_suite = "flutter_test_suite")
load("//flutter/private:integration_test.bzl", _flutter_integration_test = "flutter_integration_test")
load("//flutter/private:pubspec.bzl", _flutter_pubspec = "flutter_pubspec")
load("//flutter/private:rules.bzl", _FlutterRunSourcesInfo = "FlutterRunSourcesInfo", _flutter_default_target_slices = "flutter_target_slices", _flutter_package = "flutter_package", _flutter_target_slices_rule = "flutter_target_slices_rule")
load("//flutter/private:run.bzl", _FlutterDeployInfo = "FlutterDeployInfo", _flutter_run = "flutter_run", _flutter_run_rule = "flutter_run_rule")
load("//flutter/private:standalone_asset_actions.bzl", _flutter_standalone_assets = "standalone_asset_bundle_rule")

flutter_core = _flutter_core
flutter_standalone_assets = _flutter_standalone_assets

def flutter_platform(
        name,
        target_platforms,
        constraint,
        slices_rule = None,
        neutral_files_rule = None,
        native_build_env = None,
        shader_targets = [],
        shader_compiler_args = []):
    """Describes target slices and the transitions used to build their artifacts.

    Args:
      name: the platform's short name. The core names its per-platform targets
        with it and uses it as the key in per-platform maps such as
        `native_build_env` and `hook_outputs`. With `experimental_standalone_assets` it is
        also the Target OS, so it must be the OS name, such as `android`.
      target_platforms: the platform labels this platform builds for. Must not be empty.
      constraint: a constraint value that selects this platform's configuration.
      slices_rule: optional rule that returns split outputs keyed by
        `str(platform_label)`. None uses the core's `flutter_target_slices`.
      neutral_files_rule: optional rule that applies a 1:1 configuration
        transition to its source. None uses the core's default.
      native_build_env: the default environment for native asset hooks on this
        platform. A core `native_build_env` argument overrides it.
      shader_targets: the platform-owned shader sources for the standalone bundle.
      shader_compiler_args: the target backend flags for the platform's shaders.

    Returns:
      A struct with the fields `name`, `target_platforms`, `constraint`,
      `slices_rule`, `neutral_files_rule`, `native_build_env`, `shader_targets`
      and `shader_compiler_args`. `slices_rule` and `neutral_files_rule` hold the
      core defaults when None was passed.
    """
    if not target_platforms:
        fail("flutter_platform: target_platforms must not be empty.")
    return struct(
        name = name,
        target_platforms = target_platforms,
        constraint = constraint,
        slices_rule = slices_rule or _flutter_default_target_slices,
        neutral_files_rule = neutral_files_rule or _default_platform_neutral_files,
        native_build_env = native_build_env,
        shader_targets = shader_targets,
        shader_compiler_args = shader_compiler_args,
    )

flutter_target_slices_rule = _flutter_target_slices_rule
platform_neutral_files_rule = _platform_neutral_files_rule

flutter_package = _flutter_package
flutter_test = _flutter_test
flutter_test_suite = _flutter_test_suite
flutter_integration_test = _flutter_integration_test
flutter_pubspec = _flutter_pubspec
FlutterDeployInfo = _FlutterDeployInfo
FlutterRunSourcesInfo = _FlutterRunSourcesInfo
flutter_run = _flutter_run
flutter_run_rule = _flutter_run_rule
