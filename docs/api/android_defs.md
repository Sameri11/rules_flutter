<!-- Generated with Stardoc: http://skydoc.bazel.build -->

Supported convenience BUILD API for Flutter Android consumer modules.

## FLUTTER_ANDROID

Android descriptor for flutter_core. Manual bundles use target_platforms,
shader_targets and shader_compiler_args.

## FLUTTER_DEBUG_UNCOMPRESSED_ASSETS

Asset names to leave uncompressed when packaging a debug APK.

<a id="FLUTTER_ANDROID.neutral_files_rule"></a>

## FLUTTER_ANDROID.neutral_files_rule

<pre>
load("@rules_flutter_android//flutter:defs.bzl", "FLUTTER_ANDROID")

FLUTTER_ANDROID.neutral_files_rule(<a href="#FLUTTER_ANDROID.neutral_files_rule-name">name</a>, <a href="#FLUTTER_ANDROID.neutral_files_rule-src">src</a>)
</pre>

Passes a target's files through under the supplied configuration reset.

**ATTRIBUTES**


| Name  | Description | Type | Mandatory | Default |
| :------------- | :------------- | :------------- | :------------- | :------------- |
| <a id="FLUTTER_ANDROID.neutral_files_rule-name"></a>name |  A unique name for this target.   | <a href="https://bazel.build/concepts/labels#target-names">Name</a> | required |  |
| <a id="FLUTTER_ANDROID.neutral_files_rule-src"></a>src |  -   | <a href="https://bazel.build/concepts/labels">Label</a> | required |  |


<a id="FLUTTER_ANDROID.slices_rule"></a>

## FLUTTER_ANDROID.slices_rule

<pre>
load("@rules_flutter_android//flutter:defs.bzl", "FLUTTER_ANDROID")

FLUTTER_ANDROID.slices_rule(<a href="#FLUTTER_ANDROID.slices_rule-name">name</a>, <a href="#FLUTTER_ANDROID.slices_rule-target_platforms">target_platforms</a>, <a href="#FLUTTER_ANDROID.slices_rule-targets">targets</a>)
</pre>



**ATTRIBUTES**


| Name  | Description | Type | Mandatory | Default |
| :------------- | :------------- | :------------- | :------------- | :------------- |
| <a id="FLUTTER_ANDROID.slices_rule-name"></a>name |  A unique name for this target.   | <a href="https://bazel.build/concepts/labels#target-names">Name</a> | required |  |
| <a id="FLUTTER_ANDROID.slices_rule-target_platforms"></a>target_platforms |  -   | <a href="https://bazel.build/concepts/labels">List of labels</a> | required |  |
| <a id="FLUTTER_ANDROID.slices_rule-targets"></a>targets |  -   | <a href="https://bazel.build/concepts/labels">List of labels</a> | optional |  internal default  |


<a id="flutter_android_deployable"></a>

## flutter_android_deployable

<pre>
load("@rules_flutter_android//flutter:defs.bzl", "flutter_android_deployable")

flutter_android_deployable(<a href="#flutter_android_deployable-name">name</a>, <a href="#flutter_android_deployable-app">app</a>, <a href="#flutter_android_deployable-core">core</a>)
</pre>



**ATTRIBUTES**


| Name  | Description | Type | Mandatory | Default |
| :------------- | :------------- | :------------- | :------------- | :------------- |
| <a id="flutter_android_deployable-name"></a>name |  A unique name for this target.   | <a href="https://bazel.build/concepts/labels#target-names">Name</a> | required |  |
| <a id="flutter_android_deployable-app"></a>app |  -   | <a href="https://bazel.build/concepts/labels">Label</a> | required |  |
| <a id="flutter_android_deployable-core"></a>core |  -   | <a href="https://bazel.build/concepts/labels">Label</a> | required |  |


<a id="flutter_native_contribution"></a>

## flutter_native_contribution

<pre>
load("@rules_flutter_android//flutter:defs.bzl", "flutter_native_contribution")

flutter_native_contribution(<a href="#flutter_native_contribution-name">name</a>, <a href="#flutter_native_contribution-code_assets">code_assets</a>, <a href="#flutter_native_contribution-empty">empty</a>, <a href="#flutter_native_contribution-libraries">libraries</a>, <a href="#flutter_native_contribution-link_inputs">link_inputs</a>, <a href="#flutter_native_contribution-link_to">link_to</a>,
                            <a href="#flutter_native_contribution-package_version">package_version</a>, <a href="#flutter_native_contribution-platform">platform</a>)
</pre>

Declares native outputs supplied by a package recipe.

`package_version` is required when `code_assets` supplies a hook package's
outputs and is checked against the resolved package version. Every recipe must
define one of these, named `<package>_flutter_native`; the generated aggregate
collects them by that name.

**ATTRIBUTES**


| Name  | Description | Type | Mandatory | Default |
| :------------- | :------------- | :------------- | :------------- | :------------- |
| <a id="flutter_native_contribution-name"></a>name |  A unique name for this target.   | <a href="https://bazel.build/concepts/labels#target-names">Name</a> | required |  |
| <a id="flutter_native_contribution-code_assets"></a>code_assets |  Dart native-asset id -> the .so filename the VM resolves it by.<br><br>Generates the manifest entries; checked against the supplied libraries so a renamed or missing library is caught here.   | <a href="https://bazel.build/rules/lib/core/dict">Dictionary: String -> String</a> | optional |  `{}`  |
| <a id="flutter_native_contribution-empty"></a>empty |  Assert deliberately that this package contributes no library.   | Boolean | optional |  `False`  |
| <a id="flutter_native_contribution-libraries"></a>libraries |  Slice -> the library for that slice.<br><br>On Android a slice is an ABI (`arm64-v8a`). On Apple it is an .xcframework LibraryIdentifier (`ios-arm64`, `ios-arm64_x86_64-simulator`), used verbatim so the key matches the directory the artifact ships in.   | Dictionary: String -> Label | optional |  `{}`  |
| <a id="flutter_native_contribution-link_inputs"></a>link_inputs |  Slice -> one static input file consumed by a link hook.   | Dictionary: String -> Label | optional |  `{}`  |
| <a id="flutter_native_contribution-link_to"></a>link_to |  Package with hook/link.dart that consumes the link inputs; defaults to this package.   | String | optional |  `""`  |
| <a id="flutter_native_contribution-package_version"></a>package_version |  Version these outputs were built for; must equal the resolved package version.   | String | optional |  `""`  |
| <a id="flutter_native_contribution-platform"></a>platform |  Platform this contribution targets.<br><br>One contribution per platform, rather than one carrying every platform's fields. That keeps every attribute a simple type -- notably `code_assets`, whose *value* is platform-specific (`libsqlite3.so` against `sqlite3.framework/sqlite3`) and which Bazel cannot express as a nested dict.   | String | optional |  `"android"`  |


<a id="flutter_android_app"></a>

## flutter_android_app

<pre>
load("@rules_flutter_android//flutter:defs.bzl", "flutter_android_app")

flutter_android_app(<a href="#flutter_android_app-name">name</a>, *, <a href="#flutter_android_app-core">core</a>, <a href="#flutter_android_app-inputs">inputs</a>, <a href="#flutter_android_app-plugins">plugins</a>, <a href="#flutter_android_app-maven_repo">maven_repo</a>, <a href="#flutter_android_app-manifest">manifest</a>, <a href="#flutter_android_app-manifest_values">manifest_values</a>,
                    <a href="#flutter_android_app-resource_files">resource_files</a>, <a href="#flutter_android_app-debug_manifest">debug_manifest</a>, <a href="#flutter_android_app-apk_check">apk_check</a>, <a href="#flutter_android_app-deps">deps</a>, <a href="#flutter_android_app-test_apps">test_apps</a>, <a href="#flutter_android_app-integration_tests">integration_tests</a>,
                    <a href="#flutter_android_app-integration_test_defaults">integration_test_defaults</a>, <a href="#flutter_android_app-kwargs">**kwargs</a>)
</pre>

A Flutter app packaged by android_binary with the standard Android defaults.

Declares `<name>_inputs` from `core` and `plugins` unless `inputs` names an
existing flutter_android_inputs target. `test_apps` declares debug APKs with
the app's identity and Android inputs; test-only Dart artifacts can replace
their kernel without creating another inputs target. Generated helper targets
carry the caller's tags plus `manual`. Use `<name>_deployable` with flutter_run.


**PARAMETERS**


| Name  | Description | Default Value |
| :------------- | :------------- | :------------- |
| <a id="flutter_android_app-name"></a>name |  the APK's target name.   |  none |
| <a id="flutter_android_app-core"></a>core |  the flutter_core target the app runs. Required without `inputs`.   |  `None` |
| <a id="flutter_android_app-inputs"></a>inputs |  a flutter_android_inputs target to reuse, for variants of one app. It must be declared by flutter_android_inputs: the macro derives `<inputs>_bundle`, `<inputs>_native` and `<inputs>_pubspec` from its name. Its `core` and `plugins` are the ones it was declared with, and it must be visible from this package.   |  `None` |
| <a id="flutter_android_app-plugins"></a>plugins |  with `core`, pass the plugin repository, e.g. "@flutter_plugins", or None for an app without plugins. With `inputs`, omit this argument.   |  omitted |
| <a id="flutter_android_app-maven_repo"></a>maven_repo |  optional Maven repository alias. With plugins it must resolve to the same canonical repository selected by the project; without plugins it defaults to `@flutter_maven` and may be overridden. With `inputs=`, an explicit value must match that inputs target's Maven repository.   |  `None` |
| <a id="flutter_android_app-manifest"></a>manifest |  the app's AndroidManifest.xml. Stamped with the core's version.   |  `"src/main/AndroidManifest.xml"` |
| <a id="flutter_android_app-manifest_values"></a>manifest_values |  values the manifest does not carry. `applicationId` is required. `applicationName`, `minSdkVersion` and `targetSdkVersion` default to Flutter's values. `versionCode` and `versionName` are refused: the version comes from pubspec.yaml.   |  `{}` |
| <a id="flutter_android_app-resource_files"></a>resource_files |  the app's resources. Defaults to a nonempty `src/main/res/**`; `[]` opts out.   |  `None` |
| <a id="flutter_android_app-debug_manifest"></a>debug_manifest |  a manifest merged in debug mode only. Defaults to `src/debug/AndroidManifest.xml`, skipped when absent. An explicit path must exist. None opts out.   |  omitted |
| <a id="flutter_android_app-apk_check"></a>apk_check |  whether to declare `<name>_check_test`, the APK's native-library check.   |  `True` |
| <a id="flutter_android_app-deps"></a>deps |  the app's own targets. The inputs target is appended.   |  `[]` |
| <a id="flutter_android_app-test_apps"></a>test_apps |  a dictionary from APK suffix to either macro-core settings (`entrypoint`, `srcs`, `dart_defines`, optional `app`) or a prebuilt `flutter_debug_core` label under `core`. Each entry also accepts Android binary attributes; `deps` append to the app's dependencies. Generated APKs and check targets are debug-only, `testonly` by default, and `manual`.   |  `{}` |
| <a id="flutter_android_app-integration_tests"></a>integration_tests |  integration-test labels (or a label-to-attribute dict). Each declares `<name>_<test>` as a debug APK and `<name>_<test>_test` as its adb runner. `shard_count` is refused.   |  `[]` |
| <a id="flutter_android_app-integration_test_defaults"></a>integration_test_defaults |  loading-time attributes shared by the generated integration runner tests, overridden by each entry's attributes. `grant_permissions` (default True) grants the runtime permissions the manifest requests at install (`adb install -g`); special app-op permissions are not covered. False leaves the post-install state, so the app prompts, for testing permission flows.   |  `{}` |
| <a id="flutter_android_app-kwargs"></a>kwargs |  forwarded to android_binary, and tags and visibility also to `<name>_check_test`. `assets` and `assets_dir` are set by the macro and refused here.   |  none |


<a id="flutter_android_compile_sdk_library"></a>

## flutter_android_compile_sdk_library

<pre>
load("@rules_flutter_android//flutter:defs.bzl", "flutter_android_compile_sdk_library")

flutter_android_compile_sdk_library(<a href="#flutter_android_compile_sdk_library-name">name</a>, <a href="#flutter_android_compile_sdk_library-compile_sdk">compile_sdk</a>, <a href="#flutter_android_compile_sdk_library-library_rule">library_rule</a>, <a href="#flutter_android_compile_sdk_library-deps">deps</a>, <a href="#flutter_android_compile_sdk_library-library_kwargs">**library_kwargs</a>)
</pre>

Declares an Android library compiled against an installed SDK level.

Dependencies retain the build's SDK configuration. For Kotlin libraries,
`module_name` defaults to the name the unwrapped target would use.


**PARAMETERS**


| Name  | Description | Default Value |
| :------------- | :------------- | :------------- |
| <a id="flutter_android_compile_sdk_library-name"></a>name |  Public target name.   |  none |
| <a id="flutter_android_compile_sdk_library-compile_sdk"></a>compile_sdk |  Installed Android SDK level.   |  none |
| <a id="flutter_android_compile_sdk_library-library_rule"></a>library_rule |  Android library rule to invoke.   |  none |
| <a id="flutter_android_compile_sdk_library-deps"></a>deps |  Dependencies, optionally selected by configuration.   |  none |
| <a id="flutter_android_compile_sdk_library-library_kwargs"></a>library_kwargs |  Additional arguments to the library rule.   |  none |


<a id="flutter_assets"></a>

## flutter_assets

<pre>
load("@rules_flutter_android//flutter:defs.bzl", "flutter_assets")

flutter_assets(<a href="#flutter_assets-name">name</a>, <a href="#flutter_assets-target_platforms">target_platforms</a>, <a href="#flutter_assets-native_build_env">native_build_env</a>, *, <a href="#flutter_assets-pubspec">pubspec</a>, <a href="#flutter_assets-package_config">package_config</a>, <a href="#flutter_assets-pub_srcs">pub_srcs</a>,
               <a href="#flutter_assets-kwargs">**kwargs</a>)
</pre>

Declares a public FlutterAssets action with Android target slices.

**PARAMETERS**


| Name  | Description | Default Value |
| :------------- | :------------- | :------------- |
| <a id="flutter_assets-name"></a>name |  Name of the generated target.   |  none |
| <a id="flutter_assets-target_platforms"></a>target_platforms |  Android target platforms whose slices are bundled.   |  none |
| <a id="flutter_assets-native_build_env"></a>native_build_env |  Native build environment label.   |  `Label("@rules_flutter_android//flutter:native_build_env")` |
| <a id="flutter_assets-pubspec"></a>pubspec |  The flutter_pubspec target for the app.   |  none |
| <a id="flutter_assets-package_config"></a>package_config |  The pub hub's project_package_config.json.   |  none |
| <a id="flutter_assets-pub_srcs"></a>pub_srcs |  The pub hub's all target, as a list of labels.   |  none |
| <a id="flutter_assets-kwargs"></a>kwargs |  Forwarded to the core flutter_assets rule. Pass target_slices to reuse declared slices instead of creating them from target_platforms.   |  none |


<a id="flutter_plugin_deps_guards"></a>

## flutter_plugin_deps_guards

<pre>
load("@rules_flutter_android//flutter:defs.bzl", "flutter_plugin_deps_guards")

flutter_plugin_deps_guards(<a href="#flutter_plugin_deps_guards-name">name</a>, <a href="#flutter_plugin_deps_guards-plugins">plugins</a>, <a href="#flutter_plugin_deps_guards-committed">committed</a>, <a href="#flutter_plugin_deps_guards-tags">tags</a>, <a href="#flutter_plugin_deps_guards-visibility">visibility</a>)
</pre>

Checks and updates the committed Maven segment generated by a plugin hub.

**PARAMETERS**


| Name  | Description | Default Value |
| :------------- | :------------- | :------------- |
| <a id="flutter_plugin_deps_guards-name"></a>name |  Prefix for the generated targets.   |  `"plugin_deps"` |
| <a id="flutter_plugin_deps_guards-plugins"></a>plugins |  Plugin repository.   |  `"@flutter_plugins"` |
| <a id="flutter_plugin_deps_guards-committed"></a>committed |  Committed Maven segment.   |  `"//:plugin_deps.MODULE.bazel"` |
| <a id="flutter_plugin_deps_guards-tags"></a>tags |  Tags for the generated targets.   |  `[]` |
| <a id="flutter_plugin_deps_guards-visibility"></a>visibility |  Visibility of the generated targets.   |  `None` |


