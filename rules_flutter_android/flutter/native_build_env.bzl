"""The Android SDK as a native build environment.

flutter_core runs an app's native build hooks through `flutter build`. Those
hooks find the SDK through ANDROID_HOME, so this rule exports it for the action
that runs them.
"""

load("@rules_flutter_core//flutter:composition.bzl", "FlutterNativeBuildEnvInfo")
load("//flutter/private:abis.bzl", "MIN_SDK")

def _native_build_env_impl(ctx):
    sdk = ctx.file._android_sdk
    exports = """export ANDROID_HOME="$(python3 -c 'import os, sys; print(os.path.dirname(os.path.dirname(os.path.realpath(sys.argv[1]))))' "$EXECROOT/{android_sdk}")"
export ANDROID_SDK_ROOT="$ANDROID_HOME"
""".format(android_sdk = sdk.path)
    tools = ctx.files.hook_tools
    sysroot = ctx.attr.hook_sysroot[DefaultInfo].files
    by_name = {file.basename: file for file in tools}
    return [FlutterNativeBuildEnvInfo(
        exports = exports,
        files = depset([sdk] + tools, transitive = [sysroot]),
        compiler = by_name["clang"],
        linker = by_name["ld.lld"],
        archiver = by_name["llvm-ar"],
        target_ndk_api = MIN_SDK,
    )]

native_build_env = rule(
    implementation = _native_build_env_impl,
    doc = "Exports the Android SDK location to a native build hook.",
    attrs = {
        "hook_tools": attr.label_list(
            default = [
                Label("@androidndk//toolchains/llvm/prebuilt/darwin-x86_64:bin/clang"),
                Label("@androidndk//toolchains/llvm/prebuilt/darwin-x86_64:bin/ld.lld"),
                Label("@androidndk//toolchains/llvm/prebuilt/darwin-x86_64:bin/llvm-ar"),
            ],
            allow_files = True,
            cfg = "exec",
        ),
        "hook_sysroot": attr.label(
            default = Label("@androidndk//toolchains/llvm/prebuilt/darwin-x86_64/sysroot:all_files"),
            cfg = "exec",
        ),
        "_android_sdk": attr.label(
            default = "//flutter/private:_android_sdk_marker",
            allow_single_file = True,
            cfg = "exec",
        ),
    },
)
