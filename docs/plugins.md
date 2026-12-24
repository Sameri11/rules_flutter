# Pub plugins and generated state

For a standard Android plugin project, add the plugin to `pubspec.yaml`, run:

```sh
bazel run @rules_flutter_core//flutter -- pub get
```

Commit the updated `pubspec.lock`. Configure the rules and Android toolchains as
described in [installation](install.md), then define one
plugin hub for the pub lock in the Consumer Module's Android config. The
[pub_plugins example](../examples/pub_plugins/) shows a complete working setup.

```python
plugins = use_extension(
    "@rules_flutter_android//flutter:extensions.bzl",
    "flutter_plugins_ext",
)
plugins.project(
    name = "flutter_plugins",
    abis = ["arm64-v8a", "x86_64", "armeabi-v7a"],
    pub = "@pub",
    maven_repo = "@flutter_maven//:pin",
)
use_repo(plugins, "flutter_plugins")
```

`abis` declares native-plugin build coverage; it does not choose the APK ABIs.
Select APK ABIs with `--android_platforms` as described in
[Android apps](android-app.md).

If lower-level wiring is needed, pass both metadata labels from the same pub hub
instead of `pub`:

```python
plugins.project(
    name = "flutter_plugins",
    abis = ["arm64-v8a", "x86_64", "armeabi-v7a"],
    metadata = "@pub//:plugins_metadata.json",
    package_config = "@pub//:package_config.json",
    maven_repo = "@flutter_maven//:pin",
)
```

## Generated state and Maven wiring

A plugin graph uses two generated files:

- `plugin_deps.MODULE.bazel` is the generated Maven dependency segment.
- `lib/dart_plugin_registrant.dart` is the Dart registrant consumed by
  `flutter_core`.

Create either placeholder only if absent before the first generation. After
setting `dart_plugin_registrant` on `flutter_core`, update it before the first
build:

```sh
test -e plugin_deps.MODULE.bazel || touch plugin_deps.MODULE.bazel
test -e lib/dart_plugin_registrant.dart || touch lib/dart_plugin_registrant.dart
bazel run //<package-path>:dart_registrant_update
```

Replace `<package-path>` with the Bazel package containing the core. Commit the
generated state. Builds validate the committed Dart registrant; see
[Android app setup](android-app.md) for core configuration.

Include the generated Maven segment from the root `MODULE.bazel` after declaring
the `flutter_maven` repository mapping, replacing the plugin-free install of
that name rather than defining a second install:

```python
maven = use_extension("@rules_jvm_external//:extensions.bzl", "maven")
use_repo(maven, "flutter_maven")
include("//:plugin_deps.MODULE.bazel")
```

The segment supplies plugin and embedding coordinates and must be included in
the Android configuration fragment used by the root module. It also provides
`@flutter_plugins//maven:<artifact>` aliases for plugin dependencies, the
embedding, and `extra_artifacts`. Add other Maven artifacts needed by consumer
Android code to `extra_artifacts`. Plugin libraries compile against a
mode-correct, compile-only Flutter embedding; the hub handles it, so do not add
a second embedding `java_import` or pass an embedding target to `plugins.project`.

Load the standalone Maven guards once in the root `BUILD.bazel`:

```python
load("@rules_flutter_android//flutter:defs.bzl", "flutter_plugin_deps_guards")
flutter_plugin_deps_guards(plugins = "@flutter_plugins")
```

These targets check/update the generated segment and test consistency of the
per-project guards. Dev-only plugins are present in debug but omitted from
release; their Maven dependencies use a debug-only install and are not resolved
for release. Generated Java registrants are also mode-specific.

## A plugin has unread Gradle dependencies

The generator reads a plugin's `build.gradle` without running Gradle. When it
cannot read a dependency, for example `implementation(libs.x)`, that plugin's
target fails and prints the statement. Other plugin targets still build.

To fix it, list the Maven coordinates the statement stands for:

```python
plugins.package(name = "plugin_name", artifacts = ["group:artifact:1.2.3"])
```

Then update the generated Maven segment from the app root with
`bazel run //:plugin_deps_update`.

If you do not know the coordinates, ask Gradle. From the app root:

```sh
flutter build apk --config-only
cd android
./gradlew -q :plugin_name:dependencies --configuration releaseRuntimeClasspath
```

The first level of the printed tree holds the plugin's direct dependencies. Use
`releaseCompileClasspath` for a compile-only dependency and
`debugRuntimeClasspath` for a debug-only one.

Use `artifacts = []` when the statement adds no library, such as a BOM. A local
jar or AAR needs a [package recipe](#generation-limits-and-package-recipes).

Setting `artifacts` states that you checked the whole plugin: it accepts all of
its unread statements, including ones a later plugin version adds. They stay
listed under `unread_dependencies` in the hub's `plugins.json`.

### Debug-only and release-only dependencies

`debugImplementation`, `releaseImplementation` and similar declarations are used
only in their own build mode. A project with such a plugin gets a second Maven
install, named after the first with a `_debug` suffix; update the generated
segment once to add it. This requires the default `maven_resolver = "coursier"`;
a project that uses `gradle` or `maven` stops with an error.

### What the generator does not see

- Dependencies declared in a file the plugin includes with `apply from:`.
- Product flavor and `profile` dependencies, such as `freeImplementation`.
- Version hints in `constraints { }` blocks. They add no libraries.
- `files(...)` and `fileTree(...)` in compile-only declarations. If required
  classes are not available from other dependencies, compilation fails.

## Error Prone and plugin code

Gradle does not run Error Prone, so some published plugins fail its checks.
Generated plugin targets, including those for local plugins, therefore compile
with Error Prone disabled. Compiler errors and strict dependency checks still
apply, and your app's own Java is still checked.

For a generated plugin with Kotlin sources, this replaces the `javac_options` of
your Kotlin toolchain. To check a plugin or keep those options, build it with a
[package recipe](#generation-limits-and-package-recipes).

## A plugin fails to compile against your Android SDK

A compiler error naming a plugin's Android source, such as a missing Android
symbol or a Kotlin nullability error, can indicate that the plugin expects a
different compile SDK. Check the plugin's Gradle configuration and install the
required Android SDK platform. The level must name an installed platform
exactly, for example `36` or `37.0`.

For a generated plugin, select that level in your module:

```python
plugins.package(name = "plugin_name", compile_sdk = "36")
```

The setting is ignored when the package uses a recipe. In a recipe, replace
the Android library call with the public macro:

```python
load("@rules_flutter_android//flutter:defs.bzl", "flutter_android_compile_sdk_library")
load("@rules_kotlin//kotlin:android.bzl", "kt_android_library")

flutter_android_compile_sdk_library(
    name = name,
    compile_sdk = "36",
    library_rule = kt_android_library,
    srcs = info.android_srcs,
    manifest = info.android_manifest,
    resource_files = info.resource_files,
    exports_manifest = 1,
    custom_package = info.namespace,
    deps = [info.embedding] + info.plugin_deps + info.coordinates,
)
```

Use `android_library` instead of `kt_android_library` for Java sources.
Install the platform on every build machine, for example with
`sdkmanager "platforms;android-36"`.

A plugin built at another level makes Bazel build its build tools a second
time: the first build has extra tool actions, which are cached afterwards.
Bazel's `--incompatible_exclude_starlark_flags_from_exec_config` avoids those
extra actions, but also stops other rulesets' Starlark flags from reaching
build tools. rules_flutter's own flags are unaffected.

An overridden plugin cannot depend on libraries whose resources need a higher
level than its `compile_sdk`. Raise the plugin's `compile_sdk` in that case.

## Generation limits and package recipes

Automatic generation supports ordinary Java/Kotlin and CMake plugin Android
halves. It does not support `ndk-build` or prebuilt-JNI plugins. Use
`plugins.package(artifacts = [...])` when a Maven coordinate cannot be inferred,
or to replace a scraped coordinate with a fixed version. This can pin dynamic
coordinates such as `androidx.test:runner:1.2+`; dev-only pins remain in the
debug install.

The generator supplies package-scoped `BuildConfig` values for ordinary
source-built plugins, but does not evaluate Gradle `buildConfigField`
declarations. Declare custom primitive or String fields with repeated
`plugins.build_config_field` tags in the Consumer Module's plugin extension
configuration:

```python
plugins.build_config_field(
    package = "cloud_firestore",
    name = "LIBRARY_NAME",
    type = "String",
    value = "flutter-fire-fst",
)
plugins.build_config_field(
    package = "cloud_firestore",
    name = "LIBRARY_VERSION",
    type = "String",
    value_from = "package_version",
)
```

Supported types are `String`, `boolean`, `byte`, `short`, `int`, `long`, `float`,
and `double`. Strings are plain text, booleans are `true` or `false`, and
numbers are decimal literals. Specify exactly one of `value` and `value_from`;
the only supported `value_from` source is `package_version`. Build logic that
needs Gradle evaluation or arbitrary expressions belongs in a Package Recipe.

See [the demo app](../examples/demo_app/) for recipes and
the [pub plugin example](../examples/pub_plugins/) for generated plugin setup.

