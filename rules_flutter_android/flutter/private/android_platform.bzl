"""Android platform descriptor and slice rule used by the app API."""

load("@rules_flutter_core//flutter:defs.bzl", "flutter_platform", "flutter_target_slices_rule", "platform_neutral_files_rule")
load("//flutter:abis.bzl", "ABIS")
load("//flutter/private:abis.bzl", "bazel_platform")
load("//flutter/private:android.bzl", "android_neutral_transition")

# Clear outer split settings so each descriptor applies exactly its own target slice.
# rules_android's bytecode_transformer option is not an output: a consumer that
# sets it gets a second kernel and bundle configuration instead of sharing the
# split's host-neutral configuration.
_ANDROID_SLICE_OUTPUTS = [
    "//command_line_option:Android configuration distinguisher",
    "//command_line_option:android_compiler",
    "//command_line_option:android_platforms",
    "//command_line_option:compiler",
    "//command_line_option:dynamic_mode",
    "//command_line_option:platforms",
]

def _android_slice_transition_impl(_settings, attr):
    return {
        str(platform): {
            "//command_line_option:Android configuration distinguisher": "main",
            "//command_line_option:android_compiler": None,
            "//command_line_option:android_platforms": [],
            "//command_line_option:compiler": None,
            "//command_line_option:dynamic_mode": "default",
            "//command_line_option:platforms": [str(platform)],
        }
        for platform in attr.target_platforms
    }

_android_slice_transition = transition(
    implementation = _android_slice_transition_impl,
    inputs = [],
    outputs = _ANDROID_SLICE_OUTPUTS,
)

# One configuration keeps shared files from being rebuilt for each outer Android split.
_android_neutral_files = platform_neutral_files_rule(android_neutral_transition)
_android_target_slices = flutter_target_slices_rule(_android_slice_transition)

FLUTTER_ANDROID = flutter_platform(
    name = "android",
    target_platforms = [bazel_platform(abi) for abi in ABIS],
    constraint = Label("@platforms//os:android"),
    slices_rule = _android_target_slices,
    neutral_files_rule = _android_neutral_files,
    shader_targets = [
        Label("@rules_flutter_core//flutter:ink_sparkle_frag"),
        Label("@rules_flutter_core//flutter:stretch_effect_frag"),
    ],
    shader_compiler_args = [
        "--sksl",
        "--runtime-stage-gles",
        "--runtime-stage-gles3",
        "--runtime-stage-vulkan",
    ],
)
