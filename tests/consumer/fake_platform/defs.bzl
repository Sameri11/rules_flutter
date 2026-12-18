"""Public descriptor for the second consumer-test platform."""

load("@rules_flutter_core//flutter:defs.bzl", "FlutterRunSourcesInfo", "flutter_platform")

def _fake_files_transition_impl(_settings, _attr):
    return {"//command_line_option:platforms": [Label("//fake_platform:fake_target")]}

_fake_files_transition = transition(
    implementation = _fake_files_transition_impl,
    inputs = [],
    outputs = ["//command_line_option:platforms"],
)

def _fake_neutral_files_impl(ctx):
    (src,) = ctx.files.src
    if src.is_directory:
        out = ctx.actions.declare_directory(ctx.label.name + "/files")
        command = 'cp -RL "$1"/. "$2"/'
        if ctx.label.name.endswith("_assets_neutral_fake"):
            command += ' && touch "$2/FAKE_PLATFORM_MARKER"'
        ctx.actions.run_shell(
            inputs = [src],
            outputs = [out],
            arguments = [src.path, out.path],
            command = command,
        )
    else:
        out = ctx.actions.declare_file(ctx.label.name + "/" + src.basename)
        ctx.actions.run_shell(
            inputs = [src],
            outputs = [out],
            arguments = [src.path, out.path],
            command = 'cp "$1" "$2"',
        )
    result = [DefaultInfo(files = depset([out]))]
    (target,) = ctx.attr.src
    if not ctx.attr.drop_run_sources and FlutterRunSourcesInfo in target:
        result.append(target[FlutterRunSourcesInfo])
    if OutputGroupInfo in target and hasattr(target[OutputGroupInfo], "native_link_outputs"):
        result.append(OutputGroupInfo(native_link_outputs = target[OutputGroupInfo].native_link_outputs))
    return result

_fake_neutral_files = rule(
    implementation = _fake_neutral_files_impl,
    attrs = {
        "src": attr.label(mandatory = True, allow_files = True, cfg = _fake_files_transition),
        "drop_run_sources": attr.bool(default = False),
    },
)

_fake_files_without_run_sources = rule(
    implementation = _fake_neutral_files_impl,
    attrs = {
        "src": attr.label(mandatory = True, allow_files = True, cfg = _fake_files_transition),
        "drop_run_sources": attr.bool(default = True),
    },
)

FLUTTER_FAKE = flutter_platform(
    name = "fake",
    target_platforms = [Label("//fake_platform:fake_target")],
    constraint = Label("//fake_platform:fake_os_value"),
    neutral_files_rule = _fake_neutral_files,
    shader_targets = [Label("@rules_flutter_core//flutter:ink_sparkle_frag")],
    shader_compiler_args = ["--runtime-stage-vulkan"],
)

FLUTTER_FAKE_WITHOUT_RUN = flutter_platform(
    name = "fake",
    target_platforms = [Label("//fake_platform:fake_target")],
    constraint = Label("//fake_platform:fake_os_value"),
    neutral_files_rule = _fake_files_without_run_sources,
)
