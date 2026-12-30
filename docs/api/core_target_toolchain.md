<!-- Generated with Stardoc: http://skydoc.bazel.build -->

Public rules for platform-owned Flutter target toolchains.

<a id="flutter_aot_toolchain"></a>

## flutter_aot_toolchain

<pre>
load("@rules_flutter_core//flutter:target_toolchain.bzl", "flutter_aot_toolchain")

flutter_aot_toolchain(<a href="#flutter_aot_toolchain-name">name</a>, <a href="#flutter_aot_toolchain-gen_snapshot_release">gen_snapshot_release</a>, <a href="#flutter_aot_toolchain-output_flag">output_flag</a>, <a href="#flutter_aot_toolchain-output_kind">output_kind</a>, <a href="#flutter_aot_toolchain-output_name">output_name</a>,
                      <a href="#flutter_aot_toolchain-snapshot_kind">snapshot_kind</a>, <a href="#flutter_aot_toolchain-strip_flag">strip_flag</a>)
</pre>



**ATTRIBUTES**


| Name  | Description | Type | Mandatory | Default |
| :------------- | :------------- | :------------- | :------------- | :------------- |
| <a id="flutter_aot_toolchain-name"></a>name |  A unique name for this target.   | <a href="https://bazel.build/concepts/labels#target-names">Name</a> | required |  |
| <a id="flutter_aot_toolchain-gen_snapshot_release"></a>gen_snapshot_release |  -   | <a href="https://bazel.build/concepts/labels">Label</a> | required |  |
| <a id="flutter_aot_toolchain-output_flag"></a>output_flag |  -   | String | required |  |
| <a id="flutter_aot_toolchain-output_kind"></a>output_kind |  -   | String | required |  |
| <a id="flutter_aot_toolchain-output_name"></a>output_name |  -   | String | required |  |
| <a id="flutter_aot_toolchain-snapshot_kind"></a>snapshot_kind |  -   | String | required |  |
| <a id="flutter_aot_toolchain-strip_flag"></a>strip_flag |  -   | String | optional |  `""`  |


<a id="flutter_target_toolchain"></a>

## flutter_target_toolchain

<pre>
load("@rules_flutter_core//flutter:target_toolchain.bzl", "flutter_target_toolchain")

flutter_target_toolchain(<a href="#flutter_target_toolchain-name">name</a>, <a href="#flutter_target_toolchain-slice_id">slice_id</a>, <a href="#flutter_target_toolchain-snapshot_flags">snapshot_flags</a>, <a href="#flutter_target_toolchain-target_os">target_os</a>, <a href="#flutter_target_toolchain-target_platform">target_platform</a>)
</pre>



**ATTRIBUTES**


| Name  | Description | Type | Mandatory | Default |
| :------------- | :------------- | :------------- | :------------- | :------------- |
| <a id="flutter_target_toolchain-name"></a>name |  A unique name for this target.   | <a href="https://bazel.build/concepts/labels#target-names">Name</a> | required |  |
| <a id="flutter_target_toolchain-slice_id"></a>slice_id |  -   | String | required |  |
| <a id="flutter_target_toolchain-snapshot_flags"></a>snapshot_flags |  -   | List of strings | optional |  `[]`  |
| <a id="flutter_target_toolchain-target_os"></a>target_os |  -   | String | required |  |
| <a id="flutter_target_toolchain-target_platform"></a>target_platform |  -   | String | required |  |


<a id="FlutterAotToolchainInfo"></a>

## FlutterAotToolchainInfo

<pre>
load("@rules_flutter_core//flutter:target_toolchain.bzl", "FlutterAotToolchainInfo")

FlutterAotToolchainInfo(<a href="#FlutterAotToolchainInfo-gen_snapshot_release">gen_snapshot_release</a>, <a href="#FlutterAotToolchainInfo-output_kind">output_kind</a>, <a href="#FlutterAotToolchainInfo-output_name">output_name</a>, <a href="#FlutterAotToolchainInfo-snapshot_kind">snapshot_kind</a>, <a href="#FlutterAotToolchainInfo-output_flag">output_flag</a>,
                        <a href="#FlutterAotToolchainInfo-strip_flag">strip_flag</a>)
</pre>

AOT compiler and artifact format for a target platform.

**FIELDS**

| Name  | Description |
| :------------- | :------------- |
| <a id="FlutterAotToolchainInfo-gen_snapshot_release"></a>gen_snapshot_release |  Host executable used to produce the release AOT artifact.    |
| <a id="FlutterAotToolchainInfo-output_kind"></a>output_kind |  Neutral artifact kind, such as elf or assembly.    |
| <a id="FlutterAotToolchainInfo-output_name"></a>output_name |  Artifact basename produced by the compiler.    |
| <a id="FlutterAotToolchainInfo-snapshot_kind"></a>snapshot_kind |  gen_snapshot snapshot kind argument.    |
| <a id="FlutterAotToolchainInfo-output_flag"></a>output_flag |  gen_snapshot output argument prefix.    |
| <a id="FlutterAotToolchainInfo-strip_flag"></a>strip_flag |  Optional compiler flag for stripping the artifact.    |


<a id="FlutterTargetToolchainInfo"></a>

## FlutterTargetToolchainInfo

<pre>
load("@rules_flutter_core//flutter:target_toolchain.bzl", "FlutterTargetToolchainInfo")

FlutterTargetToolchainInfo(<a href="#FlutterTargetToolchainInfo-target_os">target_os</a>, <a href="#FlutterTargetToolchainInfo-snapshot_flags">snapshot_flags</a>, <a href="#FlutterTargetToolchainInfo-target_platform">target_platform</a>, <a href="#FlutterTargetToolchainInfo-slice_id">slice_id</a>)
</pre>

Target-platform data used by Flutter compilation rules.

**FIELDS**

| Name  | Description |
| :------------- | :------------- |
| <a id="FlutterTargetToolchainInfo-target_os"></a>target_os |  Target OS passed to the AOT kernel compiler.    |
| <a id="FlutterTargetToolchainInfo-snapshot_flags"></a>snapshot_flags |  Target-specific gen_snapshot flags.    |
| <a id="FlutterTargetToolchainInfo-target_platform"></a>target_platform |  Flutter bundle target-platform spelling.    |
| <a id="FlutterTargetToolchainInfo-slice_id"></a>slice_id |  Stable identifier for this target slice.    |


