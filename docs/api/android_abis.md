<!-- Generated with Stardoc: http://skydoc.bazel.build -->

Public Android ABI names and the target data mapped from each one.

The ABI spelling is the name consumers use and the name that appears in APKs.

## ABIS

```starlark
load("@rules_flutter_android//flutter:abis.bzl", "ABIS")
```

The supported packaging ABIs, keyed by ABI name: `arm64-v8a`, `x86_64` and
`armeabi-v7a`. Each value describes its ABI. `target_platform` is the Flutter engine
target platform, such as `android-arm64`. `engine_dir` maps each build mode to its
engine directory; only `release` is set. `cpu_constraint` is the `@platforms` CPU
constraint that selects the ABI. `snapshot_flags` lists extra gen_snapshot flags and
is empty for ABIs that need none.

## ABI_PLATFORM_ATTRS

```starlark
load("@rules_flutter_android//flutter:abis.bzl", "ABI_PLATFORM_ATTRS")
```

Attributes that let a rule identify its ABI from its target platform. Merge them
into the `attrs` of a rule that calls `abi_from_platform`.

<a id="abi_from_platform"></a>

## abi_from_platform

<pre>
load("@rules_flutter_android//flutter:abis.bzl", "abi_from_platform")

abi_from_platform(<a href="#abi_from_platform-ctx">ctx</a>)
</pre>

Return the ABI name of the target platform's Android CPU.

Recognizes the CPUs of the ABIS entries, and also x86 and riscv64, which are
not supported packaging ABIs. Returns None for a platform that is not Android
and for an Android platform whose CPU is not recognized.


**PARAMETERS**


| Name  | Description | Default Value |
| :------------- | :------------- | :------------- |
| <a id="abi_from_platform-ctx"></a>ctx |  The rule context whose target platform is being inspected. The rule must merge ABI_PLATFORM_ATTRS into its attrs.   |  required |

**RETURNS**

For a recognized Android CPU, its ABI name: an ABIS key, or `x86` or `riscv64`.
None otherwise.


