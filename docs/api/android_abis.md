<!-- Generated with Stardoc: http://skydoc.bazel.build -->

Public Android ABI names and the target data mapped from each one.

The ABI spelling is the name consumers use and the name that appears in APKs.

## ABIS

Android ABI names mapped to target and engine settings for packaging.

## ABI_PLATFORM_ATTRS

Add these attributes to rules that call `abi_from_platform`.

<a id="abi_from_platform"></a>

## abi_from_platform

<pre>
load("@rules_flutter_android//flutter:abis.bzl", "abi_from_platform")

abi_from_platform(<a href="#abi_from_platform-ctx">ctx</a>)
</pre>

Return the supported/unsupported Android ABI name or None for other OSes.

**PARAMETERS**


| Name  | Description | Default Value |
| :------------- | :------------- | :------------- |
| <a id="abi_from_platform-ctx"></a>ctx |  The rule context whose target platform is being inspected.   |  none |

**RETURNS**

The recognized ABI name, including x86 or riscv64. Check membership in
ABIS for support. Returns None for other operating systems or unknown CPUs.


