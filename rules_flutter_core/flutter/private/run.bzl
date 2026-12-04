"""Deployment metadata and a runnable Flutter application."""

load("@bazel_skylib//rules:common_settings.bzl", "BuildSettingInfo")

visibility(["//flutter"])

FlutterDeployInfo = provider(
    doc = "A prebuilt application that Flutter can run.",
    fields = ["artifact", "reinstall_fingerprint"],
)

def _foreground_impl(ctx):
    sdk = ctx.toolchains["//flutter/private:flutter_toolchain_type"].flutter
    helper = ctx.actions.declare_file(ctx.label.name + ".dill")
    ctx.actions.run(
        executable = sdk.dartaotruntime,
        inputs = depset([ctx.file._foreground_source, sdk.frontend_server, sdk.vm_platform_strong], transitive = [sdk.dart_sdk_files]),
        outputs = [helper],
        arguments = [
            sdk.frontend_server.path,
            "--target=vm",
            "--sdk-root=" + sdk.dart.dirname + "/dart-sdk/",
            "--platform=../vm_platform_strong.dill",
            "--filesystem-root=.",
            "--filesystem-scheme=org-dartlang-root",
            "--no-print-incremental-dependencies",
            "--output-dill=" + helper.path,
            "org-dartlang-root:///" + ctx.file._foreground_source.path,
        ],
        mnemonic = "FlutterRunForeground",
    )
    return [DefaultInfo(files = depset([helper]))]

run_foreground_kernel = rule(
    implementation = _foreground_impl,
    attrs = {
        "_foreground_source": attr.label(default = Label("//flutter/private:run_foreground.dart"), allow_single_file = True),
    },
    toolchains = ["//flutter/private:flutter_toolchain_type"],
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
        "flutter_run/foreground.dill": ctx.file._foreground,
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
        "_foreground": attr.label(default = Label("//flutter/private:run_foreground"), allow_single_file = True),
        "_template": attr.label(default = Label("//flutter/private:flutter_launcher.sh.tmpl"), allow_single_file = True),
        "source_dir": attr.string(),
    },
    executable = True,
    toolchains = ["//flutter/private:flutter_toolchain_type"],
)

def flutter_run(name, tags = [], **kwargs):
    """Runs a Flutter application with ibazel change notifications enabled."""
    flutter_run_rule(name = name, tags = (tags or []) + ["ibazel_notify_changes"], **kwargs)
