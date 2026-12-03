"""Deployment metadata and a runnable Flutter application."""

load("@bazel_skylib//rules:common_settings.bzl", "BuildSettingInfo")

visibility(["//flutter"])

FlutterDeployInfo = provider(
    doc = "A prebuilt application that Flutter can run.",
    fields = ["artifact"],
)

def _run_impl(ctx):
    info = ctx.attr.app[FlutterDeployInfo]
    mode = ctx.attr._mode[BuildSettingInfo].value
    sdk = ctx.toolchains["//flutter/private:flutter_toolchain_type"].flutter
    launcher = ctx.actions.declare_file(ctx.label.name + ".sh")
    source_dir = (ctx.attr.source_dir or ctx.label.package).replace("'", "'\\''")
    ctx.actions.expand_template(
        template = ctx.file._template,
        output = launcher,
        substitutions = {
            "{{MODE}}": "run",
            "{{TOOLS_DIR}}": "flutter_run",
            "{{SOURCE_DIR}}": source_dir,
            "{{RUN_MODE}}": mode,
            "{{ARTIFACT}}": info.artifact.basename,
        },
        is_executable = True,
    )
    return [DefaultInfo(executable = launcher, runfiles = ctx.runfiles(symlinks = {
        "flutter_run/sdk_version.json": sdk.sdk_version,
        "flutter_run/dart": sdk.dart,
        "flutter_run/flutter_tools.snapshot": sdk.tools_snapshot,
        "flutter_run/flutter_tools_package_config.json": sdk.tools_package_config,
        "flutter_run/" + info.artifact.basename: info.artifact,
    }))]

flutter_run = rule(
    implementation = _run_impl,
    attrs = {
        "app": attr.label(mandatory = True, providers = [FlutterDeployInfo]),
        "_mode": attr.label(default = Label("//flutter:mode"), providers = [BuildSettingInfo]),
        "_template": attr.label(default = Label("//flutter/private:flutter_launcher.sh.tmpl"), allow_single_file = True),
        "source_dir": attr.string(),
    },
    executable = True,
    toolchains = ["//flutter/private:flutter_toolchain_type"],
)
