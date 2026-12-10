"""Android-specific engine library selection."""

def _android_engine_libs_impl(ctx):
    return [DefaultInfo(files = depset([
        f
        for f in ctx.files.srcs
        if f.extension == "so"
    ]))]

android_engine_libs = rule(
    implementation = _android_engine_libs_impl,
    attrs = {
        "srcs": attr.label_list(allow_files = True, mandatory = True),
    },
)
