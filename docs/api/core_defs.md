<!-- Generated with Stardoc: http://skydoc.bazel.build -->

Supported convenience BUILD API for Flutter consumer modules.

<a id="flutter_run_rule"></a>

## flutter_run_rule

<pre>
load("@rules_flutter_core//flutter:defs.bzl", "flutter_run_rule")

flutter_run_rule(<a href="#flutter_run_rule-name">name</a>, <a href="#flutter_run_rule-app">app</a>)
</pre>

Launcher that runs a prebuilt app with the Flutter tools. Use flutter_run unless you need the rule itself.

**ATTRIBUTES**


| Name  | Description | Type | Mandatory | Default |
| :------------- | :------------- | :------------- | :------------- | :------------- |
| <a id="flutter_run_rule-name"></a>name |  A unique name for this target.   | <a href="https://bazel.build/concepts/labels#target-names">Name</a> | required |  |
| <a id="flutter_run_rule-app"></a>app |  The target providing FlutterDeployInfo, with non-None run_sources. A platform's deployable target supplies it.   | <a href="https://bazel.build/concepts/labels">Label</a> | required |  |


<a id="flutter_standalone_assets"></a>

## flutter_standalone_assets

<pre>
load("@rules_flutter_core//flutter:defs.bzl", "flutter_standalone_assets")

flutter_standalone_assets(<a href="#flutter_standalone_assets-name">name</a>, <a href="#flutter_standalone_assets-assets">assets</a>, <a href="#flutter_standalone_assets-hook_outputs">hook_outputs</a>, <a href="#flutter_standalone_assets-native_recorded_uses">native_recorded_uses</a>, <a href="#flutter_standalone_assets-native_release">native_release</a>,
                          <a href="#flutter_standalone_assets-package_config">package_config</a>, <a href="#flutter_standalone_assets-path_deps">path_deps</a>, <a href="#flutter_standalone_assets-payload_kernel">payload_kernel</a>, <a href="#flutter_standalone_assets-pub_srcs">pub_srcs</a>, <a href="#flutter_standalone_assets-pubspec">pubspec</a>, <a href="#flutter_standalone_assets-shader_args">shader_args</a>,
                          <a href="#flutter_standalone_assets-shader_targets">shader_targets</a>, <a href="#flutter_standalone_assets-target_os">target_os</a>, <a href="#flutter_standalone_assets-test_bundle">test_bundle</a>)
</pre>

Experimental: builds one Target OS's `flutter_assets` tree from declared inputs.

The output matches `flutter_assets` for eligible apps, without running `flutter build bundle`
or any build hook. Every hook package needs a recipe at its locked version. Tester bundles
include root dev dependencies, skip the hook gate and omit `NativeAssetsManifest.json`;
pass the tester shader flags through `shader_args`.
Rejects `flavors:`, `default-flavor:`, `deferred-components:`,
`transformers:`, shader resolution variants, and asset keys other than `path` and `platforms`. No stability promise.

**ATTRIBUTES**


| Name  | Description | Type | Mandatory | Default |
| :------------- | :------------- | :------------- | :------------- | :------------- |
| <a id="flutter_standalone_assets-name"></a>name |  A unique name for this target.   | <a href="https://bazel.build/concepts/labels#target-names">Name</a> | required |  |
| <a id="flutter_standalone_assets-assets"></a>assets |  The app's declared asset, font, and shader source files.   | <a href="https://bazel.build/concepts/labels">List of labels</a> | optional |  `[]`  |
| <a id="flutter_standalone_assets-hook_outputs"></a>hook_outputs |  Platform-owned native outputs and manifest recipe.   | <a href="https://bazel.build/concepts/labels">Label</a> | optional |  `None`  |
| <a id="flutter_standalone_assets-native_recorded_uses"></a>native_recorded_uses |  Recorded uses for release link hooks.   | <a href="https://bazel.build/concepts/labels">List of labels</a> | optional |  `[]`  |
| <a id="flutter_standalone_assets-native_release"></a>native_release |  Run link hooks for a release bundle.   | Boolean | optional |  `False`  |
| <a id="flutter_standalone_assets-package_config"></a>package_config |  The pub hub's `project_package_config.json`; rootUris are relative to the app's `.dart_tool/`.   | <a href="https://bazel.build/concepts/labels">Label</a> | required |  |
| <a id="flutter_standalone_assets-path_deps"></a>path_deps |  Sources of `path:` dependencies from pubspec.yaml.   | <a href="https://bazel.build/concepts/labels">List of labels</a> | optional |  `[]`  |
| <a id="flutter_standalone_assets-payload_kernel"></a>payload_kernel |  The compiled asset generator. Override only to test a different generator.   | <a href="https://bazel.build/concepts/labels">Label</a> | optional |  internal default  |
| <a id="flutter_standalone_assets-pub_srcs"></a>pub_srcs |  The pub hub's `:all`: every package's files, `package_graph.json`, and the hook package metadata.   | <a href="https://bazel.build/concepts/labels">List of labels</a> | required |  |
| <a id="flutter_standalone_assets-pubspec"></a>pubspec |  The app's `flutter_pubspec`.   | <a href="https://bazel.build/concepts/labels">Label</a> | required |  |
| <a id="flutter_standalone_assets-shader_args"></a>shader_args |  The platform's impellerc backend flags for platform and pubspec shaders.   | List of strings | optional |  `[]`  |
| <a id="flutter_standalone_assets-shader_targets"></a>shader_targets |  Platform-owned shader sources, each one file, compiled into `shaders/<basename>`.   | <a href="https://bazel.build/concepts/labels">List of labels</a> | optional |  `[]`  |
| <a id="flutter_standalone_assets-target_os"></a>target_os |  The Target OS the bundle is for; named in eligibility errors.   | String | required |  |
| <a id="flutter_standalone_assets-test_bundle"></a>test_bundle |  Build host-test assets: include dev dependencies, skip the hook gate, and omit the native manifest.   | Boolean | optional |  `False`  |


<a id="FlutterDeployInfo"></a>

## FlutterDeployInfo

<pre>
load("@rules_flutter_core//flutter:defs.bzl", "FlutterDeployInfo")

FlutterDeployInfo(<a href="#FlutterDeployInfo-artifact">artifact</a>, <a href="#FlutterDeployInfo-reinstall_fingerprint">reinstall_fingerprint</a>, <a href="#FlutterDeployInfo-run_sources">run_sources</a>)
</pre>

Describes a prebuilt application for Flutter launchers.

`artifact` is the built application. A core `run_sources` value is required
and must be non-None for `flutter_run`; `reinstall_fingerprint` is optional.

**FIELDS**

| Name  | Description |
| :------------- | :------------- |
| <a id="FlutterDeployInfo-artifact"></a>artifact |  The built application file that the launcher installs.    |
| <a id="FlutterDeployInfo-reinstall_fingerprint"></a>reinstall_fingerprint |  Optional file. Under ibazel, the launcher watches it for native changes and asks for a restart to reinstall when it changes.    |
| <a id="FlutterDeployInfo-run_sources"></a>run_sources |  FlutterRunSourcesInfo for the app's Dart sources. None here makes flutter_run fail.    |


<a id="FlutterRunSourcesInfo"></a>

## FlutterRunSourcesInfo

<pre>
load("@rules_flutter_core//flutter:defs.bzl", "FlutterRunSourcesInfo")

FlutterRunSourcesInfo(<a href="#FlutterRunSourcesInfo-package">package</a>, <a href="#FlutterRunSourcesInfo-pubspec">pubspec</a>, <a href="#FlutterRunSourcesInfo-entrypoint">entrypoint</a>, <a href="#FlutterRunSourcesInfo-dart_defines">dart_defines</a>, <a href="#FlutterRunSourcesInfo-generated">generated</a>)
</pre>

The source inputs used when running a Flutter application.

**FIELDS**

| Name  | Description |
| :------------- | :------------- |
| <a id="FlutterRunSourcesInfo-package"></a>package |  The Bazel package of the app's Dart kernel target; empty for the repository root package.    |
| <a id="FlutterRunSourcesInfo-pubspec"></a>pubspec |  File: the app's pubspec.yaml.    |
| <a id="FlutterRunSourcesInfo-entrypoint"></a>entrypoint |  The Dart entrypoint, relative to `package` when it lies under it, otherwise relative to the repository root.    |
| <a id="FlutterRunSourcesInfo-dart_defines"></a>dart_defines |  dict of string to string: the `-D` values the kernel was built with.    |
| <a id="FlutterRunSourcesInfo-generated"></a>generated |  list of File: generated `.dart` inputs that the launcher overlays on the app's sources.    |


<a id="flutter_core"></a>

## flutter_core

<pre>
load("@rules_flutter_core//flutter:defs.bzl", "flutter_core")

flutter_core(<a href="#flutter_core-name">name</a>, <a href="#flutter_core-pub">pub</a>, <a href="#flutter_core-platforms">platforms</a>, <a href="#flutter_core-assets">assets</a>, <a href="#flutter_core-entrypoint">entrypoint</a>, <a href="#flutter_core-srcs">srcs</a>, <a href="#flutter_core-path_deps">path_deps</a>, <a href="#flutter_core-dart_defines">dart_defines</a>,
             <a href="#flutter_core-native_build_env">native_build_env</a>, <a href="#flutter_core-dart_plugin_registrant">dart_plugin_registrant</a>, <a href="#flutter_core-experimental_standalone_assets">experimental_standalone_assets</a>, <a href="#flutter_core-hook_outputs">hook_outputs</a>,
             <a href="#flutter_core-kwargs">**kwargs</a>)
</pre>

Declares an app's Flutter artifacts and host-test inputs.

Standard-layout packages derive Dart sources from `lib/` and assets from
`assets/`. The fixed pubspec, package/test targets, and embedded validations
are declared with the artifacts so the package has one core. App AOT
selects its kernel from the configured Target OS; host tests and asset views
need no app Target OS.


**PARAMETERS**


| Name  | Description | Default Value |
| :------------- | :------------- | :------------- |
| <a id="flutter_core-name"></a>name |  the artifact's target name. `pubspec` is reserved.   |  required |
| <a id="flutter_core-pub"></a>pub |  the `pub.lock` hub repository, e.g. `"@pub"`.   |  required |
| <a id="flutter_core-platforms"></a>platforms |  platform descriptors returned by flutter_platform.   |  required |
| <a id="flutter_core-assets"></a>assets |  asset files the bundle packages; defaults to an optional `assets/**` glob.   |  `None` |
| <a id="flutter_core-entrypoint"></a>entrypoint |  the app's entrypoint under lib/.   |  `"lib/main.dart"` |
| <a id="flutter_core-srcs"></a>srcs |  Dart sources for change detection; defaults to `glob(["lib/**/*.dart"])`.   |  `None` |
| <a id="flutter_core-path_deps"></a>path_deps |  sources of `path:` dependencies; checked against the pub hub's lock and project directory during build validation.   |  `[]` |
| <a id="flutter_core-dart_defines"></a>dart_defines |  values forwarded to frontend_server as `-D<name>=<value>` options.   |  `{}` |
| <a id="flutter_core-native_build_env"></a>native_build_env |  one label override for all platforms, a dict keyed by platform name, or None to use each descriptor's default.   |  `None` |
| <a id="flutter_core-dart_plugin_registrant"></a>dart_plugin_registrant |  an optional plugin registrant Dart file to compile.   |  `None` |
| <a id="flutter_core-experimental_standalone_assets"></a>experimental_standalone_assets |  opt into an experimental asset generator that builds each platform's asset bundle from declared inputs. Build hooks never run; each hook package's outputs come from a recipe, and link hooks run. Asset ids are not checked at build time; an incorrect id fails when loaded. It rejects, in the app or any package: `flavors:`, `default-flavor:`, `deferred-components:`, `transformers:`, shader resolution variants, and asset entries with keys other than `path` and `platforms` (such as `flavors` or `transformers`). Host-test assets also use this generator: their bundle includes dev dependencies, skips the hook gate, omits the native manifest, and uses tester shaders. The same pubspec rejections apply. The option is experimental, with no stability promise.   |  `False` |
| <a id="flutter_core-hook_outputs"></a>hook_outputs |  with `experimental_standalone_assets`, a dict from platform name to a `FlutterHookOutputsInfo` target. A platform without an entry supplies no native outputs. Supplied native assets require Flutter 3.50 or newer. Must be unset when the option is off.   |  `None` |
| <a id="flutter_core-kwargs"></a>`**kwargs` |  visibility and tags passed to declared targets.   |  not applicable |


<a id="flutter_integration_test"></a>

## flutter_integration_test

<pre>
load("@rules_flutter_core//flutter:defs.bzl", "flutter_integration_test")

flutter_integration_test(<a href="#flutter_integration_test-name">name</a>, <a href="#flutter_integration_test-app">app</a>, <a href="#flutter_integration_test-src">src</a>, <a href="#flutter_integration_test-platforms">platforms</a>, <a href="#flutter_integration_test-srcs">srcs</a>, <a href="#flutter_integration_test-dart_defines">dart_defines</a>, <a href="#flutter_integration_test-visibility">visibility</a>)
</pre>

Declares one platform-neutral integration-test file.

**PARAMETERS**


| Name  | Description | Default Value |
| :------------- | :------------- | :------------- |
| <a id="flutter_integration_test-name"></a>name |  Name for the generated targets.   |  required |
| <a id="flutter_integration_test-app"></a>app |  Flutter application target used to compile the test.   |  required |
| <a id="flutter_integration_test-src"></a>src |  Integration-test Dart source file.   |  required |
| <a id="flutter_integration_test-platforms"></a>platforms |  descriptors used to select the debug artifact's bundle.   |  required |
| <a id="flutter_integration_test-srcs"></a>srcs |  Additional Dart sources needed by the test.   |  `[]` |
| <a id="flutter_integration_test-dart_defines"></a>dart_defines |  Compile-time Dart environment values.   |  `{}` |
| <a id="flutter_integration_test-visibility"></a>visibility |  Visibility for this declaration.   |  `None` |


<a id="flutter_package"></a>

## flutter_package

<pre>
load("@rules_flutter_core//flutter:defs.bzl", "flutter_package")

flutter_package(<a href="#flutter_package-name">name</a>, <a href="#flutter_package-pub">pub</a>, <a href="#flutter_package-pubspec">pubspec</a>, <a href="#flutter_package-srcs">srcs</a>, <a href="#flutter_package-path_deps">path_deps</a>, <a href="#flutter_package-assets">assets</a>, <a href="#flutter_package-kwargs">**kwargs</a>)
</pre>

The inputs a host test reads from a Dart package, with no app build.

Declares no app build. `flutter_core` declares a core artifact; a package
without an app declares a pubspec and package by hand, as the conformance
suite does:

    flutter_pubspec(name = "pubspec")
    flutter_package(name = "pkg", pub = "@pub", pubspec = ":pubspec")

`pub` is the `pub.lock` hub of the package's dependencies.


**PARAMETERS**


| Name  | Description | Default Value |
| :------------- | :------------- | :------------- |
| <a id="flutter_package-name"></a>name |  the target's name.   |  required |
| <a id="flutter_package-pub"></a>pub |  the `pub.lock` hub repository, e.g. `"@pub"`.   |  required |
| <a id="flutter_package-pubspec"></a>pubspec |  the package's flutter_pubspec target.   |  required |
| <a id="flutter_package-srcs"></a>srcs |  the package's lib/ Dart sources. Defaults to `glob(["lib/**/*.dart"])`.   |  `None` |
| <a id="flutter_package-path_deps"></a>path_deps |  sources of `path:` dependencies; checked against the pub hub's lock during build validation.   |  `[]` |
| <a id="flutter_package-assets"></a>assets |  a flutter_assets target, passed to tests as --flutter-assets-dir. By default, `<name>_test_assets` builds a tester bundle from the package pubspec and declared inputs; pass your own bundle when the package's pubspec assets are supplied by a separate target.   |  `None` |
| <a id="flutter_package-kwargs"></a>`**kwargs` |  visibility, tags.   |  not applicable |


<a id="flutter_platform"></a>

## flutter_platform

<pre>
load("@rules_flutter_core//flutter:defs.bzl", "flutter_platform")

flutter_platform(<a href="#flutter_platform-name">name</a>, <a href="#flutter_platform-target_platforms">target_platforms</a>, <a href="#flutter_platform-constraint">constraint</a>, <a href="#flutter_platform-slices_rule">slices_rule</a>, <a href="#flutter_platform-neutral_files_rule">neutral_files_rule</a>,
                 <a href="#flutter_platform-native_build_env">native_build_env</a>, <a href="#flutter_platform-shader_targets">shader_targets</a>, <a href="#flutter_platform-shader_compiler_args">shader_compiler_args</a>)
</pre>

Describes target slices and the transitions used to build their artifacts.

**PARAMETERS**


| Name  | Description | Default Value |
| :------------- | :------------- | :------------- |
| <a id="flutter_platform-name"></a>name |  the platform's short name. The core names its per-platform targets with it and uses it as the key in per-platform maps such as `native_build_env` and `hook_outputs`. With `experimental_standalone_assets` it is also the Target OS, so it must be the OS name, such as `android`.   |  required |
| <a id="flutter_platform-target_platforms"></a>target_platforms |  the platform labels this platform builds for. Must not be empty.   |  required |
| <a id="flutter_platform-constraint"></a>constraint |  a constraint value that selects this platform's configuration.   |  required |
| <a id="flutter_platform-slices_rule"></a>slices_rule |  optional rule that returns split outputs keyed by `str(platform_label)`. None uses the core's `flutter_target_slices`.   |  `None` |
| <a id="flutter_platform-neutral_files_rule"></a>neutral_files_rule |  optional rule that applies a 1:1 configuration transition to its source. None uses the core's default.   |  `None` |
| <a id="flutter_platform-native_build_env"></a>native_build_env |  the default environment for native asset hooks on this platform. A core `native_build_env` argument overrides it.   |  `None` |
| <a id="flutter_platform-shader_targets"></a>shader_targets |  the platform-owned shader sources for the standalone bundle.   |  `[]` |
| <a id="flutter_platform-shader_compiler_args"></a>shader_compiler_args |  the target backend flags for the platform's shaders.   |  `[]` |

**RETURNS**

A struct with the fields `name`, `target_platforms`, `constraint`,
`slices_rule`, `neutral_files_rule`, `native_build_env`, `shader_targets`
and `shader_compiler_args`. `slices_rule` and `neutral_files_rule` hold the
core defaults when None was passed.


<a id="flutter_pubspec"></a>

## flutter_pubspec

<pre>
load("@rules_flutter_core//flutter:defs.bzl", "flutter_pubspec")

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


<a id="flutter_run"></a>

## flutter_run

<pre>
load("@rules_flutter_core//flutter:defs.bzl", "flutter_run")

flutter_run(<a href="#flutter_run-name">name</a>, <a href="#flutter_run-tags">tags</a>, *, <a href="#flutter_run-app">app</a>, <a href="#flutter_run-kwargs">**kwargs</a>)
</pre>

Runs the app from a platform deployable target with ibazel change notifications enabled.

The launcher is experimental. Build and test rules do not depend on it.

Before the first launch, run `bazel run @rules_flutter_core//flutter -- pub get` in the package that holds pubspec.yaml; the launcher fails without its package configuration.

`app` must provide `FlutterDeployInfo` with a prebuilt `artifact` and non-None
core `run_sources` (`FlutterRunSourcesInfo`). The platform deployable must
combine its platform rules with the core app. `reinstall_fingerprint` is
optional and enables reinstall detection when provided.


**PARAMETERS**


| Name  | Description | Default Value |
| :------------- | :------------- | :------------- |
| <a id="flutter_run-name"></a>name |  the launcher's target name.   |  required |
| <a id="flutter_run-tags"></a>tags |  extra tags for the launcher. `ibazel_notify_changes` is always added.   |  `[]` |
| <a id="flutter_run-app"></a>app |  the platform deployable target to run, as described above.   |  required |
| <a id="flutter_run-kwargs"></a>`**kwargs` |  forwarded to the launcher rule, which accepts common rule attributes such as `visibility` and `testonly`.   |  not applicable |


<a id="flutter_target_slices_rule"></a>

## flutter_target_slices_rule

<pre>
load("@rules_flutter_core//flutter:defs.bzl", "flutter_target_slices_rule")

flutter_target_slices_rule(<a href="#flutter_target_slices_rule-slice_transition">slice_transition</a>)
</pre>

Creates a split rule keyed by `str(platform_label)` for target-slice metadata.

**PARAMETERS**


| Name  | Description | Default Value |
| :------------- | :------------- | :------------- |
| <a id="flutter_target_slices_rule-slice_transition"></a>slice_transition |  a transition that returns one configuration per `target_platforms` label, keyed by `str(label)`, each setting that label as the platform.   |  required |

**RETURNS**

The rule. Each instance provides one slice per target platform, in
`target_platforms` order. Pass an instance to `flutter_assets.target_slices`.


<a id="flutter_test"></a>

## flutter_test

<pre>
load("@rules_flutter_core//flutter:defs.bzl", "flutter_test")

flutter_test(<a href="#flutter_test-name">name</a>, <a href="#flutter_test-package">package</a>, <a href="#flutter_test-src">src</a>, <a href="#flutter_test-srcs">srcs</a>, <a href="#flutter_test-data">data</a>, <a href="#flutter_test-dart_defines">dart_defines</a>, <a href="#flutter_test-goldens">goldens</a>, <a href="#flutter_test-materialize">materialize</a>, <a href="#flutter_test-materialize_mode">materialize_mode</a>,
             <a href="#flutter_test-env">env</a>, <a href="#flutter_test-env_inherit">env_inherit</a>, <a href="#flutter_test-kwargs">**kwargs</a>)
</pre>

Runs one Dart test file in-process on flutter_tester.

The package's inputs come from `package`, a flutter_package target: its pubspec,
libraries, dependencies and assets. The test's own inputs are `src` and `srcs`.

    flutter_test(
        name = "widget_test",
        package = ":app",
        src = "test/widget_test.dart",
        goldens = glob(["test/goldens/**"], allow_empty = True),
    )

`bazel test` never writes. To create or update goldens, run
`bazel run :widget_test_update_goldens`, which rewrites the goldens the test
requests beside the test file. It is declared whenever `goldens` is passed,
including as `[]`, so pass `glob(..., allow_empty = True)` before the first
golden exists. A golden must be declared here to be compared: a request for an
undeclared one fails with the target to run.

Goldens are compared against the pixels the test renders, so a golden that
depends on the platform needs one file per platform, both declared here.

The test's working directory is the package root, as for `flutter test`.
`materialize` lists package directories to copy in as real files, for code
that lists them with `Directory.listSync` (runfiles are symlinks). Each must
have a file declared in `data`, `srcs` or `goldens`. `materialize_mode =
"hardlink"` links the files instead of copying: a write through a link
changes the file it links to, so use it only for read-only data.

Bazel sets TZ=UTC for the test. Override it, or any other variable, with
`env`, and inherit from the invoking shell with `env_inherit`.


**PARAMETERS**


| Name  | Description | Default Value |
| :------------- | :------------- | :------------- |
| <a id="flutter_test-name"></a>name |  the launcher's name. Also prefixes the bootstrap and kernel targets.   |  required |
| <a id="flutter_test-package"></a>package |  the flutter_package target of the package the test belongs to.   |  required |
| <a id="flutter_test-src"></a>src |  the test file, relative to the package.   |  required |
| <a id="flutter_test-srcs"></a>srcs |  the test's other sources, including any flutter_test_config.dart. A test importing a file not listed here fails to compile.   |  `[]` |
| <a id="flutter_test-data"></a>data |  runtime files the test reads.   |  `[]` |
| <a id="flutter_test-dart_defines"></a>dart_defines |  `-D` constants this test compiles with. Not the app's.   |  `{}` |
| <a id="flutter_test-goldens"></a>goldens |  golden files the test compares against, as a list of labels. Passing a value, even `[]`, declares `<name>_update_goldens`.   |  `None` |
| <a id="flutter_test-materialize"></a>materialize |  package-relative directories to copy in as real files.   |  `[]` |
| <a id="flutter_test-materialize_mode"></a>materialize_mode |  `copy` (the default) or `hardlink`.   |  `"copy"` |
| <a id="flutter_test-env"></a>env |  environment variables for the test, as a dict.   |  `{}` |
| <a id="flutter_test-env_inherit"></a>env_inherit |  names of environment variables inherited from the shell.   |  `[]` |
| <a id="flutter_test-kwargs"></a>`**kwargs` |  forwarded to the launcher test rule. `testonly` also applies to the generated metadata, bootstrap, kernel and update target. The update target takes only `visibility` and `testonly`.   |  not applicable |


<a id="flutter_test_suite"></a>

## flutter_test_suite

<pre>
load("@rules_flutter_core//flutter:defs.bzl", "flutter_test_suite")

flutter_test_suite(<a href="#flutter_test_suite-name">name</a>, <a href="#flutter_test_suite-package">package</a>, <a href="#flutter_test_suite-srcs">srcs</a>, <a href="#flutter_test_suite-tests">tests</a>, <a href="#flutter_test_suite-kwargs">**kwargs</a>)
</pre>

Runs each test file of the package as its own flutter_test, under one test_suite.

    flutter_test_suite(
        name = "tests",
        package = ":app",
    )

`srcs` defaults to `test/**/*_test.dart`. A test is named after its file without
`.dart`: `test/widget/foo_test.dart` is `:test/widget/foo_test`. A new file needs no
edit here. Each test is a separate process, as in `flutter test`.

Every test takes the package's other `test/**/*.dart` files, and its root
`flutter_test_config.dart`, as inputs. The kernel reads only the ones its test
imports, so an edit to a helper re-runs the tests that import it, and an edit to a
test file re-runs only that test. A `flutter_test_config.dart` applies to the tests
below it, nearest first, as in `flutter test`. The suite must be declared next to
`pubspec.yaml`, in the package of the test package; a hand-written `flutter_test` works elsewhere.

A test whose directory has a `goldens/` directory gets its files and a
`<name>_update_goldens` target, and so does every other test in that directory.
A directory without goldens gets neither. The suite finds `goldens/**` beside
each test itself, so it rejects an explicit `goldens` argument. Declare the
first golden with a hand-written flutter_test, passing `goldens = glob(["test/goldens/**"],
allow_empty = True)`, then run its `_update_goldens` target.

Keyword arguments go to every test: `data`, `dart_defines`, `env`, `env_inherit`,
`materialize`, `materialize_mode`, `size`, `timeout`, `shard_count` and `tags`.
`tags`, `visibility` and `testonly` also go to the test_suite. A file that needs
other settings is left out of `srcs`, declared with flutter_test, and added to
`tests`.


**PARAMETERS**


| Name  | Description | Default Value |
| :------------- | :------------- | :------------- |
| <a id="flutter_test_suite-name"></a>name |  the test_suite's name.   |  required |
| <a id="flutter_test_suite-package"></a>package |  the flutter_package target of the package.   |  required |
| <a id="flutter_test_suite-srcs"></a>srcs |  the test files, relative to the package. Defaults to `test/**/*_test.dart`.   |  `None` |
| <a id="flutter_test_suite-tests"></a>tests |  more labels for the test_suite, such as hand-written flutter_test targets.   |  `[]` |
| <a id="flutter_test_suite-kwargs"></a>`**kwargs` |  forwarded to every flutter_test. `testonly` also applies to each generated test's metadata, bootstrap, kernel and update target.   |  not applicable |


<a id="platform_neutral_files_rule"></a>

## platform_neutral_files_rule

<pre>
load("@rules_flutter_core//flutter:defs.bzl", "platform_neutral_files_rule")

platform_neutral_files_rule(<a href="#platform_neutral_files_rule-configuration_transition">configuration_transition</a>)
</pre>

Creates a file pass-through rule with a 1:1 source configuration transition.

**PARAMETERS**


| Name  | Description | Default Value |
| :------------- | :------------- | :------------- |
| <a id="platform_neutral_files_rule-configuration_transition"></a>configuration_transition |  a transition that returns exactly one configuration for `src`. The core default sets the host platform.   |  required |

**RETURNS**

The rule. Its instances pass `src`'s default files through, and also its
`FlutterRunSourcesInfo` and `native_link_outputs` output group when `src`
provides them.


