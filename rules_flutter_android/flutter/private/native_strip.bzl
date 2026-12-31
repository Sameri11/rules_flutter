"""ABI-pinned raw native library stripping for consumer packaging."""

load("@rules_cc//cc:find_cc_toolchain.bzl", "find_cpp_toolchain", "use_cc_toolchain")
load("//flutter:abis.bzl", "ABI_PLATFORM_ATTRS")
load(":abis.bzl", "bazel_platform", "check_abis", "check_platform_abi")

visibility("public")

def _platform_impl(_settings, attr):
    return {"//command_line_option:platforms": [attr.platform]}

_platform = transition(
    implementation = _platform_impl,
    inputs = [],
    outputs = ["//command_line_option:platforms"],
)

def _native_files_impl(ctx):
    abi = check_platform_abi(ctx)
    toolchain = find_cpp_toolchain(ctx)
    outputs = {}
    for target in ctx.attr.src:
        for src in target[DefaultInfo].files.to_list():
            if not src.basename.endswith(".so"):
                continue
            if src.basename in outputs:
                fail("{}: duplicate native library {}".format(ctx.label, src.basename))
            out = ctx.actions.declare_file("{}/lib/{}/{}".format(ctx.label.name, abi, src.basename))
            ctx.actions.run(
                executable = toolchain.strip_executable,
                arguments = ["--strip-unneeded", "-o", out.path, src.path],
                inputs = [src],
                tools = toolchain.all_files,
                outputs = [out],
                mnemonic = "AndroidNativeLibStrip",
                progress_message = "Stripping {} for %{{label}}".format(src.basename),
            )
            outputs[src.basename] = out
    if not outputs:
        fail("{}: sources produced no .so files".format(ctx.label))
    return [DefaultInfo(files = depset(outputs.values()))]

_android_native_files = rule(
    implementation = _native_files_impl,
    cfg = _platform,
    attrs = dict(
        ABI_PLATFORM_ATTRS,
        src = attr.label_list(mandatory = True),
        abi = attr.string(mandatory = True),
        platform = attr.string(mandatory = True),
    ),
    toolchains = use_cc_toolchain(),
)

def android_native_files(name, src, abi, **kwargs):
    """Strips the shared libraries of `src` for one Android ABI.

    Each `.so` file in the default outputs of `src` is stripped with the toolchain's
    strip tool, and the stripped libraries become this target's default outputs. The
    rule runs in the Android configuration for `abi`. At least one `.so` is required.

    Args:
      name: The target name.
      src: Labels whose default outputs include the `.so` files to strip. Other files
        are ignored. The `.so` basenames must be unique.
      abi: The ABI name, one of the ABIS keys.
      **kwargs: Common rule attributes, such as `tags` and `visibility`.
    """
    check_abis([abi], "android_native_files " + name)
    _android_native_files(
        name = name,
        src = src,
        abi = abi,
        platform = str(bazel_platform(abi)),
        **kwargs
    )
