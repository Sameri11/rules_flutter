"""Experimental Android SDK configuration boundary."""

load("@rules_android//providers:providers.bzl", "AndroidCcLinkParamsInfo", "AndroidIdeInfo", "AndroidIdlInfo", "AndroidLibraryAarInfo", "AndroidLibraryResourceClassJarProvider", "AndroidLintRulesInfo", "AndroidNativeLibsInfo", "BaselineProfileProvider", "DataBindingV2Info", "StarlarkAndroidResourcesInfo")
load("@rules_java//java/common:java_info.bzl", "JavaInfo")
load("@rules_java//java/common:proguard_spec_info.bzl", "ProguardSpecInfo")

_SDK_FLAG = str(Label("@androidsdk//:api_level"))
_ORIGINAL_FLAG = str(Label("//flutter:compile_sdk_original"))

def _transition_impl(settings, attr):
    current = settings[_SDK_FLAG]
    selected = attr.api_level or current
    return {
        _SDK_FLAG: selected,
        _ORIGINAL_FLAG: settings[_ORIGINAL_FLAG] or (current if selected != current else ""),
    }

_sdk_transition = transition(
    implementation = _transition_impl,
    inputs = [_SDK_FLAG, _ORIGINAL_FLAG],
    outputs = [_SDK_FLAG, _ORIGINAL_FLAG],
)

def _reset_transition_impl(settings, attr):
    return {
        _SDK_FLAG: settings[_ORIGINAL_FLAG] or settings[_SDK_FLAG],
        _ORIGINAL_FLAG: "",
    }

_reset_transition = transition(
    implementation = _reset_transition_impl,
    inputs = [_SDK_FLAG, _ORIGINAL_FLAG],
    outputs = [_SDK_FLAG, _ORIGINAL_FLAG],
)

def _wrapper_impl(ctx):
    target = ctx.attr.deps[0]
    result = []
    for provider in [DefaultInfo, OutputGroupInfo, JavaInfo, ProguardSpecInfo, AndroidCcLinkParamsInfo, AndroidIdeInfo, AndroidIdlInfo, AndroidLibraryAarInfo, AndroidLibraryResourceClassJarProvider, AndroidLintRulesInfo, AndroidNativeLibsInfo, BaselineProfileProvider, DataBindingV2Info, StarlarkAndroidResourcesInfo]:
        if provider in target:
            result.append(target[provider])
    return result

compile_sdk_wrapper = rule(
    implementation = _wrapper_impl,
    provides = [JavaInfo],
    attrs = {
        "deps": attr.label(cfg = _sdk_transition, mandatory = True),
        "api_level": attr.string(),
        "_allowlist_function_transition": attr.label(default = "@bazel_tools//tools/allowlists/function_transition_allowlist"),
    },
)

compile_sdk_reset_wrapper = rule(
    implementation = _wrapper_impl,
    provides = [JavaInfo],
    attrs = {
        "deps": attr.label(cfg = _reset_transition, mandatory = True),
        "_allowlist_function_transition": attr.label(default = "@bazel_tools//tools/allowlists/function_transition_allowlist"),
    },
)
