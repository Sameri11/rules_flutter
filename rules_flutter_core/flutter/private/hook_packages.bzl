"""Private package identities for analysis-time native hook checks."""

visibility("public")

FlutterHookOutputsInfo = provider(
    doc = """Platform-neutral native outputs for one Target OS.

The manifest JSON contains `target_os`, `slices` (`slice id` to opaque
`code_config` JSON), and `packages` (package name to version plus either
`empty: true` or supplied code assets with id, file and link mode). A package
may also name a link hook and per-slice link inputs. `link_outputs` maps each
slice id to declared output paths by asset id, so analysis can declare the
files without reading the generated manifest.""",
    fields = {
        "target_os": "Target OS represented by the manifest.",
        "manifest": "Recipe manifest for this Target OS.",
        "link_inputs": "Native files consumed by link hooks.",
        "link_outputs": "Expected dynamic outputs keyed by slice, package, asset id and filename.",
        "link_toolchain": "Platform-provided link toolchain inputs.",
    },
)

FlutterHookPackagesInfo = provider(
    doc = "Production package identities and directories for staged native build hooks.",
    fields = {
        "package_dirs": "dict from production package names to execroot-relative directories",
        "hook_packages": "dict from production package names with hook/build.dart or hook/link.dart to locked versions",
        "link_hook_packages": "dict from production package names with hook/link.dart to locked versions",
        "link_hook_closures": "dict from link-hook package names to their transitive production dependency names",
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
            link_hook_packages = ctx.attr.link_hook_packages,
            link_hook_closures = ctx.attr.link_hook_closures,
        ),
    ]

flutter_hook_packages = rule(
    implementation = _flutter_hook_packages_impl,
    attrs = {
        "srcs": attr.label_list(allow_files = True),
        "package_dirs": attr.string_dict(),
        "hook_packages": attr.string_dict(),
        "link_hook_packages": attr.string_dict(),
        "link_hook_closures": attr.string_list_dict(),
    },
)
