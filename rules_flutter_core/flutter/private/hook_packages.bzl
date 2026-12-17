"""Private package identities for analysis-time native hook checks."""

visibility("public")

FlutterHookOutputsInfo = provider(
    doc = """Platform-neutral native outputs for one Target OS.

The manifest JSON contains `target_os`, `slices` (`slice id` to opaque
`code_config` JSON), and `packages` (package name to version plus either
`empty: true` or supplied code assets with id, file and link mode). A package
may also name a link hook and per-slice link inputs.""",
    fields = {
        "target_os": "Target OS represented by the manifest.",
        "manifest": "Recipe manifest for this Target OS.",
        "link_inputs": "Native files consumed by link hooks.",
        "link_toolchain": "Platform-provided link toolchain inputs.",
    },
)

FlutterHookPackagesInfo = provider(
    doc = "Production package identities and directories for staged native build hooks.",
    fields = {
        "package_dirs": "dict from production package names to execroot-relative directories",
        "hook_packages": "dict from production package names with hook/build.dart or hook/link.dart to locked versions",
    },
)

def staged_hook_packages(package_dirs, staged_paths):
    staged = {path: True for path in staged_paths}
    return [
        name
        for name in sorted(package_dirs.keys())
        if ((package_dirs[name] + "/" if package_dirs[name] else "") + "hook/build.dart") in staged
    ]

def _flutter_hook_packages_impl(ctx):
    return [
        DefaultInfo(files = depset(ctx.files.srcs)),
        FlutterHookPackagesInfo(
            package_dirs = ctx.attr.package_dirs,
            hook_packages = ctx.attr.hook_packages,
        ),
    ]

flutter_hook_packages = rule(
    implementation = _flutter_hook_packages_impl,
    attrs = {
        "srcs": attr.label_list(allow_files = True),
        "package_dirs": attr.string_dict(),
        "hook_packages": attr.string_dict(),
    },
)
