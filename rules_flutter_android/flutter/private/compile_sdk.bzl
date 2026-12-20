"""Per-library Android SDK selection."""

load("@rules_android//providers:providers.bzl", "AndroidCcLinkParamsInfo", "AndroidIdeInfo", "AndroidIdlInfo", "AndroidLibraryAarInfo", "AndroidLibraryResourceClassJarProvider", "AndroidLintRulesInfo", "AndroidNativeLibsInfo", "BaselineProfileProvider", "DataBindingV2Info", "StarlarkAndroidResourcesInfo")
load("@rules_android//rules:rules.bzl", "android_library")
load("@rules_java//java/common:java_info.bzl", "JavaInfo")
load("@rules_java//java/common:proguard_spec_info.bzl", "ProguardSpecInfo")
load("@rules_kotlin//kotlin:android.bzl", "kt_android_library")

_SDK = str(Label("@androidsdk//:api_level"))
_ORIGINAL = str(Label("//flutter:compile_sdk_original"))

def _select_impl(settings, attr):
    current = settings[_SDK]
    return {
        _SDK: attr.compile_sdk,
        _ORIGINAL: settings[_ORIGINAL] or (current if attr.compile_sdk != current else ""),
    }

_select = transition(implementation = _select_impl, inputs = [_SDK, _ORIGINAL], outputs = [_SDK, _ORIGINAL])

def _reset_impl(settings, _attr):
    return {_SDK: settings[_ORIGINAL] or settings[_SDK], _ORIGINAL: ""}

_reset = transition(implementation = _reset_impl, inputs = [_SDK, _ORIGINAL], outputs = [_SDK, _ORIGINAL])

def _forward_impl(ctx):
    target = ctx.attr.deps[0]
    return [target[p] for p in [DefaultInfo, OutputGroupInfo, JavaInfo, ProguardSpecInfo, AndroidCcLinkParamsInfo, AndroidIdeInfo, AndroidIdlInfo, AndroidLibraryAarInfo, AndroidLibraryResourceClassJarProvider, AndroidLintRulesInfo, AndroidNativeLibsInfo, BaselineProfileProvider, DataBindingV2Info, StarlarkAndroidResourcesInfo] if p in target]

_sdk_library = rule(
    implementation = _forward_impl,
    provides = [JavaInfo],
    attrs = {
        # The dex aspect follows deps.
        "deps": attr.label(cfg = _select, mandatory = True),
        "compile_sdk": attr.string(mandatory = True),
        "_allowlist_function_transition": attr.label(default = "@bazel_tools//tools/allowlists/function_transition_allowlist"),
    },
)

_reset_dep = rule(
    implementation = _forward_impl,
    provides = [JavaInfo],
    attrs = {
        # The dex aspect follows deps.
        "deps": attr.label(cfg = _reset, mandatory = True),
        "_allowlist_function_transition": attr.label(default = "@bazel_tools//tools/allowlists/function_transition_allowlist"),
    },
)

def flutter_android_compile_sdk_library(name, compile_sdk, library_rule, deps, **library_kwargs):
    """Declares an Android library compiled against an installed SDK level.

    Dependencies retain the build's SDK configuration. For Kotlin libraries,
    `module_name` defaults to the name the unwrapped target would use.

    Args:
      name: Public target name.
      compile_sdk: Installed Android SDK level.
      library_rule: Android library rule to invoke.
      deps: Dependencies, optionally selected by configuration.
      **library_kwargs: Additional arguments to the library rule.
    """
    aggregate = name + "_compile_sdk_deps"
    reset = name + "_compile_sdk_reset"
    common = {key: library_kwargs[key] for key in ["testonly", "tags", "compatible_with", "target_compatible_with"] if key in library_kwargs}

    # A single exports boundary accepts configurable dependency lists.
    android_library(name = aggregate, exports = deps, visibility = ["//visibility:private"], **common)
    _reset_dep(name = reset, deps = ":" + aggregate, visibility = ["//visibility:private"], **common)
    inner = name + "_compile_sdk_library"
    visibility = library_kwargs.pop("visibility", None)
    if library_rule == kt_android_library and not library_kwargs.get("module_name"):
        package = native.package_name().lstrip("/").replace("/", "_")
        target = name.replace("/", "_")
        library_kwargs["module_name"] = package + "-" + target if package else target
    library_rule(name = inner, deps = [":" + reset], visibility = ["//visibility:private"], **library_kwargs)
    _sdk_library(name = name, compile_sdk = compile_sdk, deps = ":" + inner, visibility = visibility, **common)
