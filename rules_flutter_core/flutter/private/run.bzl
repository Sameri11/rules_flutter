"""Deployment metadata and a runnable Flutter application."""

load("@bazel_skylib//rules:common_settings.bzl", "BuildSettingInfo")

visibility(["//flutter"])

FlutterDeployInfo = provider(
    doc = "A prebuilt application that Flutter can run.",
    fields = ["artifact", "reinstall_fingerprint"],
)

def _run_impl(ctx):
    info = ctx.attr.app[FlutterDeployInfo]
    mode = ctx.attr._mode[BuildSettingInfo].value
    sdk = ctx.toolchains["//flutter/private:flutter_toolchain_type"].flutter
    launcher = ctx.actions.declare_file(ctx.label.name + ".sh")
    source_dir = (ctx.attr.source_dir or ctx.label.package).replace("'", "'\\''")
    fingerprint = getattr(info, "reinstall_fingerprint", None)
    ctx.actions.expand_template(
        template = ctx.file._template,
        output = launcher,
        substitutions = {
            "{{MODE}}": "run",
            "{{TOOLS_DIR}}": "flutter_run",
            "{{SOURCE_DIR}}": source_dir,
            "{{RUN_MODE}}": mode,
            "{{ARTIFACT}}": info.artifact.basename,
            "{{FINGERPRINT}}": "reinstall_fingerprint" if fingerprint else "",
        },
        is_executable = True,
    )
    files = {
        "flutter_run/sdk_version.json": sdk.sdk_version,
        "flutter_run/dart": sdk.dart,
        "flutter_run/flutter_tools.snapshot": sdk.tools_snapshot,
        "flutter_run/flutter_tools_package_config.json": sdk.tools_package_config,
        "flutter_run/" + info.artifact.basename: info.artifact,
    }
    if fingerprint:
        files["flutter_run/reinstall_fingerprint"] = fingerprint
    return [DefaultInfo(executable = launcher, runfiles = ctx.runfiles(symlinks = files))]

flutter_run_rule = rule(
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

def flutter_run(name, tags = [], **kwargs):
    """Runs a Flutter application with ibazel notification enabled."""
    flutter_run_rule(name = name, tags = tags + ["ibazel_notify_changes"], **kwargs)
