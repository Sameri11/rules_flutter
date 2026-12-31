<!-- Generated with Stardoc: http://skydoc.bazel.build -->

Public building blocks for hand-wired Flutter targets.

<a id="dart_test_deps"></a>

## dart_test_deps

<pre>
load("@rules_flutter_core//flutter:composition.bzl", "dart_test_deps")

dart_test_deps(<a href="#dart_test_deps-name">name</a>, <a href="#dart_test_deps-hub">hub</a>, <a href="#dart_test_deps-libraries">libraries</a>, <a href="#dart_test_deps-lock_name">lock_name</a>, <a href="#dart_test_deps-package_config">package_config</a>, <a href="#dart_test_deps-packages">packages</a>, <a href="#dart_test_deps-pub_srcs">pub_srcs</a>)
</pre>

The debug kernel of a pub hub's direct packages, shared by its host tests.

One per `pub.lock` hub, declared in the hub's BUILD file. Its entrypoint imports the
`package:` libraries of every direct main and dev package (`<name>/<name>.dart`, or
the top-level libraries of an SDK package without one), and the driver. Every test
kernel on the hub passes it to frontend_server as --import-dill, so libraries it
holds are not recompiled per test.

It is built with the test kernel's flags and no dart_defines: a pub package in it
sees the fixed debug defines only. A test's own defines reach the app's and the
test's libraries, which compile per test.

**ATTRIBUTES**


| Name  | Description | Type | Mandatory | Default |
| :------------- | :------------- | :------------- | :------------- | :------------- |
| <a id="dart_test_deps-name"></a>name |  A unique name for this target.   | <a href="https://bazel.build/concepts/labels#target-names">Name</a> | required |  |
| <a id="dart_test_deps-hub"></a>hub |  The hub's repository name prefix; its packages' repositories are `<hub>-<name>`.   | String | required |  |
| <a id="dart_test_deps-libraries"></a>libraries |  The `package:` URIs of the direct packages' libraries, from the hub.   | List of strings | required |  |
| <a id="dart_test_deps-lock_name"></a>lock_name |  The hub's name in pub.lock, shown in errors and in the generated entrypoint.   | String | required |  |
| <a id="dart_test_deps-package_config"></a>package_config |  The pub hub's `package_config.json`.   | <a href="https://bazel.build/concepts/labels">Label</a> | required |  |
| <a id="dart_test_deps-packages"></a>packages |  The names of the direct packages, which the errors are attributed to.   | List of strings | required |  |
| <a id="dart_test_deps-pub_srcs"></a>pub_srcs |  The pub hub's `:lib`.   | <a href="https://bazel.build/concepts/labels">List of labels</a> | required |  |


<a id="flutter_assets"></a>

## flutter_assets

<pre>
load("@rules_flutter_core//flutter:composition.bzl", "flutter_assets")

flutter_assets(<a href="#flutter_assets-name">name</a>, <a href="#flutter_assets-assets">assets</a>, <a href="#flutter_assets-native_build_env">native_build_env</a>, <a href="#flutter_assets-package_config">package_config</a>, <a href="#flutter_assets-path_deps">path_deps</a>, <a href="#flutter_assets-pub_srcs">pub_srcs</a>, <a href="#flutter_assets-pubspec">pubspec</a>,
               <a href="#flutter_assets-target_slices">target_slices</a>)
</pre>

Produces a flutter_assets/ tree (AssetManifest.bin, FontManifest.json,
NOTICES.Z, fonts, shaders, declared assets) for packaging into an APK.

Mode-independent, and free of app Dart: it takes no sources, entrypoint or kernel, and
its action key is the same under every `@rules_flutter_core//flutter:mode`. flutter_tools still compiles the
stub's package closure for record-use, so SDK and pub/path `.dart` are inputs; app `lib/`
is not. The debug kernel and snapshots are not part of it: the core's debug
asset bundle adds them.

It fails, when the action runs, on a pubspec with `deferred-components:` or an
asset `transformers:`: rules_flutter supports neither.

The action runs `flutter build bundle --release` against a generated stub
entrypoint, because flutter_tools derives the project directory from `--target`.

**ATTRIBUTES**


| Name  | Description | Type | Mandatory | Default |
| :------------- | :------------- | :------------- | :------------- | :------------- |
| <a id="flutter_assets-name"></a>name |  A unique name for this target.   | <a href="https://bazel.build/concepts/labels#target-names">Name</a> | required |  |
| <a id="flutter_assets-assets"></a>assets |  Files declared under `assets:` in pubspec.yaml.   | <a href="https://bazel.build/concepts/labels">List of labels</a> | optional |  `[]`  |
| <a id="flutter_assets-native_build_env"></a>native_build_env |  The native build environment: shell exports and the input files they read, provided by a platform-specific native build environment rule. Omit it for a build that has no native SDK.   | <a href="https://bazel.build/concepts/labels">Label</a> | optional |  `None`  |
| <a id="flutter_assets-package_config"></a>package_config |  The pub hub's `project_package_config.json`, staged as the project's `.dart_tool/package_config.json`. Its rootUris are relative to that directory.   | <a href="https://bazel.build/concepts/labels">Label</a> | required |  |
| <a id="flutter_assets-path_deps"></a>path_deps |  Sources of `path:` dependencies, staged and declared. This rule does not check that the list is complete; `pub_path_deps_check` does.   | <a href="https://bazel.build/concepts/labels">List of labels</a> | optional |  `[]`  |
| <a id="flutter_assets-pub_srcs"></a>pub_srcs |  The pub hub's `:all`: hosted package files and `package_graph.json`.   | <a href="https://bazel.build/concepts/labels">List of labels</a> | required |  |
| <a id="flutter_assets-pubspec"></a>pubspec |  A flutter_pubspec target.<br><br>`flutter build bundle` parses the pubspec itself -- assets, fonts and uses-material-design all come from it -- so this rule stages the file rather than a fact read out of it.   | <a href="https://bazel.build/concepts/labels">Label</a> | required |  |
| <a id="flutter_assets-target_slices"></a>target_slices |  Target slices to bundle for. Required, always a list. Pass a `flutter_target_slices` target, or a target of a rule made by `flutter_target_slices_rule`.<br><br>`flutter build bundle` runs once per target slice inside this action, because NativeAssetsManifest.json is keyed by target architecture. The manifests are merged and everything else is compared, so an architecture-varying bundle fails instead of shipping.   | <a href="https://bazel.build/concepts/labels">List of labels</a> | required |  |


<a id="flutter_target_slices"></a>

## flutter_target_slices

<pre>
load("@rules_flutter_core//flutter:composition.bzl", "flutter_target_slices")

flutter_target_slices(<a href="#flutter_target_slices-name">name</a>, <a href="#flutter_target_slices-target_platforms">target_platforms</a>, <a href="#flutter_target_slices-targets">targets</a>)
</pre>

Provides target-slice metadata for each listed platform.

**ATTRIBUTES**


| Name  | Description | Type | Mandatory | Default |
| :------------- | :------------- | :------------- | :------------- | :------------- |
| <a id="flutter_target_slices-name"></a>name |  A unique name for this target.   | <a href="https://bazel.build/concepts/labels#target-names">Name</a> | required |  |
| <a id="flutter_target_slices-target_platforms"></a>target_platforms |  The platform labels to slice, in order. Each slice is built in the configuration of its platform.   | <a href="https://bazel.build/concepts/labels">List of labels</a> | required |  |
| <a id="flutter_target_slices-targets"></a>targets |  Leave unset. Each platform's target toolchain is then read, and a platform without one reports empty values. The provider this attribute requires is not public.   | <a href="https://bazel.build/concepts/labels">List of labels</a> | optional |  internal default  |


<a id="pub_lock_check"></a>

## pub_lock_check

<pre>
load("@rules_flutter_core//flutter:composition.bzl", "pub_lock_check")

pub_lock_check(<a href="#pub_lock_check-name">name</a>, <a href="#pub_lock_check-checker">checker</a>, <a href="#pub_lock_check-git">git</a>, <a href="#pub_lock_check-git_cache">git_cache</a>, <a href="#pub_lock_check-hub">hub</a>, <a href="#pub_lock_check-lock">lock</a>, <a href="#pub_lock_check-package_config">package_config</a>, <a href="#pub_lock_check-pub_srcs">pub_srcs</a>, <a href="#pub_lock_check-root">root</a>,
               <a href="#pub_lock_check-validation_manifests">validation_manifests</a>)
</pre>

Validates a pub hub's `pubspec.lock` against the Flutter SDK and the fetched packages.

Each pub hub declares one as `@<hub>//:lock_check`. `flutter_core` and `flutter_package` run it
during build validation while the `@rules_flutter_core//flutter:check_pub_lock` flag is
true, its default.

**ATTRIBUTES**


| Name  | Description | Type | Mandatory | Default |
| :------------- | :------------- | :------------- | :------------- | :------------- |
| <a id="pub_lock_check-name"></a>name |  A unique name for this target.   | <a href="https://bazel.build/concepts/labels#target-names">Name</a> | required |  |
| <a id="pub_lock_check-checker"></a>checker |  The validator script. Leave unset.   | <a href="https://bazel.build/concepts/labels">Label</a> | optional |  internal default  |
| <a id="pub_lock_check-git"></a>git |  A Git executable. Required when git_cache is not empty; the check fails without it.   | <a href="https://bazel.build/concepts/labels">Label</a> | optional |  `None`  |
| <a id="pub_lock_check-git_cache"></a>git_cache |  Files from the cache of each git package, keyed by label, with the package name as value. The pub hub fills it for the lock's git packages.   | <a href="https://bazel.build/rules/lib/core/dict">Dictionary: Label -> String</a> | optional |  `{}`  |
| <a id="pub_lock_check-hub"></a>hub |  The pub hub's name. The validator receives it as an argument.   | String | required |  |
| <a id="pub_lock_check-lock"></a>lock |  The hub's pubspec.lock.   | <a href="https://bazel.build/concepts/labels">Label</a> | required |  |
| <a id="pub_lock_check-package_config"></a>package_config |  The resolved package_config.json that the lock is checked against.   | <a href="https://bazel.build/concepts/labels">Label</a> | required |  |
| <a id="pub_lock_check-pub_srcs"></a>pub_srcs |  The hub's package sources, which offline validation reads.   | <a href="https://bazel.build/concepts/labels">List of labels</a> | required |  |
| <a id="pub_lock_check-root"></a>root |  The root package the lock describes, named in validation failures.   | String | required |  |
| <a id="pub_lock_check-validation_manifests"></a>validation_manifests |  The validation manifests: the root pubspec.yaml, validation_manifest_exec_paths.json and the member pubspec.yaml files.   | <a href="https://bazel.build/concepts/labels">Label</a> | required |  |


<a id="pub_path_deps_check"></a>

## pub_path_deps_check

<pre>
load("@rules_flutter_core//flutter:composition.bzl", "pub_path_deps_check")

pub_path_deps_check(<a href="#pub_path_deps_check-name">name</a>, <a href="#pub_path_deps_check-path_deps">path_deps</a>, <a href="#pub_path_deps_check-pubspec_lock">pubspec_lock</a>)
</pre>

Fails the build if a `path:` dependency is not declared in path_deps.

The `flutter_core` and `flutter_package` macros run this validation automatically.
Use this target to check a `pubspec.lock` that is not owned by either macro.

**ATTRIBUTES**


| Name  | Description | Type | Mandatory | Default |
| :------------- | :------------- | :------------- | :------------- | :------------- |
| <a id="pub_path_deps_check-name"></a>name |  A unique name for this target.   | <a href="https://bazel.build/concepts/labels#target-names">Name</a> | required |  |
| <a id="pub_path_deps_check-path_deps"></a>path_deps |  Sources of the `path:` dependencies. Each `path:` dependency in the lock needs at least one file under its directory.   | <a href="https://bazel.build/concepts/labels">List of labels</a> | optional |  `[]`  |
| <a id="pub_path_deps_check-pubspec_lock"></a>pubspec_lock |  The pubspec.lock to check.   | <a href="https://bazel.build/concepts/labels">Label</a> | required |  |


<a id="pub_plugins_check"></a>

## pub_plugins_check

<pre>
load("@rules_flutter_core//flutter:composition.bzl", "pub_plugins_check")

pub_plugins_check(<a href="#pub_plugins_check-name">name</a>, <a href="#pub_plugins_check-committed">committed</a>, <a href="#pub_plugins_check-expected">expected</a>, <a href="#pub_plugins_check-updater">updater</a>)
</pre>

Fails when a committed file differs from the file generated by the pub hub.

**ATTRIBUTES**


| Name  | Description | Type | Mandatory | Default |
| :------------- | :------------- | :------------- | :------------- | :------------- |
| <a id="pub_plugins_check-name"></a>name |  A unique name for this target.   | <a href="https://bazel.build/concepts/labels#target-names">Name</a> | required |  |
| <a id="pub_plugins_check-committed"></a>committed |  The checked-in generated file.   | <a href="https://bazel.build/concepts/labels">Label</a> | required |  |
| <a id="pub_plugins_check-expected"></a>expected |  The generated file from the pub hub.   | <a href="https://bazel.build/concepts/labels">Label</a> | required |  |
| <a id="pub_plugins_check-updater"></a>updater |  Optional updater command to print when this guard drifts.   | <a href="https://bazel.build/concepts/labels">Label</a> | optional |  `None`  |


<a id="pub_workspace"></a>

## pub_workspace

<pre>
load("@rules_flutter_core//flutter:composition.bzl", "pub_workspace")

pub_workspace(<a href="#pub_workspace-name">name</a>, <a href="#pub_workspace-member_debug">member_debug</a>, <a href="#pub_workspace-member_path_deps">member_path_deps</a>, <a href="#pub_workspace-member_paths">member_paths</a>, <a href="#pub_workspace-member_release">member_release</a>, <a href="#pub_workspace-root_debug">root_debug</a>,
              <a href="#pub_workspace-root_path_deps">root_path_deps</a>, <a href="#pub_workspace-root_release">root_release</a>)
</pre>

Selects each workspace member's and the root's debug and release registrants and path-dependency files.

Provides PubWorkspaceInfo. Each member's files are read from the position of its path in member_paths.

**ATTRIBUTES**


| Name  | Description | Type | Mandatory | Default |
| :------------- | :------------- | :------------- | :------------- | :------------- |
| <a id="pub_workspace-name"></a>name |  A unique name for this target.   | <a href="https://bazel.build/concepts/labels#target-names">Name</a> | required |  |
| <a id="pub_workspace-member_debug"></a>member_debug |  The debug plugin registrant of each member, in member_paths order.   | <a href="https://bazel.build/concepts/labels">List of labels</a> | optional |  `[]`  |
| <a id="pub_workspace-member_path_deps"></a>member_path_deps |  The path-dependency JSON file of each member, in member_paths order.   | <a href="https://bazel.build/concepts/labels">List of labels</a> | optional |  `[]`  |
| <a id="pub_workspace-member_paths"></a>member_paths |  The workspace member paths, relative to the workspace root. The member_ lists below are parallel to it.   | List of strings | optional |  `[]`  |
| <a id="pub_workspace-member_release"></a>member_release |  The release plugin registrant of each member, in member_paths order.   | <a href="https://bazel.build/concepts/labels">List of labels</a> | optional |  `[]`  |
| <a id="pub_workspace-root_debug"></a>root_debug |  The debug plugin registrant of the workspace root.   | <a href="https://bazel.build/concepts/labels">Label</a> | required |  |
| <a id="pub_workspace-root_path_deps"></a>root_path_deps |  The path-dependency JSON file of the workspace root.   | <a href="https://bazel.build/concepts/labels">Label</a> | required |  |
| <a id="pub_workspace-root_release"></a>root_release |  The release plugin registrant of the workspace root.   | <a href="https://bazel.build/concepts/labels">Label</a> | required |  |


<a id="FlutterArtifactInfo"></a>

## FlutterArtifactInfo

<pre>
load("@rules_flutter_core//flutter:composition.bzl", "FlutterArtifactInfo")

FlutterArtifactInfo(<a href="#FlutterArtifactInfo-mode">mode</a>, <a href="#FlutterArtifactInfo-target_slice">target_slice</a>, <a href="#FlutterArtifactInfo-aot">aot</a>, <a href="#FlutterArtifactInfo-aot_kind">aot_kind</a>, <a href="#FlutterArtifactInfo-assets">assets</a>, <a href="#FlutterArtifactInfo-kernel">kernel</a>, <a href="#FlutterArtifactInfo-kernel_free_assets">kernel_free_assets</a>)
</pre>

A configured Flutter artifact set for one target slice.

**FIELDS**

| Name  | Description |
| :------------- | :------------- |
| <a id="FlutterArtifactInfo-mode"></a>mode |  release or debug.    |
| <a id="FlutterArtifactInfo-target_slice"></a>target_slice |  Stable platform slice identifier, or None on a host build.    |
| <a id="FlutterArtifactInfo-aot"></a>aot |  The target platform's AOT artifact, or None under debug.    |
| <a id="FlutterArtifactInfo-aot_kind"></a>aot_kind |  The platform-declared AOT artifact kind, or None under debug.    |
| <a id="FlutterArtifactInfo-assets"></a>assets |  Directory: the flutter_assets bundle with any debug overlay.    |
| <a id="FlutterArtifactInfo-kernel"></a>kernel |  The debug JIT kernel, or None under release.    |
| <a id="FlutterArtifactInfo-kernel_free_assets"></a>kernel_free_assets |  Directory: debug assets with snapshots but no kernel, or release assets.    |


<a id="FlutterCoreInfo"></a>

## FlutterCoreInfo

<pre>
load("@rules_flutter_core//flutter:composition.bzl", "FlutterCoreInfo")

FlutterCoreInfo(<a href="#FlutterCoreInfo-package_config">package_config</a>, <a href="#FlutterCoreInfo-pub_srcs">pub_srcs</a>, <a href="#FlutterCoreInfo-srcs">srcs</a>, <a href="#FlutterCoreInfo-path_deps">path_deps</a>, <a href="#FlutterCoreInfo-debug_registrant">debug_registrant</a>, <a href="#FlutterCoreInfo-registrant_path">registrant_path</a>, <a href="#FlutterCoreInfo-lib">lib</a>,
                <a href="#FlutterCoreInfo-mode_free_assets">mode_free_assets</a>, <a href="#FlutterCoreInfo-workspace_path">workspace_path</a>, <a href="#FlutterCoreInfo-native_link_outputs">native_link_outputs</a>)
</pre>

Kernel inputs, debug registrant, and per-platform mode-free assets for flutter_debug_core.

**FIELDS**

| Name  | Description |
| :------------- | :------------- |
| <a id="FlutterCoreInfo-package_config"></a>package_config |  File: the pub hub's package_config.json.    |
| <a id="FlutterCoreInfo-pub_srcs"></a>pub_srcs |  list of File: the hub's packageUri trees.    |
| <a id="FlutterCoreInfo-srcs"></a>srcs |  list of File: the app's Dart sources, for change detection.    |
| <a id="FlutterCoreInfo-path_deps"></a>path_deps |  list of File: sources of path dependencies.    |
| <a id="FlutterCoreInfo-debug_registrant"></a>debug_registrant |  File or None: the debug plugin registrant.    |
| <a id="FlutterCoreInfo-registrant_path"></a>registrant_path |  str: the registrant's path within its package, as a package: URI suffix.    |
| <a id="FlutterCoreInfo-lib"></a>lib |  str: the app's lib/ prefix in the execroot; an entrypoint under it compiles as package:, under its own name.    |
| <a id="FlutterCoreInfo-mode_free_assets"></a>mode_free_assets |  File: the mode-free neutral asset tree for the selected platform configuration.    |
| <a id="FlutterCoreInfo-workspace_path"></a>workspace_path |  str: workspace member path, or empty for root semantics.    |
| <a id="FlutterCoreInfo-native_link_outputs"></a>native_link_outputs |  depset of File: linked native outputs for the selected platform.    |


<a id="FlutterHookOutputsInfo"></a>

## FlutterHookOutputsInfo

<pre>
load("@rules_flutter_core//flutter:composition.bzl", "FlutterHookOutputsInfo")

FlutterHookOutputsInfo(<a href="#FlutterHookOutputsInfo-target_os">target_os</a>, <a href="#FlutterHookOutputsInfo-manifest">manifest</a>, <a href="#FlutterHookOutputsInfo-supplied_packages">supplied_packages</a>, <a href="#FlutterHookOutputsInfo-link_inputs">link_inputs</a>, <a href="#FlutterHookOutputsInfo-link_outputs">link_outputs</a>,
                       <a href="#FlutterHookOutputsInfo-link_toolchain">link_toolchain</a>)
</pre>

Platform-neutral native outputs for one Target OS.

The manifest JSON contains `target_os`, `slices` (`slice id` to opaque
`code_config` JSON), and `packages` (package name to version plus either
`empty: true` or `assets` with id, file and `link_mode` (`static` or
`dynamic_bundled`). A routed package also has `link_to`, per-slice
`link_inputs` and `debug_assets` for the unlinked form. `link_outputs` maps
slice ids and asset ids to file names, so analysis can declare files without
reading the generated manifest.

**FIELDS**

| Name  | Description |
| :------------- | :------------- |
| <a id="FlutterHookOutputsInfo-target_os"></a>target_os |  Target OS represented by the manifest.    |
| <a id="FlutterHookOutputsInfo-manifest"></a>manifest |  Recipe manifest for this Target OS.    |
| <a id="FlutterHookOutputsInfo-supplied_packages"></a>supplied_packages |  Package names whose recipes supply native outputs.    |
| <a id="FlutterHookOutputsInfo-link_inputs"></a>link_inputs |  Native files consumed by link hooks.    |
| <a id="FlutterHookOutputsInfo-link_outputs"></a>link_outputs |  Expected dynamic output filenames keyed by slice id and asset id.    |
| <a id="FlutterHookOutputsInfo-link_toolchain"></a>link_toolchain |  Platform-provided link toolchain inputs.    |


<a id="FlutterIntegrationTestInfo"></a>

## FlutterIntegrationTestInfo

<pre>
load("@rules_flutter_core//flutter:composition.bzl", "FlutterIntegrationTestInfo")

FlutterIntegrationTestInfo(<a href="#FlutterIntegrationTestInfo-core">core</a>)
</pre>

Metadata for a declared integration test, independent of its platform runner.

**FIELDS**

| Name  | Description |
| :------------- | :------------- |
| <a id="FlutterIntegrationTestInfo-core"></a>core |  The debug core artifact for this integration test.    |


<a id="FlutterNativeBuildEnvInfo"></a>

## FlutterNativeBuildEnvInfo

<pre>
load("@rules_flutter_core//flutter:composition.bzl", "FlutterNativeBuildEnvInfo")

FlutterNativeBuildEnvInfo(<a href="#FlutterNativeBuildEnvInfo-exports">exports</a>, <a href="#FlutterNativeBuildEnvInfo-files">files</a>)
</pre>

Shell exports and input files a native build environment provides.

**FIELDS**

| Name  | Description |
| :------------- | :------------- |
| <a id="FlutterNativeBuildEnvInfo-exports"></a>exports |  String: newline-terminated shell statements, or empty.    |
| <a id="FlutterNativeBuildEnvInfo-files"></a>files |  depset of File: inputs the exports read.    |


<a id="FlutterPubspecInfo"></a>

## FlutterPubspecInfo

<pre>
load("@rules_flutter_core//flutter:composition.bzl", "FlutterPubspecInfo")

FlutterPubspecInfo(<a href="#FlutterPubspecInfo-src">src</a>, <a href="#FlutterPubspecInfo-package_name">package_name</a>, <a href="#FlutterPubspecInfo-build_name">build_name</a>, <a href="#FlutterPubspecInfo-build_number">build_number</a>)
</pre>

Facts read out of an app's pubspec.yaml.

**FIELDS**

| Name  | Description |
| :------------- | :------------- |
| <a id="FlutterPubspecInfo-src"></a>src |  The pubspec.yaml itself, for tools that parse it in full.    |
| <a id="FlutterPubspecInfo-package_name"></a>package_name |  File holding the Dart package name.    |
| <a id="FlutterPubspecInfo-build_name"></a>build_name |  File holding Flutter's build name.    |
| <a id="FlutterPubspecInfo-build_number"></a>build_number |  File holding Flutter's build number.    |


<a id="PubWorkspaceInfo"></a>

## PubWorkspaceInfo

<pre>
load("@rules_flutter_core//flutter:composition.bzl", "PubWorkspaceInfo")

PubWorkspaceInfo(<a href="#PubWorkspaceInfo-members">members</a>, <a href="#PubWorkspaceInfo-root">root</a>)
</pre>

Selected pub files for a workspace root and its members.

**FIELDS**

| Name  | Description |
| :------------- | :------------- |
| <a id="PubWorkspaceInfo-members"></a>members |  dict of member path to a struct with `debug`, `release` and `path_deps` File fields.    |
| <a id="PubWorkspaceInfo-root"></a>root |  A struct with `debug`, `release` and `path_deps` File fields for the workspace root.    |


<a id="flutter_debug_core"></a>

## flutter_debug_core

<pre>
load("@rules_flutter_core//flutter:composition.bzl", "flutter_debug_core")

flutter_debug_core(<a href="#flutter_debug_core-name">name</a>, <a href="#flutter_debug_core-app">app</a>, <a href="#flutter_debug_core-entrypoint">entrypoint</a>, <a href="#flutter_debug_core-platforms">platforms</a>, <a href="#flutter_debug_core-dart_defines">dart_defines</a>, <a href="#flutter_debug_core-srcs">srcs</a>, <a href="#flutter_debug_core-kwargs">**kwargs</a>)
</pre>

Declares a debug artifact of an app's core, compiled from another entrypoint.

The artifact is debug only: a release configuration reports it incompatible,
and it is `manual` by default, so `bazel build //...` does not build it.


**PARAMETERS**


| Name  | Description | Default Value |
| :------------- | :------------- | :------------- |
| <a id="flutter_debug_core-name"></a>name |  the artifact's target name.   |  required |
| <a id="flutter_debug_core-app"></a>app |  the app's `flutter_core` target. It may be in another package, under restrictive visibility, or an alias; only its own visibility applies.   |  required |
| <a id="flutter_debug_core-entrypoint"></a>entrypoint |  the Dart file compiled as `main`. A file under the app's lib/ compiles as `package:<app>/...`; other files compile by their execroot path.   |  required |
| <a id="flutter_debug_core-platforms"></a>platforms |  descriptors returned by flutter_platform; required to select the platform-specific neutral bundle and asset tree.   |  required |
| <a id="flutter_debug_core-dart_defines"></a>dart_defines |  `-D` constants of this artifact's kernel. The app's are not inherited.   |  `{}` |
| <a id="flutter_debug_core-srcs"></a>srcs |  Dart files outside lib/ that the entrypoint imports by relative path, such as helpers under integration_test/. They must be declared for the kernel's sandbox.   |  `[]` |
| <a id="flutter_debug_core-kwargs"></a>`**kwargs` |  `tags`, default ["manual"]; `target_compatible_with`, combined with the debug-only constraint; `testonly` for every helper; and `visibility` for the artifact.   |  not applicable |


<a id="flutter_pubspec"></a>

## flutter_pubspec

<pre>
load("@rules_flutter_core//flutter:composition.bzl", "flutter_pubspec")

flutter_pubspec(<a href="#flutter_pubspec-name">name</a>, <a href="#flutter_pubspec-src">src</a>, <a href="#flutter_pubspec-kwargs">**kwargs</a>)
</pre>

An app's pubspec.yaml, with its facts split one per file.

Both arguments default, because both have exactly one right answer: pub
mandates the filename `pubspec.yaml`, and an app has one pubspec. So the
usual declaration carries no information and is written without arguments:

    flutter_pubspec()

    flutter_core(name = "app", pub = "@pub", platforms = [platform])

The defaults live here rather than on the rule's attribute deliberately. A
label default on a rule resolves in the package that *defines* the rule, so
`src = "pubspec.yaml"` there would name the rule's own package's file for
every consumer. A macro expands in the caller's package, where the same
string means what a reader expects.


**PARAMETERS**


| Name  | Description | Default Value |
| :------------- | :------------- | :------------- |
| <a id="flutter_pubspec-name"></a>name |  the target name. Defaults to `pubspec`, so consumers can rely on `:pubspec` naming an app's facts.   |  `"pubspec"` |
| <a id="flutter_pubspec-src"></a>src |  the pubspec. Defaults to `pubspec.yaml` beside the BUILD file.   |  `"pubspec.yaml"` |
| <a id="flutter_pubspec-kwargs"></a>`**kwargs` |  visibility, tags.   |  not applicable |


