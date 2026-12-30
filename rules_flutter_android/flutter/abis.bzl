"""Public Android ABI names and the target data mapped from each one.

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
"""

visibility("public")

# Android CPUs recognized but not supported by Flutter's cached engine.
_UNSUPPORTED_ANDROID_CPU_CONSTRAINTS = {
    Label("@platforms//cpu:x86_32"): "x86",
    Label("@platforms//cpu:riscv64"): "riscv64",
}

def _abi(target_platform, engine_dir, cpu_constraint, snapshot_flags = []):
    return struct(
        target_platform = target_platform,
        engine_dir = engine_dir,
        cpu_constraint = cpu_constraint,
        snapshot_flags = snapshot_flags,
    )

ABIS = {
    "arm64-v8a": _abi(
        target_platform = "android-arm64",
        engine_dir = {"release": "android-arm64-release"},
        cpu_constraint = Label("@platforms//cpu:arm64"),
    ),
    "x86_64": _abi(
        target_platform = "android-x64",
        engine_dir = {"release": "android-x64-release"},
        cpu_constraint = Label("@platforms//cpu:x86_64"),
    ),
    "armeabi-v7a": _abi(
        target_platform = "android-arm",
        engine_dir = {"release": "android-arm-release"},
        cpu_constraint = Label("@platforms//cpu:armv7"),
        # Keep gen_snapshot output compatible with Flutter's armv7 engine ABI.
        snapshot_flags = ["--no-sim-use-hardfp", "--no-use-integer-division"],
    ),
}

def _abi_cpu_constraints():
    constraints = {entry.cpu_constraint: abi for abi, entry in ABIS.items()}
    for constraint, name in _UNSUPPORTED_ANDROID_CPU_CONSTRAINTS.items():
        if constraint in constraints:
            fail("ABIS and unsupported Android CPUs both name {}.".format(constraint))
        constraints[constraint] = name
    return constraints

ABI_PLATFORM_ATTRS = {
    "_cpu_constraints": attr.label_keyed_string_dict(default = _abi_cpu_constraints()),
    "_android_os": attr.label(default = Label("@platforms//os:android")),
}

def abi_from_platform(ctx):
    """Return the ABI name of the target platform's Android CPU.

    Recognizes the CPUs of the ABIS entries, and also x86 and riscv64, which are
    not supported packaging ABIs. Returns None for a platform that is not Android
    and for an Android platform whose CPU is not recognized.

    Args:
      ctx: The rule context whose target platform is being inspected. The rule
        must merge ABI_PLATFORM_ATTRS into its attrs.

    Returns:
      For a recognized Android CPU, its ABI name: an ABIS key, or `x86` or `riscv64`.
      None otherwise.
    """
    android = ctx.attr._android_os[platform_common.ConstraintValueInfo]
    if not ctx.target_platform_has_constraint(android):
        return None
    for target, name in ctx.attr._cpu_constraints.items():
        if ctx.target_platform_has_constraint(target[platform_common.ConstraintValueInfo]):
            return name
    return None
