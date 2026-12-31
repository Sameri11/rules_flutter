# API reference

This reference lists the public rules, macros, providers, module extensions,
constants, and labels of the two Bazel modules:

- `rules_flutter_core` (`@rules_flutter_core`) holds the platform-neutral
  parts: the Flutter SDK, pub locks, app and test targets, and the contract
  that a platform ruleset implements.
- `rules_flutter_android` (`@rules_flutter_android`) holds the Android parts,
  built on the core. Android is currently the only supported app platform.
  This is a community-maintained development preview.

The launch path, `flutter_run` and `bazel run //:run_android`, is
experimental, as [the README](../../README.md) says. `flutter_standalone_assets`
is experimental too.

Each entry gives the statement that loads it, its arguments or fields, and their
defaults. That statement is `load` for rules, macros, functions and providers, and
`use_extension` for module extensions.
All pages except this one and [the labels page](labels.md) are generated from
the Starlark docstrings.

`flutter_pubspec` is loadable from both `defs.bzl` and `composition.bzl` of the
core module, so the index lists it on both pages. `flutter_assets` exists in
both rulesets with different arguments, so the index lists it once per
ruleset.

## Reading the tables

Parameter and attribute tables show these values:

- `required`: the argument must be set. It has no default.
- `optional`: the argument may be left out.
- `omitted`: leaving the argument out differs from passing any value; its
  description says what happens. The default is a private sentinel that the rules
  replace, and its value is not documented here.
- `internal default`: the default is a private value that the rules set. Its
  value is not documented here.
- `not applicable`: `*args` and `**kwargs` take extra values. They are never
  required and have no default.
- A default in code is the value used when the argument is left out. A blank
  default cell means there is none.
- The Mandatory column of an attribute table shows `required` or `optional`.

Index kinds: `Rule` is a Bazel rule; `Macro` is a Starlark macro that wraps
rules; `Function` is a Starlark function; `Rule factory` is a function that
returns a rule; `Module extension` is a module extension that a `MODULE.bazel`
file uses; `Tag` is a tag class of a module extension; `Provider` is a provider;
`Constant` is a
value. `Descriptor rule field` marks the two rule fields of the Android platform
descriptor, which are not separate exports.

## Pages

| Page | Ruleset | Contents |
| --- | --- | --- |
| [core_defs.md](core_defs.md) | Core | Convenience macros for apps, packages, tests and launches, and the platform descriptor. |
| [core_composition.md](core_composition.md) | Core | Lower-level targets for hand-wired builds and pub checks, and the providers they return. |
| [core_extensions.md](core_extensions.md) | Core | The `flutter` and `pub` module extensions and their tags. |
| [core_target_toolchain.md](core_target_toolchain.md) | Core | Toolchain rules and providers that a platform ruleset implements. |
| [core_modes.md](core_modes.md) | Core | `MODES`, the accepted values of the mode flag. |
| [android_defs.md](android_defs.md) | Android | Convenience macros for Android apps, and the Android platform descriptor. |
| [android_composition.md](android_composition.md) | Android | Targets and helpers for hand-wired Android packaging, plugins and native files. |
| [android_extensions.md](android_extensions.md) | Android | The `android_ndk` and `flutter_plugins_ext` module extensions and their tags. |
| [android_abis.md](android_abis.md) | Android | The packaging ABIs and the helper that maps a target platform to one. |
| [android_native_build_env.md](android_native_build_env.md) | Android | The rule that exports the Android SDK to native build hooks. |

The [labels page](labels.md) lists the 16 public labels that you set on the
command line, select on, or pass to a build rule.

## Index by task

### Set up the SDK and pub locks

- [`flutter`](core_extensions.md#flutter): the module extension that declares the
  SDK, its engine artifacts, and SDK cache entries. Its `sdk` tag follows here;
  `engine_artifact` and `cache_entry` are in the platform section.
- [`flutter.sdk`](core_extensions.md#flutter.sdk): provisions the Flutter SDK.
- [`android_ndk`](android_extensions.md#android_ndk): creates the
  `@androidndk` and `@androidndk_cmake` repositories without reading the NDK path.
- [`pub`](core_extensions.md#pub) and [`pub.lock`](core_extensions.md#pub.lock):
  one `pubspec.lock` and the hub repository generated from it.
- [`pub_lock_check`](core_composition.md#pub_lock_check),
  [`pub_path_deps_check`](core_composition.md#pub_path_deps_check),
  [`pub_plugins_check`](core_composition.md#pub_plugins_check) and
  [`pub_workspace`](core_composition.md#pub_workspace): checks and workspace
  selection for a hub.

### Build an app

- [`flutter_core`](core_defs.md#flutter_core): the app's Flutter artifacts for
  the platforms it lists.
- [`flutter_pubspec`](core_defs.md#flutter_pubspec): the app's `pubspec.yaml`.
- [`flutter_android_app`](android_defs.md#flutter_android_app): the Android APK
  for an app.
- [`FLUTTER_ANDROID`](android_defs.md#flutter_android),
  [`FLUTTER_DEBUG_UNCOMPRESSED_ASSETS`](android_defs.md#flutter_debug_uncompressed_assets):
  the Android platform descriptor and the debug-only asset list.
- [`flutter_standalone_assets`](core_defs.md#flutter_standalone_assets)
  (experimental): an assets tree built from declared inputs.
- [`mode`](labels.md#mode): the build mode flag, `release` (default) or `debug`.

### Add plugins

- [`flutter_plugins_ext`](android_extensions.md#flutter_plugins_ext): the plugin
  hub and its per-package settings. Its tags are
  [`flutter_plugins_ext.project`](android_extensions.md#flutter_plugins_ext.project),
  [`flutter_plugins_ext.package`](android_extensions.md#flutter_plugins_ext.package) and
  [`flutter_plugins_ext.build_config_field`](android_extensions.md#flutter_plugins_ext.build_config_field).
- [`flutter_native_contribution`](android_defs.md#flutter_native_contribution):
  native outputs that a package recipe supplies.
- [`flutter_plugin_deps_guards`](android_defs.md#flutter_plugin_deps_guards):
  checks the committed Maven segment of a plugin hub.
- [`native_build_env`](android_native_build_env.md#native_build_env): the SDK
  environment for packages with a native build hook.

### Test

- [`flutter_package`](core_defs.md#flutter_package): the inputs that host tests
  read from a package.
- [`flutter_test`](core_defs.md#flutter_test) and
  [`flutter_test_suite`](core_defs.md#flutter_test_suite): host tests for a
  package.
- [`flutter_integration_test`](core_defs.md#flutter_integration_test): an
  integration-test file.
- [`dart_test_deps`](core_composition.md#dart_test_deps): the debug kernel of a
  hub's direct packages, shared by its host tests.

### Run

- [`flutter_run`](core_defs.md#flutter_run) (experimental): the launcher for an app.
- [`flutter_run_rule`](core_defs.md#flutter_run_rule): the rule behind
  `flutter_run`, for a prebuilt app.
- [`flutter_android_deployable`](android_defs.md#flutter_android_deployable):
  the APK as a target that `flutter_run` can deploy.

### Hand-wire Android targets

These are for consumers who package the APK with stock `rules_android`
rules. See [the Android builds guide](../android-builds.md).

- [`FLUTTER_EMBEDDING_ARTIFACTS`](android_composition.md#flutter_embedding_artifacts),
  [`flutter_embedding_deps`](android_composition.md#flutter_embedding_deps):
  the embedding's AndroidX dependencies.
- [`flutter_assets_dir`](android_composition.md#flutter_assets_dir): the
  `assets_dir` value for an asset target.
- [`flutter_assets`](core_composition.md#flutter_assets) (core): the
  `flutter_assets/` tree as a rule. It takes no sources, entrypoint, or kernel, and
  its action is the same in every mode. The Android
  [`flutter_assets`](android_defs.md#flutter_assets) macro adds Android target
  slices and the default native build environment, then calls this rule.
- [`flutter_android_inputs`](android_composition.md#flutter_android_inputs): the
  Android inputs of a core artifact.
- [`flutter_build_config`](android_composition.md#flutter_build_config) and
  [`flutter_plugin_registrant`](android_composition.md#flutter_plugin_registrant):
  generated Java sources.
- [`flutter_android_manifest`](android_composition.md#flutter_android_manifest):
  an Android manifest with pubspec version facts.
- [`flutter_apk_check`](android_composition.md#flutter_apk_check): fails unless
  an APK's native libraries match the build.
- [`flutter_android_kernel_overlay`](android_composition.md#flutter_android_kernel_overlay):
  adds the JIT kernel to a kernel-free APK.
- [`flutter_hook_outputs`](android_composition.md#flutter_hook_outputs),
  [`flutter_native_files`](android_composition.md#flutter_native_files),
  [`flutter_native_files_by_abi`](android_composition.md#flutter_native_files_by_abi)
  and [`android_native_files`](android_composition.md#android_native_files):
  native library outputs, by ABI.
- [`flutter_maven_repository`](android_composition.md#flutter_maven_repository):
  the canonical name of a Maven repository.
- [`flutter_android_compile_sdk_library`](android_defs.md#flutter_android_compile_sdk_library):
  an Android library compiled against an installed SDK level.
- [`select_workspace_plugins`](android_composition.md#select_workspace_plugins)
  and [`workspace_plugin_targets`](android_composition.md#workspace_plugin_targets):
  plugin selection for a Pub workspace.
- [`flutter_debug_core`](core_composition.md#flutter_debug_core): a debug-only
  artifact of an app's core.
- [`flutter_target_slices`](core_composition.md#flutter_target_slices): target
  slice metadata for each listed platform.
- [`ABIS`](android_abis.md#abis), [`ABI_PLATFORM_ATTRS`](android_abis.md#abi_platform_attrs)
  and [`abi_from_platform`](android_abis.md#abi_from_platform): the packaging
  ABIs and the mapping from a target platform to one.

### Write a platform ruleset

A platform ruleset plugs into the core by implementing the contract below. It
needs no core changes.

- [`flutter_platform`](core_defs.md#flutter_platform): describes a platform's
  target slices and transitions.
- [`flutter_target_toolchain`](core_target_toolchain.md#flutter_target_toolchain)
  and [`flutter_aot_toolchain`](core_target_toolchain.md#flutter_aot_toolchain):
  the per-slice and AOT toolchains, registered under the
  [target toolchain type](labels.md#target_toolchain_type) and the
  [AOT toolchain type](labels.md#aot_toolchain_type).
- [`flutter_target_slices_rule`](core_defs.md#flutter_target_slices_rule) and
  [`platform_neutral_files_rule`](core_defs.md#platform_neutral_files_rule):
  rule factories for a platform's split and neutral outputs.
- [`flutter.engine_artifact`](core_extensions.md#flutter.engine_artifact) and
  [`flutter.cache_entry`](core_extensions.md#flutter.cache_entry): the tags that
  a platform module uses in the `flutter` module extension to pin its engine
  artifacts and add SDK cache directories.
- [`FlutterDeployInfo`](core_defs.md#FlutterDeployInfo) and
  [`FlutterRunSourcesInfo`](core_defs.md#FlutterRunSourcesInfo): the deployable
  target returns `FlutterDeployInfo`. `flutter_run` reads its `run_sources`
  field, which must be a `FlutterRunSourcesInfo`; copy it from the `flutter_core`
  target. `artifact` is also required; `reinstall_fingerprint` is optional.
- Android example: [`FLUTTER_ANDROID.slices_rule`](android_defs.md#FLUTTER_ANDROID.slices_rule)
  and [`FLUTTER_ANDROID.neutral_files_rule`](android_defs.md#FLUTTER_ANDROID.neutral_files_rule):
  the Android platform's values for these two descriptor rule fields.
- [`MODES`](core_modes.md#modes): the mode names.

### Read providers

Rules pass data between targets through these providers.

- Core: [`FlutterArtifactInfo`](core_composition.md#FlutterArtifactInfo),
  [`FlutterCoreInfo`](core_composition.md#FlutterCoreInfo),
  [`FlutterDeployInfo`](core_defs.md#FlutterDeployInfo),
  [`FlutterHookOutputsInfo`](core_composition.md#FlutterHookOutputsInfo),
  [`FlutterIntegrationTestInfo`](core_composition.md#FlutterIntegrationTestInfo),
  [`FlutterNativeBuildEnvInfo`](core_composition.md#FlutterNativeBuildEnvInfo),
  [`FlutterPubspecInfo`](core_composition.md#FlutterPubspecInfo),
  [`FlutterRunSourcesInfo`](core_defs.md#FlutterRunSourcesInfo),
  [`PubWorkspaceInfo`](core_composition.md#PubWorkspaceInfo),
  [`FlutterAotToolchainInfo`](core_target_toolchain.md#FlutterAotToolchainInfo) and
  [`FlutterTargetToolchainInfo`](core_target_toolchain.md#FlutterTargetToolchainInfo).
- Android: [`FlutterMavenRepositoryInfo`](android_composition.md#FlutterMavenRepositoryInfo)
  and [`FlutterNativeFilesByAbiInfo`](android_composition.md#FlutterNativeFilesByAbiInfo).

## Alphabetical index

Each heading appears once per page that defines it, so `flutter_pubspec` has one
row per page. Names are sorted without regard to case.

| Symbol | Ruleset | Kind |
| --- | --- | --- |
| [`abi_from_platform`](android_abis.md#abi_from_platform) | Android | Function |
| [`ABI_PLATFORM_ATTRS`](android_abis.md#abi_platform_attrs) | Android | Constant |
| [`ABIS`](android_abis.md#abis) | Android | Constant |
| [`android_native_files`](android_composition.md#android_native_files) | Android | Macro |
| [`android_ndk`](android_extensions.md#android_ndk) | Android | Module extension |
| [`dart_test_deps`](core_composition.md#dart_test_deps) | Core | Rule |
| [`flutter`](core_extensions.md#flutter) | Core | Module extension |
| [`flutter.cache_entry`](core_extensions.md#flutter.cache_entry) | Core | Tag |
| [`flutter.engine_artifact`](core_extensions.md#flutter.engine_artifact) | Core | Tag |
| [`flutter.sdk`](core_extensions.md#flutter.sdk) | Core | Tag |
| [`FLUTTER_ANDROID`](android_defs.md#flutter_android) | Android | Constant |
| [`FLUTTER_ANDROID.neutral_files_rule`](android_defs.md#FLUTTER_ANDROID.neutral_files_rule) | Android | Descriptor rule field |
| [`FLUTTER_ANDROID.slices_rule`](android_defs.md#FLUTTER_ANDROID.slices_rule) | Android | Descriptor rule field |
| [`flutter_android_app`](android_defs.md#flutter_android_app) | Android | Macro |
| [`flutter_android_compile_sdk_library`](android_defs.md#flutter_android_compile_sdk_library) | Android | Macro |
| [`flutter_android_deployable`](android_defs.md#flutter_android_deployable) | Android | Rule |
| [`flutter_android_inputs`](android_composition.md#flutter_android_inputs) | Android | Macro |
| [`flutter_android_kernel_overlay`](android_composition.md#flutter_android_kernel_overlay) | Android | Rule |
| [`flutter_android_manifest`](android_composition.md#flutter_android_manifest) | Android | Rule |
| [`flutter_aot_toolchain`](core_target_toolchain.md#flutter_aot_toolchain) | Core | Rule |
| [`flutter_apk_check`](android_composition.md#flutter_apk_check) | Android | Rule |
| [`flutter_assets`](android_defs.md#flutter_assets) | Android | Macro |
| [`flutter_assets`](core_composition.md#flutter_assets) | Core | Rule |
| [`flutter_assets_dir`](android_composition.md#flutter_assets_dir) | Android | Function |
| [`flutter_build_config`](android_composition.md#flutter_build_config) | Android | Rule |
| [`flutter_core`](core_defs.md#flutter_core) | Core | Macro |
| [`flutter_debug_core`](core_composition.md#flutter_debug_core) | Core | Macro |
| [`FLUTTER_DEBUG_UNCOMPRESSED_ASSETS`](android_defs.md#flutter_debug_uncompressed_assets) | Android | Constant |
| [`FLUTTER_EMBEDDING_ARTIFACTS`](android_composition.md#flutter_embedding_artifacts) | Android | Constant |
| [`flutter_embedding_deps`](android_composition.md#flutter_embedding_deps) | Android | Function |
| [`flutter_hook_outputs`](android_composition.md#flutter_hook_outputs) | Android | Rule |
| [`flutter_integration_test`](core_defs.md#flutter_integration_test) | Core | Macro |
| [`flutter_maven_repository`](android_composition.md#flutter_maven_repository) | Android | Rule |
| [`flutter_native_contribution`](android_defs.md#flutter_native_contribution) | Android | Rule |
| [`flutter_native_files`](android_composition.md#flutter_native_files) | Android | Rule |
| [`flutter_native_files_by_abi`](android_composition.md#flutter_native_files_by_abi) | Android | Rule |
| [`flutter_package`](core_defs.md#flutter_package) | Core | Macro |
| [`flutter_platform`](core_defs.md#flutter_platform) | Core | Function |
| [`flutter_plugin_deps_guards`](android_defs.md#flutter_plugin_deps_guards) | Android | Macro |
| [`flutter_plugin_registrant`](android_composition.md#flutter_plugin_registrant) | Android | Rule |
| [`flutter_plugins_ext`](android_extensions.md#flutter_plugins_ext) | Android | Module extension |
| [`flutter_plugins_ext.build_config_field`](android_extensions.md#flutter_plugins_ext.build_config_field) | Android | Tag |
| [`flutter_plugins_ext.package`](android_extensions.md#flutter_plugins_ext.package) | Android | Tag |
| [`flutter_plugins_ext.project`](android_extensions.md#flutter_plugins_ext.project) | Android | Tag |
| [`flutter_pubspec`](core_composition.md#flutter_pubspec) | Core | Macro |
| [`flutter_pubspec`](core_defs.md#flutter_pubspec) | Core | Macro |
| [`flutter_run`](core_defs.md#flutter_run) | Core | Macro |
| [`flutter_run_rule`](core_defs.md#flutter_run_rule) | Core | Rule |
| [`flutter_standalone_assets`](core_defs.md#flutter_standalone_assets) | Core | Rule |
| [`flutter_target_slices`](core_composition.md#flutter_target_slices) | Core | Rule |
| [`flutter_target_slices_rule`](core_defs.md#flutter_target_slices_rule) | Core | Rule factory |
| [`flutter_target_toolchain`](core_target_toolchain.md#flutter_target_toolchain) | Core | Rule |
| [`flutter_test`](core_defs.md#flutter_test) | Core | Macro |
| [`flutter_test_suite`](core_defs.md#flutter_test_suite) | Core | Macro |
| [`FlutterAotToolchainInfo`](core_target_toolchain.md#FlutterAotToolchainInfo) | Core | Provider |
| [`FlutterArtifactInfo`](core_composition.md#FlutterArtifactInfo) | Core | Provider |
| [`FlutterCoreInfo`](core_composition.md#FlutterCoreInfo) | Core | Provider |
| [`FlutterDeployInfo`](core_defs.md#FlutterDeployInfo) | Core | Provider |
| [`FlutterHookOutputsInfo`](core_composition.md#FlutterHookOutputsInfo) | Core | Provider |
| [`FlutterIntegrationTestInfo`](core_composition.md#FlutterIntegrationTestInfo) | Core | Provider |
| [`FlutterMavenRepositoryInfo`](android_composition.md#FlutterMavenRepositoryInfo) | Android | Provider |
| [`FlutterNativeBuildEnvInfo`](core_composition.md#FlutterNativeBuildEnvInfo) | Core | Provider |
| [`FlutterNativeFilesByAbiInfo`](android_composition.md#FlutterNativeFilesByAbiInfo) | Android | Provider |
| [`FlutterPubspecInfo`](core_composition.md#FlutterPubspecInfo) | Core | Provider |
| [`FlutterRunSourcesInfo`](core_defs.md#FlutterRunSourcesInfo) | Core | Provider |
| [`FlutterTargetToolchainInfo`](core_target_toolchain.md#FlutterTargetToolchainInfo) | Core | Provider |
| [`MODES`](core_modes.md#modes) | Core | Constant |
| [`native_build_env`](android_native_build_env.md#native_build_env) | Android | Rule |
| [`platform_neutral_files_rule`](core_defs.md#platform_neutral_files_rule) | Core | Rule factory |
| [`pub`](core_extensions.md#pub) | Core | Module extension |
| [`pub.lock`](core_extensions.md#pub.lock) | Core | Tag |
| [`pub_lock_check`](core_composition.md#pub_lock_check) | Core | Rule |
| [`pub_path_deps_check`](core_composition.md#pub_path_deps_check) | Core | Rule |
| [`pub_plugins_check`](core_composition.md#pub_plugins_check) | Core | Rule |
| [`pub_workspace`](core_composition.md#pub_workspace) | Core | Rule |
| [`PubWorkspaceInfo`](core_composition.md#PubWorkspaceInfo) | Core | Provider |
| [`select_workspace_plugins`](android_composition.md#select_workspace_plugins) | Android | Rule |
| [`workspace_plugin_targets`](android_composition.md#workspace_plugin_targets) | Android | Rule |
