"""Hand-written fake-platform implementation of core's native outputs contract."""

load("@rules_flutter_core//flutter:composition.bzl", "FlutterHookOutputsInfo")

def _fake_hook_outputs_impl(ctx):
    manifest = ctx.file.manifest
    return [
        DefaultInfo(files = depset([manifest])),
        FlutterHookOutputsInfo(
            target_os = "fake",
            manifest = manifest,
            supplied_packages = ["hook_package"],
            link_inputs = depset(ctx.files.link_inputs),
            link_outputs = {},
            link_toolchain = None,
        ),
    ]

fake_hook_outputs = rule(
    implementation = _fake_hook_outputs_impl,
    attrs = {
        "link_inputs": attr.label_list(allow_files = True),
        "manifest": attr.label(allow_single_file = True, mandatory = True),
    },
)
