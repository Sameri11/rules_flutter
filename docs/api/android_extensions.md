<!-- Generated with Stardoc: http://skydoc.bazel.build -->

Supported module-extension API for the Android half of Flutter Consumer Modules.

The `flutter` and `pub` extensions load from
`@rules_flutter_core//flutter:extensions.bzl`. Consumers declare the expected
host SDK version with the `flutter.sdk` tag there.

<a id="android_ndk"></a>

## android_ndk

<pre>
android_ndk = use_extension("@rules_flutter_android//flutter:extensions.bzl", "android_ndk")
</pre>

Creates @androidndk and @androidndk_cmake repositories without reading the NDK path.



<a id="flutter_plugins_ext"></a>

## flutter_plugins_ext

<pre>
flutter_plugins_ext = use_extension("@rules_flutter_android//flutter:extensions.bzl", "flutter_plugins_ext")
flutter_plugins_ext.project(<a href="#flutter_plugins_ext.project-name">name</a>, <a href="#flutter_plugins_ext.project-abis">abis</a>, <a href="#flutter_plugins_ext.project-coursier_options">coursier_options</a>, <a href="#flutter_plugins_ext.project-extra_artifacts">extra_artifacts</a>, <a href="#flutter_plugins_ext.project-maven_lock_file">maven_lock_file</a>,
                            <a href="#flutter_plugins_ext.project-maven_repo">maven_repo</a>, <a href="#flutter_plugins_ext.project-maven_resolver">maven_resolver</a>, <a href="#flutter_plugins_ext.project-metadata">metadata</a>, <a href="#flutter_plugins_ext.project-package_config">package_config</a>, <a href="#flutter_plugins_ext.project-pub">pub</a>)
flutter_plugins_ext.package(<a href="#flutter_plugins_ext.package-name">name</a>, <a href="#flutter_plugins_ext.package-artifacts">artifacts</a>, <a href="#flutter_plugins_ext.package-bzl_file">bzl_file</a>, <a href="#flutter_plugins_ext.package-compile_sdk">compile_sdk</a>, <a href="#flutter_plugins_ext.package-consumer_rules">consumer_rules</a>, <a href="#flutter_plugins_ext.package-macro">macro</a>, <a href="#flutter_plugins_ext.package-project">project</a>)
flutter_plugins_ext.build_config_field(<a href="#flutter_plugins_ext.build_config_field-name">name</a>, <a href="#flutter_plugins_ext.build_config_field-package">package</a>, <a href="#flutter_plugins_ext.build_config_field-project">project</a>, <a href="#flutter_plugins_ext.build_config_field-type">type</a>, <a href="#flutter_plugins_ext.build_config_field-value">value</a>, <a href="#flutter_plugins_ext.build_config_field-value_from">value_from</a>)
</pre>


**TAG CLASSES**

<a id="flutter_plugins_ext.project"></a>

### project

**Attributes**

| Name  | Description | Type | Mandatory | Default |
| :------------- | :------------- | :------------- | :------------- | :------------- |
| <a id="flutter_plugins_ext.project-name"></a>name |  The hub repository's name, `@<name>`.<br><br>Each hub is its own repository. A `package` or `build_config_field` tag names the hub it applies to in its `project` attribute.   | <a href="https://bazel.build/concepts/labels#target-names">Name</a> | optional |  `"flutter_plugins"`  |
| <a id="flutter_plugins_ext.project-abis"></a>abis |  Android ABIs every native plugin is built for.<br><br>Required and always a list, as `abis` is everywhere else: the set a project ships is not something these rules can infer. It must cover every ABI the app's `flutter_android_libs` declares -- a plugin built for fewer leaves an APK whose extra ABIs have no plugin libraries in them.   | List of strings | required |  |
| <a id="flutter_plugins_ext.project-coursier_options"></a>coursier_options |  Extra flags for the coursier CLI, when `maven_resolver = "coursier"`.<br><br>The reason this exists is variant selection. Recent coursier reads Gradle Module Metadata and can be told which variant of a Kotlin Multiplatform module an Android consumer wants:<br><br>    coursier_options = [         "--enable-modules",         "--variant", "org.jetbrains.kotlin.platform.type=androidJvm\|jvm",         "--variant", "org.gradle.jvm.environment=android\|standard-jvm",     ]<br><br>**This needs a newer coursier than rules_jvm_external ships.** 7.1 bundles coursier 2.1.24 (released 2025-01-09), which rejects both flags outright with `Unrecognized argument`; every piece of coursier's Gradle Module Metadata work landed after it. Override the CLI without patching the rules:<br><br>    common --repo_env=COURSIER_URL=https://github.com/coursier/coursier/releases/download/v2.1.25-M26/coursier.jar     common --repo_env=COURSIER_SHA256=97647d0378b877db2552a29caec075de1bae86375f0343ba82cf52d69193eb5e<br><br>On 2.1.25-M26 that combination was verified to resolve `guava-33.5.0-android` and `datastore-preferences-android` correctly. Note `--enable-modules` is required: `--variant` alone leaves coursier on the POM path, where the flags do nothing. Note also coursier#3725 -- with modules enabled, BOM strict-version pins are reported as dependency edges, which rules_jvm_external reads as cycles.<br><br>Naming the `-android` coordinate in `extra_artifacts` is the cheaper route and needs none of this; see there. The gradle resolver has no equivalent knob at all.   | List of strings | optional |  `[]`  |
| <a id="flutter_plugins_ext.project-extra_artifacts"></a>extra_artifacts |  Maven coordinates to add to the resolution, attributable to no package.<br><br>Use `plugins.package(artifacts = ...)` for a plugin's own dependencies, including version pins. Use this for an artifact the resolution should contain but that belongs to no plugin. These coordinates join both debug and release installs.<br><br>**Kotlin Multiplatform variants.** A KMP module publishes `-android` and `-jvm` (sometimes `-desktop`) children, and neither resolver picks the Android one: the gradle resolver resolves as a plain JVM consumer, and coursier is POM-based and never sees the variants at all. So `androidx.lifecycle:lifecycle-runtime` resolves to `lifecycle-runtime-desktop`, which has no `ReportFragment`, and the app compiles cleanly then dies on launch with NoClassDefFoundError. Naming the `-android` coordinate here forces it in. See rules_jvm_external#1605.<br><br>**Strict version ranges, under coursier.** AndroidX poms demand the same artifact at two incompatible hard versions down two paths. Naming the artifact here makes it one of the consumer's own coordinates, which `version_conflict_policy = "pinned"` then settles. smooth_app needed exactly three (`emoji2`, `lifecycle-viewmodel`, `savedstate`).   | List of strings | optional |  `[]`  |
| <a id="flutter_plugins_ext.project-maven_lock_file"></a>maven_lock_file |  Label of the maven_install.json lock file, e.g. "//:maven_install.json".   | String | optional |  `""`  |
| <a id="flutter_plugins_ext.project-maven_repo"></a>maven_repo |  Any label in the Maven repository containing plugin coordinates.<br><br>Conventionally `@flutter_maven//:pin`; the target need not exist. The label lets the extension retain the caller-resolved canonical repository name because apparent names in generated BUILD files resolve in the extension's mapping. When debug and release builds need different plugin coordinates, the extension creates a separate debug install and mode-selecting `@flutter_plugins//maven:<artifact>` aliases.   | <a href="https://bazel.build/concepts/labels">Label</a> | required |  |
| <a id="flutter_plugins_ext.project-maven_resolver"></a>maven_resolver |  Which resolver settles the Maven graph.<br><br>Dev-only plugins with Maven dependencies, and plugins with debug-only or release-only ones, require `coursier` because split debug and release installs need separate resolution graphs.<br><br>`coursier` (the default) needs no lock file and carries a real app: smooth_app's 30-plugin AndroidX graph resolves on it. AndroidX poms do hold strict version ranges no POM-based resolver can widen, but coursier reports them all in one run and there were three; name them in `extra_artifacts` and `version_conflict_policy = "pinned"` settles them.<br><br>`gradle` reads Gradle Module Metadata and needs nothing declared for those ranges, but it requires `maven_lock_file` and records a variant's checksum against the root coordinate's URL, so guava and KMP modules fail their integrity check -- rules_jvm_external#1605. The workaround is pinning guava to `-jre`, which puts the desktop build in an Android APK.<br><br>Both were measured to resolve identical versions and produce APKs that behave identically on device, so this is a maintenance trade rather than a correctness one. See docs_internal/package-recipes.md. `gradle` and `maven` both require `maven_lock_file`.   | String | optional |  `"coursier"`  |
| <a id="flutter_plugins_ext.project-metadata"></a>metadata |  The pub hub's plugin metadata, `@<hub>//:plugins_metadata.json`.   | <a href="https://bazel.build/concepts/labels">Label</a> | optional |  `None`  |
| <a id="flutter_plugins_ext.project-package_config"></a>package_config |  The same hub's package config, `@<hub>//:package_config.json`.   | <a href="https://bazel.build/concepts/labels">Label</a> | optional |  `None`  |
| <a id="flutter_plugins_ext.project-pub"></a>pub |  The core pub hub (for example `@workspace_pub`). The implementation derives the metadata, package config, and workspace member files from this repository label. The explicit `@workspace_pub//:workspace_members.json` file label also works.   | <a href="https://bazel.build/concepts/labels">Label</a> | optional |  `None`  |

<a id="flutter_plugins_ext.package"></a>

### package

**Attributes**

| Name  | Description | Type | Mandatory | Default |
| :------------- | :------------- | :------------- | :------------- | :------------- |
| <a id="flutter_plugins_ext.package-name"></a>name |  pub package name. Need not be a Flutter plugin.   | <a href="https://bazel.build/concepts/labels#target-names">Name</a> | required |  |
| <a id="flutter_plugins_ext.package-artifacts"></a>artifacts |  Maven coordinates for this plugin. Each coordinate replaces the scraped coordinate with the same group:artifact, or adds a new one. A set value accepts every unread dependency statement for this plugin; use [] when they add no coordinates. Use this to pin a plugin's dynamic version, such as integration_test's `androidx.test:runner:1.2+`. Pins for dev-only plugins stay in the debug install.   | List of strings | optional |  `["__rules_flutter_artifacts_missing__"]`  |
| <a id="flutter_plugins_ext.package-bzl_file"></a>bzl_file |  A .bzl in the consuming project holding this package's recipe.<br><br>Resolved relative to the module that writes the tag, so its canonical form is what the generated BUILD loads -- and the recipe's own load() statements then resolve in that module's repo mapping, not this one's.   | <a href="https://bazel.build/concepts/labels">Label</a> | optional |  `None`  |
| <a id="flutter_plugins_ext.package-compile_sdk"></a>compile_sdk |  Installed Android SDK level for the generated library; ignored by recipes.   | String | optional |  `""`  |
| <a id="flutter_plugins_ext.package-consumer_rules"></a>consumer_rules |  Consumer shrinker rules for the generated library, replacing its conventional default.<br><br>Paths are relative to the pub package root. When omitted, android/consumer-rules.pro is used if present; an explicit empty list disables it. Recipes own their complete targets and are not changed by this attribute.   | List of strings | optional |  `["__rules_flutter_consumer_rules_missing__"]`  |
| <a id="flutter_plugins_ext.package-macro"></a>macro |  Name of the macro in bzl_file. Called as macro(name, info).<br><br>Defaults to `<name>_recipe`, which is what every recipe written against these rules is called -- one consuming project already computes the name that way rather than repeating it per package.   | String | optional |  `""`  |
| <a id="flutter_plugins_ext.package-project"></a>project |  The `plugins.project` name of the hub this applies to.   | String | optional |  `"flutter_plugins"`  |

<a id="flutter_plugins_ext.build_config_field"></a>

### build_config_field

**Attributes**

| Name  | Description | Type | Mandatory | Default |
| :------------- | :------------- | :------------- | :------------- | :------------- |
| <a id="flutter_plugins_ext.build_config_field-name"></a>name |  -   | <a href="https://bazel.build/concepts/labels#target-names">Name</a> | required |  |
| <a id="flutter_plugins_ext.build_config_field-package"></a>package |  -   | String | required |  |
| <a id="flutter_plugins_ext.build_config_field-project"></a>project |  -   | String | optional |  `"flutter_plugins"`  |
| <a id="flutter_plugins_ext.build_config_field-type"></a>type |  -   | String | required |  |
| <a id="flutter_plugins_ext.build_config_field-value"></a>value |  -   | String | optional |  `"__rules_flutter_build_config_value_missing__"`  |
| <a id="flutter_plugins_ext.build_config_field-value_from"></a>value_from |  -   | String | optional |  `"__rules_flutter_build_config_value_missing__"`  |


