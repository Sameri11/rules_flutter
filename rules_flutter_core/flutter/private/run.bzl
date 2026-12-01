"""Deployment metadata and a runnable Flutter application."""

FlutterDeployInfo = provider(fields = ["artifact", "cache_dirs", "cache_stamps"])

def _deployable_impl(ctx):
    artifacts = [f for f in ctx.files.app if f.extension == ctx.attr.extension and (not ctx.attr.match_target_name or f.basename == ctx.attr.app.label.name + "." + ctx.attr.extension)]
    if len(artifacts) != 1:
        fail("expected one deployment artifact with extension %s, got %s" % (ctx.attr.extension, artifacts))
    return [FlutterDeployInfo(
        artifact = artifacts[0],
        cache_dirs = ctx.attr.cache_dirs,
        cache_stamps = ctx.attr.cache_stamps,
    )]

flutter_deployable = rule(
    implementation = _deployable_impl,
    attrs = {
        "app": attr.label(mandatory = True, allow_files = True),
        "extension": attr.string(mandatory = True),
        "match_target_name": attr.bool(),
        "cache_dirs": attr.string_list(),
        "cache_stamps": attr.string_dict(),
    },
)

def _run_impl(ctx):
    app = ctx.attr.app[0] if type(ctx.attr.app) == "list" else ctx.attr.app
    info = app[FlutterDeployInfo]
    sdk = ctx.toolchains["//flutter/private:flutter_toolchain_type"].flutter
    launcher = ctx.actions.declare_file(ctx.label.name + ".sh")
    manifest = ctx.actions.declare_file(ctx.label.name + ".json")
    ctx.actions.write(manifest, json.encode({
        "cache_dirs": info.cache_dirs,
        "cache_stamps": info.cache_stamps,
        "artifact": info.artifact.basename,
        "source_dir": ctx.attr.source_dir,
    }))
    ctx.actions.write(launcher, """#!/usr/bin/env bash
set -euo pipefail
r="${RUNFILES_DIR:-$0.runfiles}/_main/flutter_run"
exec python3 "$r/runner.py" "$r/manifest.json" "$r/sdk_version.json" "$r/dart" "$r/snapshot" "$r/package_config.json" "$r" "$@"
""", is_executable = True)
    return [DefaultInfo(executable = launcher, runfiles = ctx.runfiles(symlinks = {
        "flutter_run/runner.py": ctx.file._runner,
        "flutter_run/manifest.json": manifest,
        "flutter_run/sdk_version.json": sdk.sdk_version,
        "flutter_run/dart": sdk.dart,
        "flutter_run/snapshot": sdk.tools_snapshot,
        "flutter_run/package_config.json": sdk.tools_package_config,
        "flutter_run/" + info.artifact.basename: info.artifact,
    }))]

flutter_run = rule(
    implementation = _run_impl,
    attrs = {
        "app": attr.label(mandatory = True, providers = [FlutterDeployInfo]),
        "source_dir": attr.string(mandatory = True),
        "_runner": attr.label(default = Label("//flutter/private:run.py"), allow_single_file = True),
    },
    executable = True,
    toolchains = ["//flutter/private:flutter_toolchain_type"],
)

def _debug_transition_impl(_settings, _attr):
    return {str(Label("//flutter:mode")): "debug"}

_debug_transition = transition(
    implementation = _debug_transition_impl,
    inputs = [],
    outputs = [str(Label("//flutter:mode"))],
)

flutter_debug_run = rule(
    implementation = _run_impl,
    attrs = {
        "app": attr.label(mandatory = True, providers = [FlutterDeployInfo], cfg = _debug_transition),
        "source_dir": attr.string(mandatory = True),
        "_runner": attr.label(default = Label("//flutter/private:run.py"), allow_single_file = True),
        "_allowlist_function_transition": attr.label(default = "@bazel_tools//tools/allowlists/function_transition_allowlist"),
    },
    executable = True,
    toolchains = ["//flutter/private:flutter_toolchain_type"],
)

def flutter_run_platform(name, app, platform, extension, source_dir, match_target_name = False, **kwargs):
    flutter_deployable(
        name = name + "_deployable",
        app = app,
        extension = extension,
        match_target_name = match_target_name,
        cache_dirs = platform.cache_dirs,
        cache_stamps = platform.cache_stamps,
        tags = ["manual"],
    )
    flutter_run(name = name, app = ":" + name + "_deployable", source_dir = source_dir, **kwargs)
