"""Hand-written fake-platform implementation of core's native outputs contract."""

load("@rules_flutter_core//flutter:defs.bzl", "FlutterHookOutputsInfo")

def _fake_hook_outputs_impl(ctx):
    manifest = ctx.file.manifest
    return [
        DefaultInfo(files = depset([manifest])),
        FlutterHookOutputsInfo(
            target_os = "fake",
            manifest = manifest,
            link_inputs = depset([]),
            link_outputs = {},
            link_toolchain = None,
        ),
    ]

fake_hook_outputs = rule(
    implementation = _fake_hook_outputs_impl,
    attrs = {
        "manifest": attr.label(allow_single_file = True, mandatory = True),
    },
)
