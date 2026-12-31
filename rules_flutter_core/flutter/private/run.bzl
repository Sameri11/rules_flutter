"""Deployment metadata and a runnable Flutter application."""

load("@bazel_skylib//lib:shell.bzl", "shell")
load("@bazel_skylib//rules:common_settings.bzl", "BuildSettingInfo")
load(":rules.bzl", "execroot_path")

visibility(["//flutter"])

FlutterDeployInfo = provider(
    doc = """Describes a prebuilt application for Flutter launchers.

    `artifact` is the built application. A core `run_sources` value is required
    and must be non-None for `flutter_run`; `reinstall_fingerprint` is optional.
    """,
    fields = {
        "artifact": "The built application file that the launcher installs.",
        "reinstall_fingerprint": "Optional file. Under ibazel, the launcher watches it for native changes and asks for a restart to reinstall when it changes.",
        "run_sources": "FlutterRunSourcesInfo for the app's Dart sources. None here makes flutter_run fail.",
    },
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
    sources = getattr(info, "run_sources", None)
    if sources == None:
        fail("{} does not provide core run information; use the platform's <app>_deployable target with its core".format(ctx.attr.app.label))
    generated = []
    generated_files = {}
    prefix = sources.package + "/" if sources.package else ""
    for i, f in enumerate(sources.generated):
        path = f.short_path
        if path.startswith("../"):
            path = "/".join(path.split("/")[2:])
        if not path.startswith(prefix):
            fail("generated source {} is outside package {}".format(path, sources.package))
        key = "generated/{}".format(i)
        generated.append([path[len(prefix):], key])
        generated_files["flutter_run/" + key] = f
    dart_args = ["-t", sources.entrypoint] + ["--dart-define={}={}".format(k, v) for k, v in sorted(sources.dart_defines.items())]
    fingerprint = getattr(info, "reinstall_fingerprint", None)
    ctx.actions.expand_template(
        template = ctx.file._template,
        output = launcher,
        substitutions = {
            "{{MODE}}": "run",
            "{{TOOLS_DIR}}": "flutter_run",
            "{{SOURCE_DEPTH}}": str(len(sources.package.split("/")) if sources.package else 0),
            "{{RUN_MODE}}": mode,
            "{{ARTIFACT}}": info.artifact.basename,
            "{{FINGERPRINT}}": "reinstall_fingerprint" if fingerprint else "",
            "{{OVERLAY_ARGS}}": shell.quote(json.encode(generated)),
            "{{TARGET_NAME}}": shell.quote(ctx.label.name),
            "{{RUN_PACKAGE}}": shell.quote(ctx.label.package),
            "{{SOURCE_PATH}}": shell.quote(execroot_path(sources.pubspec).rpartition("/")[0]),
            "{{DART_ARGS}}": " ".join([shell.quote(arg) for arg in dart_args]),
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
        "flutter_run/run_overlay.py": ctx.file._overlay,
        "flutter_run/pubspec.yaml": sources.pubspec,
    }
    files.update(generated_files)
    if fingerprint:
        files["flutter_run/reinstall_fingerprint"] = fingerprint
    return [DefaultInfo(executable = launcher, runfiles = ctx.runfiles(symlinks = files))]

flutter_run_rule = rule(
    implementation = _run_impl,
    doc = "Launcher that runs a prebuilt app with the Flutter tools. Use flutter_run unless you need the rule itself.",
    attrs = {
        "app": attr.label(
            mandatory = True,
            providers = [FlutterDeployInfo],
            doc = "The target providing FlutterDeployInfo, with non-None run_sources. A platform's deployable target supplies it.",
        ),
        "_mode": attr.label(default = Label("//flutter:mode"), providers = [BuildSettingInfo]),
        "_foreground": attr.label(default = Label("//flutter/private:run_foreground"), allow_single_file = True),
        "_template": attr.label(default = Label("//flutter/private:flutter_launcher.sh.tmpl"), allow_single_file = True),
        "_overlay": attr.label(default = Label("//flutter/private:run_overlay.py"), allow_single_file = True),
    },
    executable = True,
    toolchains = ["//flutter/private:flutter_toolchain_type"],
)

def flutter_run(name, tags = [], *, app, **kwargs):
    """Runs the app from a platform deployable target with ibazel change notifications enabled.

    The launcher is experimental. Build and test rules do not depend on it.

    Before the first launch, run `bazel run @rules_flutter_core//flutter -- pub get` in the package that holds pubspec.yaml; the launcher fails without its package configuration.

    `app` must provide `FlutterDeployInfo` with a prebuilt `artifact` and non-None
    core `run_sources` (`FlutterRunSourcesInfo`). The platform deployable must
    combine its platform rules with the core app. `reinstall_fingerprint` is
    optional and enables reinstall detection when provided.

    Args:
      name: the launcher's target name.
      tags: extra tags for the launcher. `ibazel_notify_changes` is always added.
      app: the platform deployable target to run, as described above.
      **kwargs: forwarded to the launcher rule, which accepts common rule
        attributes such as `visibility` and `testonly`.
    """
    flutter_run_rule(name = name, tags = (tags or []) + ["ibazel_notify_changes"], app = app, **kwargs)
