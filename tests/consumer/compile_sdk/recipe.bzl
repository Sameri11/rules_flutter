"""A hand-written Android plugin library with its own compile SDK."""

load("@rules_flutter_android//flutter:defs.bzl", "flutter_android_compile_sdk_library", "flutter_native_contribution")
load("@rules_kotlin//kotlin:android.bzl", "kt_android_library")

def sdk_recipe(name, info):
    flutter_android_compile_sdk_library(
        name = name,
        compile_sdk = "36",
        library_rule = kt_android_library,
        srcs = info.android_srcs,
        manifest = info.android_manifest,
        resource_files = info.resource_files,
        custom_package = info.namespace,
        exports_manifest = 1,
        deps = [info.embedding] + info.plugin_deps + info.coordinates + select({
            "@rules_flutter_core//flutter:mode_debug": [],
            "//conditions:default": [],
        }),
    )
    flutter_native_contribution(name = name + "_flutter_native", libraries = {}, empty = True)
