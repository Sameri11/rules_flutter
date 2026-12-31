<!-- Generated with Stardoc: http://skydoc.bazel.build -->

Public building blocks for hand-wired Flutter Android targets.

## FLUTTER_EMBEDDING_ARTIFACTS

```starlark
load("@rules_flutter_android//flutter:composition.bzl", "FLUTTER_EMBEDDING_ARTIFACTS")
```

The Maven coordinates (`group:artifact:version`) of the AndroidX and ReLinker libraries that the
Flutter Android embedding needs at runtime. The embedding jar is fetched without
them, so a hand-wired target that uses the embedding depends on them too.
`flutter_embedding_deps` turns them into labels.

<a id="flutter_android_kernel_overlay"></a>

## flutter_android_kernel_overlay

<pre>
load("@rules_flutter_android//flutter:composition.bzl", "flutter_android_kernel_overlay")

flutter_android_kernel_overlay(<a href="#flutter_android_kernel_overlay-name">name</a>, <a href="#flutter_android_kernel_overlay-binary">binary</a>, <a href="#flutter_android_kernel_overlay-debug_key">debug_key</a>, <a href="#flutter_android_kernel_overlay-debug_signing_keys">debug_signing_keys</a>,
                               <a href="#flutter_android_kernel_overlay-debug_signing_lineage_file">debug_signing_lineage_file</a>, <a href="#flutter_android_kernel_overlay-kernel_free_bundle">kernel_free_bundle</a>, <a href="#flutter_android_kernel_overlay-key_rotation_min_sdk">key_rotation_min_sdk</a>,
                               <a href="#flutter_android_kernel_overlay-zipalign_alignment">zipalign_alignment</a>)
</pre>

Adds the Flutter JIT kernel to a kernel-free Android APK.

**ATTRIBUTES**


| Name  | Description | Type | Mandatory | Default |
| :------------- | :------------- | :------------- | :------------- | :------------- |
| <a id="flutter_android_kernel_overlay-name"></a>name |  A unique name for this target.   | <a href="https://bazel.build/concepts/labels#target-names">Name</a> | required |  |
| <a id="flutter_android_kernel_overlay-binary"></a>binary |  The stock `android_binary` that packages `kernel_free_bundle` as its assets. Its unsigned APK receives the kernel.   | <a href="https://bazel.build/concepts/labels">Label</a> | required |  |
| <a id="flutter_android_kernel_overlay-debug_key"></a>debug_key |  Keystore that signs the debug APK when `debug_signing_keys` is empty. Pass the binary's value.   | <a href="https://bazel.build/concepts/labels">Label</a> | optional |  `"@rules_android//tools/android:debug_keystore"`  |
| <a id="flutter_android_kernel_overlay-debug_signing_keys"></a>debug_signing_keys |  Keystores that sign the debug APK, in signer order. Pass the binary's value.   | <a href="https://bazel.build/concepts/labels">List of labels</a> | optional |  `[]`  |
| <a id="flutter_android_kernel_overlay-debug_signing_lineage_file"></a>debug_signing_lineage_file |  Signing certificate lineage for key rotation. Pass the binary's value.   | <a href="https://bazel.build/concepts/labels">Label</a> | optional |  `None`  |
| <a id="flutter_android_kernel_overlay-kernel_free_bundle"></a>kernel_free_bundle |  The `<inputs>_kernel_free_bundle` target of a `flutter_android_inputs` call. Supplies the debug kernel.   | <a href="https://bazel.build/concepts/labels">Label</a> | required |  |
| <a id="flutter_android_kernel_overlay-key_rotation_min_sdk"></a>key_rotation_min_sdk |  Minimum SDK version for key rotation. Pass the binary's value.   | String | optional |  `""`  |
| <a id="flutter_android_kernel_overlay-zipalign_alignment"></a>zipalign_alignment |  Alignment of uncompressed entries in the final APK. Pass the binary's value.   | Integer | optional |  `4`  |


<a id="flutter_android_manifest"></a>

## flutter_android_manifest

<pre>
load("@rules_flutter_android//flutter:composition.bzl", "flutter_android_manifest")

flutter_android_manifest(<a href="#flutter_android_manifest-name">name</a>, <a href="#flutter_android_manifest-manifest">manifest</a>, <a href="#flutter_android_manifest-pubspec">pubspec</a>)
</pre>

Injects pubspec version facts into an Android manifest.

**ATTRIBUTES**


| Name  | Description | Type | Mandatory | Default |
| :------------- | :------------- | :------------- | :------------- | :------------- |
| <a id="flutter_android_manifest-name"></a>name |  A unique name for this target.   | <a href="https://bazel.build/concepts/labels#target-names">Name</a> | required |  |
| <a id="flutter_android_manifest-manifest"></a>manifest |  The app's AndroidManifest.xml. The output copies it with the pubspec's build name and build number written as the version. It must not declare `android:versionCode` or `android:versionName`.   | <a href="https://bazel.build/concepts/labels">Label</a> | required |  |
| <a id="flutter_android_manifest-pubspec"></a>pubspec |  A flutter_pubspec target. Its build name and build number become the manifest's version.   | <a href="https://bazel.build/concepts/labels">Label</a> | required |  |


<a id="flutter_apk_check"></a>

## flutter_apk_check

<pre>
load("@rules_flutter_android//flutter:composition.bzl", "flutter_apk_check")

flutter_apk_check(<a href="#flutter_apk_check-name">name</a>, <a href="#flutter_apk_check-binary">binary</a>, <a href="#flutter_apk_check-native">native</a>)
</pre>

Fails unless the APK's native libraries are exactly the ones the build declared.

`binary` is the android_binary whose APK is checked. Its AndroidBinaryNativeLibsInfo
names the libraries it links for each split, and the AAR and library archives it
packages for each split. `native` is the `<name>_native` target of each
flutter_android_inputs the binary depends on, read in each split; its files are the
split's declared Flutter libraries.

Per ABI, `lib/<abi>/` must hold exactly the declared names, each with the declared
file's CRC-32, and its .so entries must be stored, so a missing, extra, changed or
deflated library fails. Every mismatch is reported in one run. The expected set also
holds the `lib/<abi>/*.so` entries of each AAR and library archive the binary packages
for the split, with their CRC-32 taken from the archive. A name shipped by a file and
an archive, or by two archives with different bytes, fails.

A split with no Android ABI (no --android_platforms) makes the check's output that
split's failing placeholder, so building the check fails rather than passing unchecked.

**ATTRIBUTES**


| Name  | Description | Type | Mandatory | Default |
| :------------- | :------------- | :------------- | :------------- | :------------- |
| <a id="flutter_apk_check-name"></a>name |  A unique name for this target.   | <a href="https://bazel.build/concepts/labels#target-names">Name</a> | required |  |
| <a id="flutter_apk_check-binary"></a>binary |  The android_binary whose APK and AndroidBinaryNativeLibsInfo are checked.   | <a href="https://bazel.build/concepts/labels">Label</a> | required |  |
| <a id="flutter_apk_check-native"></a>native |  The `<name>_native` targets of the flutter_android_inputs the binary depends on, read in each split. At least one target is required.   | <a href="https://bazel.build/concepts/labels">List of labels</a> | required |  |


<a id="flutter_build_config"></a>

## flutter_build_config

<pre>
load("@rules_flutter_android//flutter:composition.bzl", "flutter_build_config")

flutter_build_config(<a href="#flutter_build_config-name">name</a>, <a href="#flutter_build_config-fields">fields</a>, <a href="#flutter_build_config-package_name">package_name</a>)
</pre>

Generates BuildConfig.java using the package name, selected mode, and extra field declaration lines.

**ATTRIBUTES**


| Name  | Description | Type | Mandatory | Default |
| :------------- | :------------- | :------------- | :------------- | :------------- |
| <a id="flutter_build_config-name"></a>name |  A unique name for this target.   | <a href="https://bazel.build/concepts/labels#target-names">Name</a> | required |  |
| <a id="flutter_build_config-fields"></a>fields |  Raw Java field declaration lines, emitted verbatim after the built-in fields. Entries are joined with no separator, so each one must end with a newline.   | List of strings | optional |  `[]`  |
| <a id="flutter_build_config-package_name"></a>package_name |  Java package name for the generated BuildConfig class.   | String | required |  |


<a id="flutter_hook_outputs"></a>

## flutter_hook_outputs

<pre>
load("@rules_flutter_android//flutter:composition.bzl", "flutter_hook_outputs")

flutter_hook_outputs(<a href="#flutter_hook_outputs-name">name</a>, <a href="#flutter_hook_outputs-contributions">contributions</a>, <a href="#flutter_hook_outputs-link_hook_packages">link_hook_packages</a>, <a href="#flutter_hook_outputs-link_toolchain">link_toolchain</a>, <a href="#flutter_hook_outputs-slices">slices</a>, <a href="#flutter_hook_outputs-target_os">target_os</a>,
                     <a href="#flutter_hook_outputs-versions">versions</a>)
</pre>

Generates one platform's native-output manifest from package recipes.

**ATTRIBUTES**


| Name  | Description | Type | Mandatory | Default |
| :------------- | :------------- | :------------- | :------------- | :------------- |
| <a id="flutter_hook_outputs-name"></a>name |  A unique name for this target.   | <a href="https://bazel.build/concepts/labels#target-names">Name</a> | required |  |
| <a id="flutter_hook_outputs-contributions"></a>contributions |  flutter_native_contribution targets, each mapped to its package name. Contributions whose platform differs from `target_os` are skipped.   | <a href="https://bazel.build/rules/lib/core/dict">Dictionary: Label -> String</a> | optional |  `{}`  |
| <a id="flutter_hook_outputs-link_hook_packages"></a>link_hook_packages |  Package names that provide hook/link.dart.   | <a href="https://bazel.build/rules/lib/core/dict">Dictionary: String -> String</a> | optional |  `{}`  |
| <a id="flutter_hook_outputs-link_toolchain"></a>link_toolchain |  Android NDK tools for link hooks, required when there are link inputs. The plugin hub sets it; the provider it requires is not public.   | <a href="https://bazel.build/concepts/labels">Label</a> | optional |  `None`  |
| <a id="flutter_hook_outputs-slices"></a>slices |  Slice id -> hooks protocol code configuration JSON.   | <a href="https://bazel.build/rules/lib/core/dict">Dictionary: String -> String</a> | optional |  `{}`  |
| <a id="flutter_hook_outputs-target_os"></a>target_os |  Target OS represented by the outputs.   | String | required |  |
| <a id="flutter_hook_outputs-versions"></a>versions |  Package name -> resolved package version.   | <a href="https://bazel.build/rules/lib/core/dict">Dictionary: String -> String</a> | optional |  `{}`  |


<a id="flutter_maven_repository"></a>

## flutter_maven_repository

<pre>
load("@rules_flutter_android//flutter:composition.bzl", "flutter_maven_repository")

flutter_maven_repository(<a href="#flutter_maven_repository-name">name</a>, <a href="#flutter_maven_repository-maven_repo">maven_repo</a>)
</pre>

Provides the canonical name of the Maven repository that a label belongs to, so that plugin and app checks can compare repositories.

**ATTRIBUTES**


| Name  | Description | Type | Mandatory | Default |
| :------------- | :------------- | :------------- | :------------- | :------------- |
| <a id="flutter_maven_repository-name"></a>name |  A unique name for this target.   | <a href="https://bazel.build/concepts/labels#target-names">Name</a> | required |  |
| <a id="flutter_maven_repository-maven_repo"></a>maven_repo |  A label in the Maven repository, such as `@flutter_maven//:pin`. Only its repository is used.   | <a href="https://bazel.build/concepts/labels">Label</a> | required |  |


<a id="flutter_native_files"></a>

## flutter_native_files

<pre>
load("@rules_flutter_android//flutter:composition.bzl", "flutter_native_files")

flutter_native_files(<a href="#flutter_native_files-name">name</a>, <a href="#flutter_native_files-deps">deps</a>, <a href="#flutter_native_files-generated">generated</a>, <a href="#flutter_native_files-slice">slice</a>)
</pre>

One ABI's recipe and generated native libraries, as raw Files.

**ATTRIBUTES**


| Name  | Description | Type | Mandatory | Default |
| :------------- | :------------- | :------------- | :------------- | :------------- |
| <a id="flutter_native_files-name"></a>name |  A unique name for this target.   | <a href="https://bazel.build/concepts/labels#target-names">Name</a> | required |  |
| <a id="flutter_native_files-deps"></a>deps |  flutter_native_contribution targets for this package. Each must target Android. A contribution that has libraries must have one for `slice`. In release builds, a contribution with link_inputs adds no libraries here.   | <a href="https://bazel.build/concepts/labels">List of labels</a> | optional |  `[]`  |
| <a id="flutter_native_files-generated"></a>generated |  Other targets whose default outputs are added as native libraries, after the contributions. Output basenames must be unique across all targets.   | <a href="https://bazel.build/concepts/labels">List of labels</a> | optional |  `[]`  |
| <a id="flutter_native_files-slice"></a>slice |  The ABI name this aggregate serves, such as `arm64-v8a`. Must be one of the ABIS keys.   | String | required |  |


<a id="flutter_native_files_by_abi"></a>

## flutter_native_files_by_abi

<pre>
load("@rules_flutter_android//flutter:composition.bzl", "flutter_native_files_by_abi")

flutter_native_files_by_abi(<a href="#flutter_native_files_by_abi-name">name</a>, <a href="#flutter_native_files_by_abi-abis">abis</a>, <a href="#flutter_native_files_by_abi-libs">libs</a>)
</pre>

Every declared ABI's native library aggregate of one plugin repository, keyed by ABI.

**ATTRIBUTES**


| Name  | Description | Type | Mandatory | Default |
| :------------- | :------------- | :------------- | :------------- | :------------- |
| <a id="flutter_native_files_by_abi-name"></a>name |  A unique name for this target.   | <a href="https://bazel.build/concepts/labels#target-names">Name</a> | required |  |
| <a id="flutter_native_files_by_abi-abis"></a>abis |  The ABI names this plugin repository ships, such as `arm64-v8a`. Each needs exactly one entry in `libs`.   | List of strings | required |  |
| <a id="flutter_native_files_by_abi-libs"></a>libs |  Maps each flutter_native_files target to the ABI it serves. An ABI missing from `abis` fails, and each ABI in `abis` needs exactly one target.   | <a href="https://bazel.build/rules/lib/core/dict">Dictionary: Label -> String</a> | optional |  `{}`  |


<a id="flutter_plugin_registrant"></a>

## flutter_plugin_registrant

<pre>
load("@rules_flutter_android//flutter:composition.bzl", "flutter_plugin_registrant")

flutter_plugin_registrant(<a href="#flutter_plugin_registrant-name">name</a>, <a href="#flutter_plugin_registrant-dev_plugins">dev_plugins</a>, <a href="#flutter_plugin_registrant-order">order</a>, <a href="#flutter_plugin_registrant-plugins">plugins</a>, <a href="#flutter_plugin_registrant-release_order">release_order</a>)
</pre>

Generates GeneratedPluginRegistrant.java from plugin entries; dev_plugins are included only in debug mode.

**ATTRIBUTES**


| Name  | Description | Type | Mandatory | Default |
| :------------- | :------------- | :------------- | :------------- | :------------- |
| <a id="flutter_plugin_registrant-name"></a>name |  A unique name for this target.   | <a href="https://bazel.build/concepts/labels#target-names">Name</a> | required |  |
| <a id="flutter_plugin_registrant-dev_plugins"></a>dev_plugins |  Development plugin entries in name\|fully.qualified.Class format; included only in debug mode.   | List of strings | optional |  `[]`  |
| <a id="flutter_plugin_registrant-order"></a>order |  Preferred plugin name order; unlisted names follow alphabetically.   | List of strings | optional |  `[]`  |
| <a id="flutter_plugin_registrant-plugins"></a>plugins |  Plugin entries in name\|fully.qualified.Class format.   | List of strings | optional |  `[]`  |
| <a id="flutter_plugin_registrant-release_order"></a>release_order |  Override for release mode. Defaults to order.   | List of strings | optional |  `[]`  |


<a id="select_workspace_plugins"></a>

## select_workspace_plugins

<pre>
load("@rules_flutter_android//flutter:composition.bzl", "select_workspace_plugins")

select_workspace_plugins(<a href="#select_workspace_plugins-name">name</a>, <a href="#select_workspace_plugins-core">core</a>, <a href="#select_workspace_plugins-exports">exports</a>, <a href="#select_workspace_plugins-workspace">workspace</a>)
</pre>

Selects one app's plugin targets: the registrant, Android plugin providers and native files of the workspace member that `core` belongs to, or of the root when no member matches.

**ATTRIBUTES**


| Name  | Description | Type | Mandatory | Default |
| :------------- | :------------- | :------------- | :------------- | :------------- |
| <a id="select_workspace_plugins-name"></a>name |  A unique name for this target.   | <a href="https://bazel.build/concepts/labels#target-names">Name</a> | required |  |
| <a id="select_workspace_plugins-core"></a>core |  The flutter_core target whose workspace path selects the member.   | <a href="https://bazel.build/concepts/labels">Label</a> | required |  |
| <a id="select_workspace_plugins-exports"></a>exports |  Extra dependencies of the rule. The rule returns no providers from them.   | <a href="https://bazel.build/concepts/labels">List of labels</a> | optional |  `[]`  |
| <a id="select_workspace_plugins-workspace"></a>workspace |  The plugin repository's workspace_plugin_targets target.   | <a href="https://bazel.build/concepts/labels">Label</a> | required |  |


<a id="workspace_plugin_targets"></a>

## workspace_plugin_targets

<pre>
load("@rules_flutter_android//flutter:composition.bzl", "workspace_plugin_targets")

workspace_plugin_targets(<a href="#workspace_plugin_targets-name">name</a>, <a href="#workspace_plugin_targets-exports">exports</a>, <a href="#workspace_plugin_targets-member_native_files">member_native_files</a>, <a href="#workspace_plugin_targets-member_paths">member_paths</a>, <a href="#workspace_plugin_targets-member_registrants">member_registrants</a>,
                         <a href="#workspace_plugin_targets-root_native_files">root_native_files</a>, <a href="#workspace_plugin_targets-root_registrant">root_registrant</a>)
</pre>

Describes a plugin repository's workspace: the registrant and native files of the root and of each workspace member. select_workspace_plugins reads it.

**ATTRIBUTES**


| Name  | Description | Type | Mandatory | Default |
| :------------- | :------------- | :------------- | :------------- | :------------- |
| <a id="workspace_plugin_targets-name"></a>name |  A unique name for this target.   | <a href="https://bazel.build/concepts/labels#target-names">Name</a> | required |  |
| <a id="workspace_plugin_targets-exports"></a>exports |  Extra dependencies of the rule. The rule returns no providers from them.   | <a href="https://bazel.build/concepts/labels">List of labels</a> | optional |  `[]`  |
| <a id="workspace_plugin_targets-member_native_files"></a>member_native_files |  The flutter_native_files_by_abi target of each member, index-aligned with `member_paths`.   | <a href="https://bazel.build/concepts/labels">List of labels</a> | optional |  `[]`  |
| <a id="workspace_plugin_targets-member_paths"></a>member_paths |  Workspace paths of the members, in the same order as `member_registrants` and `member_native_files`.   | List of strings | optional |  `[]`  |
| <a id="workspace_plugin_targets-member_registrants"></a>member_registrants |  The registrant library of each member, index-aligned with `member_paths`.   | <a href="https://bazel.build/concepts/labels">List of labels</a> | optional |  `[]`  |
| <a id="workspace_plugin_targets-root_native_files"></a>root_native_files |  The root's flutter_native_files_by_abi target, used when no member path matches.   | <a href="https://bazel.build/concepts/labels">Label</a> | required |  |
| <a id="workspace_plugin_targets-root_registrant"></a>root_registrant |  The root's registrant library, used when no member path matches.   | <a href="https://bazel.build/concepts/labels">Label</a> | required |  |


<a id="FlutterMavenRepositoryInfo"></a>

## FlutterMavenRepositoryInfo

<pre>
load("@rules_flutter_android//flutter:composition.bzl", "FlutterMavenRepositoryInfo")

FlutterMavenRepositoryInfo(<a href="#FlutterMavenRepositoryInfo-repo_name">repo_name</a>)
</pre>

The canonical Maven repository selected by a Flutter plugin project.

**FIELDS**

| Name  | Description |
| :------------- | :------------- |
| <a id="FlutterMavenRepositoryInfo-repo_name"></a>repo_name |  Canonical Bzlmod repository name.    |


<a id="FlutterNativeFilesByAbiInfo"></a>

## FlutterNativeFilesByAbiInfo

<pre>
load("@rules_flutter_android//flutter:composition.bzl", "FlutterNativeFilesByAbiInfo")

FlutterNativeFilesByAbiInfo(<a href="#FlutterNativeFilesByAbiInfo-files">files</a>)
</pre>

One plugin repository's native libraries as Files, keyed by declared ABI.

**FIELDS**

| Name  | Description |
| :------------- | :------------- |
| <a id="FlutterNativeFilesByAbiInfo-files"></a>files |  dict[str, depset[File]]: each declared ABI to its libraries.    |


<a id="android_native_files"></a>

## android_native_files

<pre>
load("@rules_flutter_android//flutter:composition.bzl", "android_native_files")

android_native_files(<a href="#android_native_files-name">name</a>, <a href="#android_native_files-src">src</a>, <a href="#android_native_files-abi">abi</a>, <a href="#android_native_files-kwargs">**kwargs</a>)
</pre>

Strips the shared libraries of `src` for one Android ABI.

Each `.so` file in the default outputs of `src` is stripped with the toolchain's
strip tool, and the stripped libraries become this target's default outputs. The
rule runs in the Android configuration for `abi`. At least one `.so` is required.


**PARAMETERS**


| Name  | Description | Default Value |
| :------------- | :------------- | :------------- |
| <a id="android_native_files-name"></a>name |  The target name.   |  required |
| <a id="android_native_files-src"></a>src |  Labels whose default outputs include the `.so` files to strip. Other files are ignored. The `.so` basenames must be unique.   |  required |
| <a id="android_native_files-abi"></a>abi |  The ABI name, one of the ABIS keys.   |  required |
| <a id="android_native_files-kwargs"></a>`**kwargs` |  Common rule attributes, such as `tags` and `visibility`.   |  not applicable |


<a id="flutter_android_inputs"></a>

## flutter_android_inputs

<pre>
load("@rules_flutter_android//flutter:composition.bzl", "flutter_android_inputs")

flutter_android_inputs(<a href="#flutter_android_inputs-name">name</a>, <a href="#flutter_android_inputs-core">core</a>, <a href="#flutter_android_inputs-plugins">plugins</a>, <a href="#flutter_android_inputs-maven_repo">maven_repo</a>, <a href="#flutter_android_inputs-tags">tags</a>, <a href="#flutter_android_inputs-visibility">visibility</a>)
</pre>

Declares a flutter_core artifact's Android inputs as the target `<name>`.

The consumer lists `<name>` in its android_binary deps. It exports the
registrant, the embedding and the split's native libraries, so those reach
the APK with no second dep. Nothing here names an ABI: each split reads its
ABI from the platform it is built for.


**PARAMETERS**


| Name  | Description | Default Value |
| :------------- | :------------- | :------------- |
| <a id="flutter_android_inputs-name"></a>name |  the target a consumer lists. Also the prefix of `<name>_registrant`, `<name>_embedding`, `<name>_native`, `<name>_bundle`, `<name>_kernel_free_bundle` and `<name>_pubspec`, the core's pubspec alias.   |  required |
| <a id="flutter_android_inputs-core"></a>core |  the flutter_core target. Its split is selected by the platform.   |  required |
| <a id="flutter_android_inputs-plugins"></a>plugins |  the plugin repository, e.g. `"@flutter_plugins"`, or None for an app without plugins.   |  required |
| <a id="flutter_android_inputs-maven_repo"></a>maven_repo |  optional Maven repository, such as `@flutter_maven`, written without a `//` suffix. With plugins it defaults to that project's repository, and an explicit value must match it; without plugins it defaults to `@flutter_maven`.   |  `None` |
| <a id="flutter_android_inputs-tags"></a>tags |  tags for `<name>`. Each helper gets them plus `manual`.   |  `[]` |
| <a id="flutter_android_inputs-visibility"></a>visibility |  for `<name>`, `<name>_native`, `<name>_bundle`, `<name>_kernel_free_bundle` and `<name>_pubspec`, which a consumer in another package names.   |  `None` |


<a id="flutter_assets_dir"></a>

## flutter_assets_dir

<pre>
load("@rules_flutter_android//flutter:composition.bzl", "flutter_assets_dir")

flutter_assets_dir(<a href="#flutter_assets_dir-assets">assets</a>)
</pre>

Returns the android_binary assets_dir value for an asset directory target.

**PARAMETERS**


| Name  | Description | Default Value |
| :------------- | :------------- | :------------- |
| <a id="flutter_assets_dir-assets"></a>assets |  A label, or a relative label string, of a `flutter_assets` target, or of the `<name>_bundle` or `<name>_kernel_free_bundle` target of `flutter_android_inputs`. Pass that target itself, not a filegroup or alias that forwards it.   |  required |

**RETURNS**

The `<package>/<name>` path of that target. Targets in another repository get
an `external/<repository>` prefix.


<a id="flutter_embedding_deps"></a>

## flutter_embedding_deps

<pre>
load("@rules_flutter_android//flutter:composition.bzl", "flutter_embedding_deps")

flutter_embedding_deps(<a href="#flutter_embedding_deps-maven_repo">maven_repo</a>)
</pre>

Labels of the embedding's AndroidX and ReLinker dependencies in `maven_repo`.

The consuming module owns the Maven repository, so these labels are resolved
in its mapping.


**PARAMETERS**


| Name  | Description | Default Value |
| :------------- | :------------- | :------------- |
| <a id="flutter_embedding_deps-maven_repo"></a>maven_repo |  The apparent name of the Maven repository, such as `@flutter_maven`, without a `//` suffix.   |  `"@flutter_maven"` |

**RETURNS**

A list of labels: one per coordinate in FLUTTER_EMBEDDING_ARTIFACTS, plus the
`androidx.annotation` jvm target that compiling against the embedding needs.


