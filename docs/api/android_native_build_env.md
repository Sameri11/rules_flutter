<!-- Generated with Stardoc: http://skydoc.bazel.build -->

The Android SDK as a native build environment.

flutter_core runs an app's native build hooks through `flutter build`. Those
hooks find the SDK through ANDROID_HOME, so this rule exports it for the action
that runs them.

<a id="native_build_env"></a>

## native_build_env

<pre>
load("@rules_flutter_android//flutter:native_build_env.bzl", "native_build_env")

native_build_env(<a href="#native_build_env-name">name</a>)
</pre>

Exports the Android SDK location to a native build hook.

**ATTRIBUTES**


| Name  | Description | Type | Mandatory | Default |
| :------------- | :------------- | :------------- | :------------- | :------------- |
| <a id="native_build_env-name"></a>name |  A unique name for this target.   | <a href="https://bazel.build/concepts/labels#target-names">Name</a> | required |  |


