"""Experimental Android SDK configuration boundary."""

load("@rules_android//providers:providers.bzl", "AndroidCcLinkParamsInfo", "AndroidIdeInfo", "AndroidIdlInfo", "AndroidLibraryAarInfo", "AndroidLibraryResourceClassJarProvider", "AndroidLintRulesInfo", "AndroidNativeLibsInfo", "BaselineProfileProvider", "DataBindingV2Info", "StarlarkAndroidResourcesInfo")
load("@rules_java//java/common:java_info.bzl", "JavaInfo")
load("@rules_java//java/common:proguard_spec_info.bzl", "ProguardSpecInfo")

_SDK_FLAG = str(Label("@androidsdk//:api_level"))

def _transition_impl(settings, attr):
    return {_SDK_FLAG: attr.api_level or settings[_SDK_FLAG]}

_sdk_transition = transition(
    implementation = _transition_impl,
    inputs = [_SDK_FLAG],
    outputs = [_SDK_FLAG],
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
