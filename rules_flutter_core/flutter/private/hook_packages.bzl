"""Private package identities for analysis-time native hook checks."""

visibility("public")

FlutterHookPackagesInfo = provider(
    doc = "Production package identities and directories for staged native build hooks.",
    fields = {
        "package_dirs": "dict from production package names to execroot-relative directories",
        "hook_packages": "dict from production package names with hook/build.dart or hook/link.dart to locked versions",
        "link_hook_packages": "dict from production package names with hook/link.dart to locked versions",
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
        ),
    ]

flutter_hook_packages = rule(
    implementation = _flutter_hook_packages_impl,
    attrs = {
        "srcs": attr.label_list(allow_files = True),
        "package_dirs": attr.string_dict(),
        "hook_packages": attr.string_dict(),
        "link_hook_packages": attr.string_dict(),
    },
)
