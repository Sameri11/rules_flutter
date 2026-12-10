"""Lazy repositories for engine artifacts declared by platform rulesets."""

visibility(["//flutter"])

def _engine_artifact_impl(ctx):
    if ctx.attr.failure_message:
        target = "files" if ctx.attr.extract else "file"
        ctx.file("BUILD.bazel", """load(%s, "flutter_sdk_missing")

package(default_visibility = ["//visibility:public"])

flutter_sdk_missing(
    name = %s,
    message = %s,
)
""" % (
            repr(str(Label("//flutter/private:sdk_failure.bzl"))),
            repr(target),
            repr(ctx.attr.failure_message),
        ))
        return
    if ctx.attr.extract:
        ctx.download_and_extract(
            url = ctx.attr.urls,
            output = ".",
            sha256 = ctx.attr.sha256,
            type = "zip",
        )
        ctx.file("BUILD.bazel", """package(default_visibility = ["//visibility:public"])
filegroup(name = "files", srcs = glob(["**"], allow_empty = True))
filegroup(name = "shared_libraries", srcs = glob(["lib/**/*.so"], allow_empty = True))
exports_files(glob(["**"], allow_empty = True))
""")
    else:
        ctx.download(
            url = ctx.attr.urls,
            output = ctx.attr.file_name,
            sha256 = ctx.attr.sha256,
        )
        ctx.file("BUILD.bazel", """package(default_visibility = ["//visibility:public"])
filegroup(name = "file", srcs = [%s])
exports_files([%s])
""" % (repr(ctx.attr.file_name), repr(ctx.attr.file_name)))

engine_artifact_repo = repository_rule(
    implementation = _engine_artifact_impl,
    attrs = {
        "urls": attr.string_list(mandatory = True),
        "sha256": attr.string(mandatory = True),
        "failure_message": attr.string(),
        "extract": attr.bool(default = True),
        "file_name": attr.string(),
    },
)

