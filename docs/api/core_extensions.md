<!-- Generated with Stardoc: http://skydoc.bazel.build -->

Supported module-extension API for Flutter Consumer Modules.

Consumers declare the expected Flutter SDK version with the `flutter.sdk` tag.
Downloads support stable Flutter 3.47.0 or newer. The extension validates the
declared version during evaluation and assembles its repositories lazily.

Platform-specific extensions load from their owning ruleset.

<a id="flutter"></a>

## flutter

<pre>
flutter = use_extension("@rules_flutter_core//flutter:extensions.bzl", "flutter")
flutter.sdk(<a href="#flutter.sdk-base_url">base_url</a>, <a href="#flutter.sdk-sha256">sha256</a>, <a href="#flutter.sdk-unsafe_writable_cache">unsafe_writable_cache</a>, <a href="#flutter.sdk-urls">urls</a>, <a href="#flutter.sdk-version">version</a>)
flutter.engine_artifact(<a href="#flutter.engine_artifact-name">name</a>, <a href="#flutter.engine_artifact-extract">extract</a>, <a href="#flutter.engine_artifact-path">path</a>, <a href="#flutter.engine_artifact-storage_path">storage_path</a>)
flutter.cache_entry(<a href="#flutter.cache_entry-directories">directories</a>, <a href="#flutter.cache_entry-stamps">stamps</a>)
</pre>

Provisions the Flutter SDK and its engine artifacts. Declare the `sdk` tag once, in the root module; `engine_artifact` and `cache_entry` tags may come from any module.


**TAG CLASSES**

<a id="flutter.sdk"></a>

### sdk

Provisions a stable Flutter SDK at version 3.47.0 or newer. `sha256` and `urls` override SDK-piece and declared engine-artifact pins by name; `base_url` mirrors Flutter storage URLs for both.

**Attributes**

| Name  | Description | Type | Mandatory | Default |
| :------------- | :------------- | :------------- | :------------- | :------------- |
| <a id="flutter.sdk-base_url"></a>base_url |  Optional mirror for Flutter storage URLs, including release metadata and engine_stamp.json.   | String | optional |  `""`  |
| <a id="flutter.sdk-sha256"></a>sha256 |  Optional SHA-256 overrides keyed by SDK piece or engine artifact name.   | <a href="https://bazel.build/rules/lib/core/dict">Dictionary: String -> String</a> | optional |  `{}`  |
| <a id="flutter.sdk-unsafe_writable_cache"></a>unsafe_writable_cache |  Leave the SDK cache writable for unsupported developer commands.   | Boolean | optional |  `False`  |
| <a id="flutter.sdk-urls"></a>urls |  Optional download URL lists keyed by SDK piece or engine artifact name.   | <a href="https://bazel.build/rules/lib/core/dict">Dictionary: String -> List of strings</a> | optional |  `{}`  |
| <a id="flutter.sdk-version"></a>version |  The stable Flutter SDK version, as X.Y.Z, at 3.47.0 or newer. Prerelease versions are rejected. Only the root module's tag is read, and it must appear exactly once.   | String | required |  |

<a id="flutter.engine_artifact"></a>

### engine_artifact

Declares a pinned engine artifact repository. Use exactly one of `path` (relative to the engine storage directory) or `storage_path` (relative to Flutter storage with `{engine_content_hash}` substitution). `extract = False` downloads one file exposed as `:file`. `flutter.sdk` overrides apply by artifact name, and `base_url` mirrors storage URLs.

**Attributes**

| Name  | Description | Type | Mandatory | Default |
| :------------- | :------------- | :------------- | :------------- | :------------- |
| <a id="flutter.engine_artifact-name"></a>name |  Repository name imported by the declaring ruleset.   | <a href="https://bazel.build/concepts/labels#target-names">Name</a> | required |  |
| <a id="flutter.engine_artifact-extract"></a>extract |  Extract the artifact as an archive, or expose one downloaded file as `:file`.   | Boolean | optional |  `True`  |
| <a id="flutter.engine_artifact-path"></a>path |  Archive path relative to the pinned engine hash's storage directory; mutually exclusive with `storage_path`.   | String | optional |  `""`  |
| <a id="flutter.engine_artifact-storage_path"></a>storage_path |  File or archive path relative to Flutter storage; `{engine_content_hash}` is substituted. Mutually exclusive with `path`.   | String | optional |  `""`  |

<a id="flutter.cache_entry"></a>

### cache_entry

Adds SDK cache directories and stamp files. Entries from every module in the build are merged.

**Attributes**

| Name  | Description | Type | Mandatory | Default |
| :------------- | :------------- | :------------- | :------------- | :------------- |
| <a id="flutter.cache_entry-directories"></a>directories |  Directories created under the SDK's bin/cache. `{host}` is replaced by the host's engine directory name.   | List of strings | optional |  `[]`  |
| <a id="flutter.cache_entry-stamps"></a>stamps |  Cache entry names created under the SDK's bin/cache, each holding the Flutter engine revision.   | List of strings | optional |  `[]`  |


<a id="pub"></a>

## pub

<pre>
pub = use_extension("@rules_flutter_core//flutter:extensions.bzl", "pub")
pub.lock(<a href="#pub.lock-name">name</a>, <a href="#pub.lock-lock">lock</a>, <a href="#pub.lock-path_package_root">path_package_root</a>, <a href="#pub.lock-test_deps_exclude">test_deps_exclude</a>)
</pre>

Creates one pub hub repository per `lock` tag, from that tag's pubspec.lock. Hub names must be unique across every module that uses this extension.


**TAG CLASSES**

<a id="pub.lock"></a>

### lock

One pubspec.lock and the hub repository generated from it.

**Attributes**

| Name  | Description | Type | Mandatory | Default |
| :------------- | :------------- | :------------- | :------------- | :------------- |
| <a id="pub.lock-name"></a>name |  Hub repository name, e.g. `pub`. Unique across every module using this extension.   | <a href="https://bazel.build/concepts/labels#target-names">Name</a> | required |  |
| <a id="pub.lock-lock"></a>lock |  The project's pubspec.lock. pubspec.yaml must sit beside it.   | <a href="https://bazel.build/concepts/labels">Label</a> | required |  |
| <a id="pub.lock-path_package_root"></a>path_package_root |  File label whose directory resolves relative path packages in the lock, instead of the directory containing the lock.   | <a href="https://bazel.build/concepts/labels">Label</a> | optional |  `None`  |
| <a id="pub.lock-test_deps_exclude"></a>test_deps_exclude |  Packages to leave out of the test deps kernel, by name. A direct package whose libraries do not compile there fails the build naming it; list it here, and each test that imports it compiles it itself.   | List of strings | optional |  `[]`  |


