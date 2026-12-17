"""Native contribution for the link fixture."""

load("@rules_flutter_android//flutter:defs.bzl", "flutter_native_contribution")

_ARCHIVE = Label("//fixtures/link_fixture:archive")
_ABI_PLATFORMS = {
    "arm64-v8a": Label("@rules_android//:arm64-v8a"),
    "armeabi-v7a": Label("@rules_android//:armeabi-v7a"),
    "x86_64": Label("@rules_android//:x86_64"),
}

def _platform_transition_impl(_settings, attr):
    return {"//command_line_option:platforms": [str(attr.platform)]}

_platform_transition = transition(
    implementation = _platform_transition_impl,
    inputs = [],
    outputs = ["//command_line_option:platforms"],
)

def _archive_for_platform_impl(ctx):
    return [DefaultInfo(files = ctx.attr.src[DefaultInfo].files)]

_archive_for_platform = rule(
    implementation = _archive_for_platform_impl,
    cfg = _platform_transition,
    attrs = {
        "platform": attr.label(mandatory = True),
        "src": attr.label(mandatory = True),
    },
)

def link_fixture_recipe(name, info):
    """Creates the fixture's native contribution.

    Args:
        name: Contribution target prefix.
        info: Package metadata.
    """
    link_inputs = {}
    libraries = {}
    for abi in info.abis:
        target = name + "_archive_" + abi.replace("-", "_")
        _archive_for_platform(
            name = target,
            platform = _ABI_PLATFORMS[abi],
            src = _ARCHIVE,
        )
        link_inputs[abi] = ":" + target
        library = name + "_library_" + abi.replace("-", "_")
        _archive_for_platform(
            name = library,
            platform = _ABI_PLATFORMS[abi],
            src = Label("//fixtures/link_fixture:liblink_fixture.so"),
        )
        libraries[abi] = ":" + library
    flutter_native_contribution(
        name = name + "_flutter_native",
        code_assets = {"package:link_fixture/link_fixture.dart": "liblink_fixture.so"},
        link_inputs = link_inputs,
        libraries = libraries,
        package_version = "1.0.0+1",
        platform = "android",
    )
