"""Public rules for platform-owned Flutter target toolchains.

A platform ruleset declares one `flutter_target_toolchain` per target slice and
one `flutter_aot_toolchain` per AOT compiler. Register each with `toolchain()`
under `@rules_flutter_core//flutter:target_toolchain_type` or
`@rules_flutter_core//flutter:aot_toolchain_type`, constrained to the platform
it serves. Core rules read the data through the providers below.
"""

FlutterTargetToolchainInfo = provider(
    doc = "Target-platform data used by Flutter compilation rules.",
    fields = {
        "target_os": "Target OS passed to the AOT kernel compiler.",
        "snapshot_flags": "Target-specific gen_snapshot flags.",
        "target_platform": "Flutter bundle target-platform spelling.",
        "slice_id": "Stable identifier for this target slice.",
    },
)

FlutterAotToolchainInfo = provider(
    doc = "AOT compiler and artifact format for a target platform.",
    fields = {
        "gen_snapshot_release": "Host executable used to produce the release AOT artifact.",
        "output_kind": "Neutral artifact kind, such as elf or assembly.",
        "output_name": "Artifact basename produced by the compiler.",
        "snapshot_kind": "gen_snapshot snapshot kind argument.",
        "output_flag": "gen_snapshot output argument prefix.",
        "strip_flag": "Optional compiler flag for stripping the artifact.",
    },
)

def _flutter_target_toolchain_impl(ctx):
    return [platform_common.ToolchainInfo(flutter_target = FlutterTargetToolchainInfo(
        target_os = ctx.attr.target_os,
        snapshot_flags = ctx.attr.snapshot_flags,
        target_platform = ctx.attr.target_platform,
        slice_id = ctx.attr.slice_id,
    ))]

def _flutter_aot_toolchain_impl(ctx):
    return [platform_common.ToolchainInfo(flutter_aot = FlutterAotToolchainInfo(
        gen_snapshot_release = ctx.executable.gen_snapshot_release,
        output_kind = ctx.attr.output_kind,
        output_name = ctx.attr.output_name,
        snapshot_kind = ctx.attr.snapshot_kind,
        output_flag = ctx.attr.output_flag,
        strip_flag = ctx.attr.strip_flag,
    ))]

flutter_target_toolchain = rule(
    implementation = _flutter_target_toolchain_impl,
    doc = "Target-platform data for one target slice, provided under the target toolchain type.",
    attrs = {
        "target_os": attr.string(
            mandatory = True,
            doc = "Target OS of the slice. Core passes it to the AOT kernel compiler as its target OS.",
        ),
        "snapshot_flags": attr.string_list(
            doc = "Extra gen_snapshot arguments for this slice, passed before the output argument. Empty by default.",
        ),
        "target_platform": attr.string(
            mandatory = True,
            doc = "The Flutter target platform name. Core passes it as `--target-platform` when it builds this slice's bundle.",
        ),
        "slice_id": attr.string(
            mandatory = True,
            doc = "Stable name for the slice. It names the slice's bundle directory and identifies the slice in target-slice metadata and asset outputs.",
        ),
    },
)

flutter_aot_toolchain = rule(
    implementation = _flutter_aot_toolchain_impl,
    doc = "The AOT compiler and artifact format for a target, provided under the AOT toolchain type.",
    attrs = {
        "gen_snapshot_release": attr.label(
            mandatory = True,
            executable = True,
            cfg = "exec",
            allow_single_file = True,
            doc = "The gen_snapshot executable, built for the execution platform.",
        ),
        "output_kind": attr.string(
            mandatory = True,
            doc = "Neutral name of the artifact kind, such as elf or assembly. Flutter's artifact info reports it as the AOT kind.",
        ),
        "output_name": attr.string(
            mandatory = True,
            doc = "Basename of the AOT artifact inside its target's output directory.",
        ),
        "snapshot_kind": attr.string(
            mandatory = True,
            doc = "The gen_snapshot `--snapshot_kind` value, such as app-aot-elf.",
        ),
        "output_flag": attr.string(
            mandatory = True,
            doc = "Prefix gen_snapshot takes before the output path, such as `--elf=`.",
        ),
        "strip_flag": attr.string(
            doc = "gen_snapshot flag that strips the artifact. Empty means no strip flag is passed, even when stripping is requested.",
        ),
    },
)
