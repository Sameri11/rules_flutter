"""Declared standalone asset-generation inputs and actions."""

load(":hook_packages.bzl", "FlutterHookPackagesInfo", "staged_hook_packages")
load(":pubspec.bzl", "FlutterPubspecInfo")

visibility(["//flutter", "//flutter:__subpackages__"])

def _standalone_payload_kernel_impl(ctx):
    sdk = ctx.toolchains["//flutter/private:flutter_toolchain_type"].flutter
    generator = ctx.attr._generator[DefaultInfo].files
    configs = [file for file in generator.to_list() if file.basename.endswith(".packages.json")]
    if len(configs) != 1:
        fail("{}: expected one standalone generator package config".format(ctx.label))
    config = configs[0]
    output = ctx.actions.declare_file(ctx.label.name + ".dill")
    ctx.actions.run(
        executable = sdk.dartaotruntime,
        arguments = [
            sdk.frontend_server.path,
            "--target=vm",
            # The platform dill alone; the Dart SDK tree is not an input.
            "--sdk-root=" + sdk.vm_platform_strong.dirname + "/",
            "--platform=" + sdk.vm_platform_strong.basename,
            "--filesystem-root=.",
            "--filesystem-scheme=org-dartlang-root",
            "--packages=org-dartlang-root:///" + config.path,
            "--no-print-incremental-dependencies",
            "--output-dill=" + output.path,
            "org-dartlang-root:///" + ctx.file._payload.path,
        ],
        inputs = depset(
            direct = [ctx.file._payload, config, sdk.frontend_server, sdk.vm_platform_strong],
            transitive = [generator],
        ),
        tools = [sdk.dartaotruntime],
        outputs = [output],
        mnemonic = "FlutterStandaloneKernel",
        execution_requirements = {"block-network": "1"},
    )
    return [DefaultInfo(files = depset([output]))]

standalone_payload_kernel = rule(
    implementation = _standalone_payload_kernel_impl,
    attrs = {
        "_payload": attr.label(default = "//flutter/private:standalone_asset_payload.dart", allow_single_file = True),
        # The generator's yaml/path closure, derived by the Flutter tools pub hub.
        "_generator": attr.label(default = Label("@flutter_tools//:standalone_generator")),
    },
    toolchains = ["//flutter/private:flutter_toolchain_type"],
)

_SHADER_COMMAND = """
set -eu
compiler=$1; include=$2; source=$3; output=$4
shift 4
"$compiler" "$@" --iplr \\
    --sl="$output" --spirv="$output.spirv" --input="$source" --input-type=frag \\
    --include="${source%/*}" --include="$include"
# impellerc requires --spirv; flutter_tools ships only the --sl bundle.
rm "$output.spirv"
"""

def _standalone_asset_bundle_impl(ctx):
    out = ctx.actions.declare_directory(ctx.label.name + "/flutter_assets")
    toolchain = ctx.toolchains["//flutter/private:flutter_toolchain_type"].flutter
    shader_targets = ctx.attr.shader_targets
    payload_kernels = [
        file
        for file in ctx.attr.payload_kernel[DefaultInfo].files.to_list()
        if file.extension == "dill"
    ]
    if len(payload_kernels) != 1:
        fail("{}: expected one compiled standalone generator kernel".format(ctx.label))
    payload_kernel = payload_kernels[0]
    pubspec = ctx.attr.pubspec[FlutterPubspecInfo].src
    package_config_input = ctx.file.package_config
    hook_info = None
    for target in ctx.attr.pub_srcs:
        if FlutterHookPackagesInfo in target:
            hook_info = target[FlutterHookPackagesInfo]
            break
    if hook_info == None:
        # Without it, hook packages would go unchecked.
        fail("{}: pub_srcs must include the pub hub's :all, which lists hook packages".format(ctx.label))

    # Path packages' hooks arrive through path_deps, not the hub; a link hook needs a recipe too.
    hook_packages = staged_hook_packages(
        hook_info.package_dirs,
        [file.path for file in ctx.files.pub_srcs + ctx.files.path_deps],
        ("hook/build.dart", "hook/link.dart"),
    )
    package_versions = {
        name: hook_info.package_versions.get(name, "")
        for name in hook_packages
    }
    graph_files = [file for file in ctx.files.pub_srcs if file.basename == "package_graph.json"]
    if len(graph_files) != 1:
        fail("{}: expected one pub package graph".format(ctx.label))
    graph = graph_files[0]
    font = ctx.file._material_font
    dart = toolchain.dart
    impellerc = ctx.executable._impellerc
    shader_includes = ctx.files._shader_includes
    if not shader_includes:
        fail("{}: platform shader targets require declared shader include files".format(ctx.label))
    shader_lib = shader_includes[0].dirname
    args = ctx.actions.args()
    args.add(payload_kernel)

    args.add("--app-pubspec", pubspec)
    args.add("--package-config", package_config_input)
    args.add("--package-graph", graph)
    args.add("--package-config-base", pubspec.dirname + "/.dart_tool")
    args.add("--hook-packages", json.encode(package_versions))
    args.add("--target-os", ctx.attr.target_os)
    coverage = ctx.file.hook_recipe_coverage
    if coverage:
        args.add("--hook-recipe-coverage", coverage)
    args.add("--material-font", font)
    args.add("--out", out.path)
    shaders = []
    for target in shader_targets:
        sources = target[DefaultInfo].files.to_list()
        if len(sources) != 1:
            fail("{}: each platform shader target must provide exactly one source".format(ctx.label))
        shader = sources[0]
        compiled = ctx.actions.declare_file(ctx.label.name + "/shaders/" + shader.basename)
        ctx.actions.run_shell(
            command = _SHADER_COMMAND,
            arguments = [impellerc.path, shader_lib, shader.path, compiled.path] + ctx.attr.shader_args,
            inputs = [shader] + shader_includes,
            tools = [impellerc],
            outputs = [compiled],
            mnemonic = "FlutterStandaloneShader",
            execution_requirements = {"block-network": "1"},
        )
        shaders.append(compiled)
        args.add("--shader", compiled)
    ctx.actions.run(
        executable = dart,
        arguments = [args],
        inputs = depset(
            direct = [payload_kernel, pubspec, package_config_input, graph, font] + shaders + ctx.files.hook_recipe_coverage + ctx.files._sdk_packages,
            transitive = [
                depset(ctx.files.assets + ctx.files.pub_srcs + ctx.files.path_deps),
                toolchain.dart_sdk_files,
            ],
        ),
        outputs = [out],
        mnemonic = "FlutterStandalonePayload",
        progress_message = "Generating Flutter assets %{label}",
        execution_requirements = {"block-network": "1"},
    )
    return [DefaultInfo(files = depset([out]))]

standalone_asset_bundle_rule = rule(
    doc = """Experimental: builds one Target OS's `flutter_assets` tree from declared inputs.

The output matches `flutter_assets` for eligible apps, without running `flutter build bundle`
or any package hook. Eligible only when `hook_recipe_coverage` covers every hook package at its
locked version. Rejects `shaders:`, `flavors:`, `default-flavor:`, `deferred-components:`,
`transformers:`, and asset keys other than `path`. No stability promise.""",
    implementation = _standalone_asset_bundle_impl,
    attrs = {
        "payload_kernel": attr.label(
            default = Label(":standalone_payload_kernel"),
            doc = "The compiled asset generator. Override only to test a different generator.",
        ),
        "assets": attr.label_list(allow_files = True, doc = "The app's declared asset and font files."),
        "pubspec": attr.label(mandatory = True, providers = [FlutterPubspecInfo], doc = "The app's `flutter_pubspec`."),
        "package_config": attr.label(
            mandatory = True,
            allow_single_file = True,
            doc = "The pub hub's `project_package_config.json`; rootUris are relative to the app's `.dart_tool/`.",
        ),
        "pub_srcs": attr.label_list(
            allow_files = True,
            mandatory = True,
            doc = "The pub hub's `:all`: every package's files, `package_graph.json`, and the hook package metadata.",
        ),
        "path_deps": attr.label_list(allow_files = True, doc = "Sources of `path:` dependencies from pubspec.yaml."),
        "shader_targets": attr.label_list(
            allow_files = True,
            doc = "Platform-owned shader sources, each one file, compiled into `shaders/<basename>`.",
        ),
        "shader_args": attr.string_list(doc = "The platform's impellerc backend flags for `shader_targets`."),
        "target_os": attr.string(mandatory = True, doc = "The Target OS the bundle is for; named in eligibility errors."),
        "hook_recipe_coverage": attr.label(
            allow_single_file = [".json"],
            doc = """`{"target_os": ..., "packages": {name: version}}`: the hook packages whose Package Recipe
declares `empty = True` for `target_os`, at the version the recipe checked. Unset covers none.""",
        ),
        "_material_font": attr.label(default = "@flutter_sdk//:material_icons_font", allow_single_file = True),
        # pubspecs, lib/ and LICENSE/NOTICES of flutter and sky_engine, read for NOTICES.
        "_sdk_packages": attr.label_list(
            default = ["@flutter_sdk//:sdk_packages"],
            allow_files = True,
        ),
        "_shader_includes": attr.label_list(allow_files = True, default = ["@flutter_sdk//:shader_lib"]),
        "_impellerc": attr.label(default = "@flutter_sdk//:impellerc", executable = True, cfg = "exec", allow_single_file = True),
    },
    toolchains = ["//flutter/private:flutter_toolchain_type"],
)
