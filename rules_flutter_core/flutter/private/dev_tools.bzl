"""Executable developer tools from the registered Flutter SDK."""

visibility(["//flutter"])

_TOOLCHAIN = "//flutter/private:flutter_toolchain_type"

def _launcher(ctx, mode, tools_dir, extra = {}):
    toolchain = ctx.toolchains[_TOOLCHAIN].flutter
    launcher = ctx.actions.declare_file(ctx.label.name + ".sh")
    ctx.actions.expand_template(
        template = ctx.file._template,
        output = launcher,
        substitutions = {
            "{{MODE}}": mode,
            "{{TOOLS_DIR}}": tools_dir,
        },
        is_executable = True,
    )
    symlinks = {
        tools_dir + "/sdk_version.json": toolchain.sdk_version,
        tools_dir + "/dart": toolchain.dart,
        tools_dir + "/flutter_tools.snapshot": toolchain.tools_snapshot,
        tools_dir + "/flutter_tools_package_config.json": toolchain.tools_package_config,
        tools_dir + "/sdk_layout.json": toolchain.sdk_layout,
        tools_dir + "/runtime_flutter_sdk.py": ctx.file._runtime_sdk,
    }
    symlinks.update({tools_dir + "/" + name: file for name, file in extra.items()})
    return DefaultInfo(
        executable = launcher,
        runfiles = ctx.runfiles(symlinks = symlinks),
    )

def _dev_tool_impl(ctx):
    return _launcher(ctx, ctx.attr.tool, "flutter_dev_tools")

def _pub_get_all_impl(ctx):
    return _launcher(ctx, "pub_get_all", "flutter_pub_get_all", {"roots.txt": ctx.file.roots})

_TEMPLATE = attr.label(
    default = Label("//flutter/private:flutter_launcher.sh.tmpl"),
    allow_single_file = True,
)
_RUNTIME_SDK = attr.label(
    default = Label("//flutter/private:runtime_flutter_sdk.py"),
    allow_single_file = True,
)

pub_get_all = rule(
    implementation = _pub_get_all_impl,
    attrs = {
        "roots": attr.label(allow_single_file = True, default = Label("@flutter_pub_roots//:roots.txt")),
        "_template": _TEMPLATE,
        "_runtime_sdk": _RUNTIME_SDK,
    },
    executable = True,
    toolchains = [_TOOLCHAIN],
)

dev_tool = rule(
    implementation = _dev_tool_impl,
    attrs = {
        "tool": attr.string(
            mandatory = True,
            values = ["dart", "flutter"],
        ),
        "_template": _TEMPLATE,
        "_runtime_sdk": _RUNTIME_SDK,
    },
    executable = True,
    toolchains = [_TOOLCHAIN],
)
