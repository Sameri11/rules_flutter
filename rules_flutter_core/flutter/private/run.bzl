"""Deployment metadata and a runnable Flutter application."""

load("@bazel_skylib//rules:common_settings.bzl", "BuildSettingInfo")

FlutterDeployInfo = provider(
    doc = "A prebuilt application that Flutter can run.",
    fields = ["artifact"],
)

def _run_impl(ctx):
    info = ctx.attr.app[FlutterDeployInfo]
    mode = ctx.attr._mode[BuildSettingInfo].value
    if mode not in ["debug", "release"]:
        fail("flutter_run supports only debug and release modes, got {}".format(mode))
    sdk = ctx.toolchains["//flutter/private:flutter_toolchain_type"].flutter
    launcher = ctx.actions.declare_file(ctx.label.name + ".sh")
    source_dir = (ctx.attr.source_dir or ctx.label.package).replace("'", "'\\''")
    ctx.actions.write(launcher, """#!/usr/bin/env bash
set -euo pipefail
r="${RUNFILES_DIR:-$0.runfiles}/_main/flutter_run"
sdk="$(python3 -c 'import os,sys; print(os.path.realpath(sys.argv[1]))' "$r/sdk_version.json")"
export FLUTTER_ROOT="$(dirname "$(dirname "$(dirname "$sdk")")")"
export FLUTTER_ALREADY_LOCKED=true
if [[ -w "$FLUTTER_ROOT/bin/cache" ]]; then
  echo "WARNING: Flutter SDK cache is writable; downloads are unpinned and may cause repository refetches or race builds." >&2
fi
cd "${BUILD_WORKSPACE_DIRECTORY:?}"/'%s'
python3 -c 'import json, pathlib, re, sys
p = pathlib.Path(".")
try:
    name = re.search(r"(?m)^name:\\s*[\\x27\\x22]?([^\\s\\x27\\x22#]+)", (p / "pubspec.yaml").read_text()).group(1)
    config = json.loads((p / ".dart_tool/package_config.json").read_text())
    assert any(item.get("name") == name for item in config["packages"])
except (OSError, ValueError, KeyError, AttributeError, AssertionError):
    print("Package configuration is missing or does not include the app. Run: bazel run @rules_flutter_core//flutter -- pub get", file=sys.stderr)
    sys.exit(1)'
for arg in "$@"; do
  if [[ "$arg" == "-v" || "$arg" == "--verbose" ]]; then
    printf 'Flutter run: cwd=%%s mode=--%s --use-application-binary=%%s\\n' "$PWD" "$r/%s" >&2
    break
  fi
done
exec "$r/dart" --packages="$r/package_config.json" "$r/snapshot" --no-version-check run --%s --no-pub --use-application-binary="$r/%s" "$@"
""" % (source_dir, mode, info.artifact.basename, mode, info.artifact.basename), is_executable = True)
    return [DefaultInfo(executable = launcher, runfiles = ctx.runfiles(symlinks = {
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
        "_mode": attr.label(default = Label("//flutter:mode"), providers = [BuildSettingInfo]),
        "source_dir": attr.string(),
    },
    executable = True,
    toolchains = ["//flutter/private:flutter_toolchain_type"],
)
