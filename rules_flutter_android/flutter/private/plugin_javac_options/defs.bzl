load("@rules_kotlin//src/main/starlark/core/options:opts.javac.bzl", "JavacOptions")

_JAVAC_FIELDS = [
    "add_exports",
    "annotation_processor_options",
    "release",
    "warn",
    "x_ep_disable_all_checks",
    "x_explicit_api_mode",
    "x_lint",
    "xd_suppress_notes",
]
_KOTLIN_TOOLCHAIN_TYPE = Label("@rules_kotlin//kotlin/internal:kt_toolchain_type")


def _plugin_javac_options_impl(ctx):
    options = ctx.toolchains[_KOTLIN_TOOLCHAIN_TYPE].javac_options
    if options == None:
        options = ctx.attr._default_options[JavacOptions]
    values = {name: getattr(options, name) for name in _JAVAC_FIELDS}
    values["x_ep_disable_all_checks"] = True
    return [JavacOptions(**values)]


plugin_javac_options = rule(
    implementation = _plugin_javac_options_impl,
    attrs = {
        "_default_options": attr.label(
            default = Label("@rules_kotlin//kotlin/internal:default_javac_options"),
            providers = [JavacOptions],
        ),
    },
    toolchains = [_KOTLIN_TOOLCHAIN_TYPE],
    provides = [JavacOptions],
)
