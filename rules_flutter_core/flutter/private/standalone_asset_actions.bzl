"""Declared standalone asset-generation inputs and actions."""

load(":hook_packages.bzl", "FlutterHookOutputsInfo", "FlutterHookPackagesInfo", "native_hooks_required")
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
        "_generator": attr.label(default = Label("@flutter_tools//:standalone_generator")),
    },
    toolchains = ["//flutter/private:flutter_toolchain_type"],
)

def _native_hooks_kernel_impl(ctx):
    sdk = ctx.toolchains["//flutter/private:flutter_toolchain_type"].flutter
    output = ctx.actions.declare_file(ctx.label.name + ".dill")
    ctx.actions.run(
        executable = sdk.dartaotruntime,
        arguments = [
            sdk.frontend_server.path,
            "--target=vm",
            "--sdk-root=" + sdk.vm_platform_strong.dirname + "/",
            "--platform=" + sdk.vm_platform_strong.basename,
            "--filesystem-root=.",
            "--filesystem-scheme=org-dartlang-root",
            "--packages=org-dartlang-root:///" + sdk.tools_package_config.path,
            "--no-print-incremental-dependencies",
            "--output-dill=" + output.path,
            "org-dartlang-root:///" + ctx.file._runner.path,
        ],
        inputs = depset(
            direct = [ctx.file._runner, ctx.file._capability, sdk.tools_package_config, sdk.frontend_server, sdk.vm_platform_strong],
            transitive = [sdk.tools_packages, sdk.sdk_packages],
        ),
        tools = [sdk.dartaotruntime],
        outputs = [output],
        mnemonic = "FlutterNativeHooksKernel",
        execution_requirements = {"block-network": "1"},
    )
    return [DefaultInfo(files = depset([output]))]

native_hooks_kernel = rule(
    doc = "Compiles the native hooks runner once per exec configuration for all apps' hooks actions.",
    implementation = _native_hooks_kernel_impl,
    attrs = {
        "_runner": attr.label(default = Label("//flutter/private:standalone_native_hooks.dart"), allow_single_file = True),
        "_capability": attr.label(default = Label("@flutter_tools//:standalone_native_hooks_capability"), allow_single_file = True),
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
rm "$output.spirv"
"""

def _standalone_asset_bundle_impl(ctx):
    out = ctx.actions.declare_directory(ctx.label.name + "/flutter_assets")
    timing = ctx.actions.declare_file(ctx.label.name + "_payload_timing.txt")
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
        fail("{}: pub_srcs must include the pub hub's :all, which lists hook packages".format(ctx.label))

    graph_files = [file for file in ctx.files.pub_srcs if file.basename == "package_graph.json"]
    if len(graph_files) != 1:
        fail("{}: expected one pub package graph".format(ctx.label))
    graph = graph_files[0]
    font = ctx.file._material_font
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
    args.add("--hook-packages", json.encode(hook_info.hook_packages))
    args.add("--target-os", ctx.attr.target_os)
    if ctx.attr.test_bundle:
        args.add("--test-bundle", "true")
    hook_outputs = None
    if not ctx.attr.test_bundle:
        if ctx.attr.hook_outputs:
            hook_outputs = ctx.attr.hook_outputs[FlutterHookOutputsInfo]
            if hook_outputs.target_os != ctx.attr.target_os:
                fail("{}: hook outputs are for Target OS {}, not {}".format(ctx.label, hook_outputs.target_os, ctx.attr.target_os))
        if hook_info.hook_packages and hook_outputs == None:
            fail("{}: hook_outputs has no provider for Target OS {}".format(ctx.label, ctx.attr.target_os))
    native_hooks = None
    if hook_outputs != None:
        if native_hooks_required(hook_info.hook_packages, hook_outputs.supplied_packages):
            native_hooks = _standalone_native_hooks(ctx, hook_outputs, hook_info, pubspec, package_config_input, graph)
        else:
            manifest = ctx.actions.declare_file(ctx.label.name + "/hooks/NativeAssetsManifest.json")
            ctx.actions.write(manifest, "{\"format-version\":[1,0,0],\"native-assets\":{}}")
            native_hooks = struct(manifest = manifest, groups = OutputGroupInfo(native_link_outputs = depset()))
        args.add("--native-assets-manifest", native_hooks.manifest)
        args.add("--hook-outputs-manifest", hook_outputs.manifest)
    args.add("--impellerc", impellerc)
    args.add("--shader-lib", shader_lib)
    args.add("--shader-args", "\n".join(ctx.attr.shader_args))
    args.add("--material-font", font)
    args.add("--out", out.path)
    args.add("--timing-output", timing.path)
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
    inputs = depset(
        direct = [payload_kernel, pubspec, package_config_input, graph, font] + shaders + shader_includes + ([native_hooks.manifest, hook_outputs.manifest] if native_hooks != None else []) + ctx.files._sdk_packages,
        transitive = [depset(ctx.files.assets + ctx.files.pub_srcs + ctx.files.path_deps)],
    )
    input_list = ctx.actions.args()
    input_list.use_param_file("--inputs=%s", use_always = True)
    input_list.set_param_file_format("multiline")
    input_list.add_all(inputs)
    ctx.actions.run(
        executable = ctx.executable._dartvm,
        arguments = [args, input_list],
        inputs = inputs,
        tools = [impellerc],
        outputs = [out, timing],
        mnemonic = "FlutterStandalonePayload",
        progress_message = "Generating Flutter assets %{label}",
        execution_requirements = {"block-network": "1"},
    )
    output_groups = {"payload_timing": depset([timing])}
    if native_hooks != None:
        output_groups["native_link_outputs"] = native_hooks.groups.native_link_outputs
    return [
        DefaultInfo(files = depset([out])),
        OutputGroupInfo(**output_groups),
    ]

def _link_hook_source_files(ctx, hook_info):
    needed = {}
    for package in hook_info.link_hook_packages:
        for dependency in hook_info.link_hook_closures.get(package, []):
            needed[dependency] = True
    dirs = [
        hook_info.package_dirs[name]
        for name in needed
        if name in hook_info.package_dirs
    ]
    candidates = ctx.files.pub_srcs + ctx.files.path_deps
    return [
        file
        for file in candidates
        if any([file.path == directory or file.path.startswith(directory + "/") for directory in dirs])
    ]

def _standalone_native_hooks(ctx, hook_outputs, hook_info, pubspec, package_config, graph):
    toolchain = ctx.toolchains["//flutter/private:flutter_toolchain_type"].flutter
    runner_kernel = ctx.file._native_hooks_kernel
    manifest = ctx.actions.declare_file(ctx.label.name + "/hooks/NativeAssetsManifest.json")
    release = ctx.attr.native_release
    recordings = ctx.files.native_recorded_uses
    if len(recordings) > 1:
        fail("{}: expected at most one recorded-uses file".format(ctx.label))
    recordings = recordings[0] if recordings else None
    if release and hook_info.link_hook_packages and recordings == None:
        fail("{}: release link hooks require recorded uses".format(ctx.label))

    link_outputs = {}
    output_files = []
    if release:
        for slice_id, assets in hook_outputs.link_outputs.items():
            slice_outputs = []
            for asset_id, file_name in assets.items():
                output = ctx.actions.declare_file(
                    ctx.label.name + "/hooks/native/{}/{}".format(slice_id, file_name),
                )
                output_files.append(output)
                slice_outputs.append({
                    "id": asset_id,
                    "file": file_name,
                    "path": output.path,
                })
            link_outputs[slice_id] = slice_outputs

    linking = release and bool(hook_info.link_hook_packages)
    link_toolchain = hook_outputs.link_toolchain if linking else None
    toolchain_args = {}
    toolchain_inputs = []
    if link_toolchain != None:
        toolchain_args = {
            "compiler": link_toolchain.compiler,
            "linker": link_toolchain.linker,
            "archiver": link_toolchain.archiver,
        }
        toolchain_inputs = link_toolchain.files.to_list()
    link_sources = _link_hook_source_files(ctx, hook_info) if linking else []
    args = [
        runner_kernel.path,
        hook_outputs.manifest.path,
        manifest.path,
        package_config.path if linking else "",
        pubspec.path if linking else "",
        graph.path if linking else "",
        recordings.path if linking and recordings else "",
        json.encode(hook_info.link_hook_packages if linking else {}),
        json.encode(link_outputs),
        json.encode(toolchain_args),
        "true" if release else "false",
    ]
    ctx.actions.run_shell(
        command = """set -eu
export PATH=/usr/bin:/bin
"$1" "${@:2}"
""",
        arguments = [toolchain.dart.path] + args,
        inputs = depset(
            direct = [
                         runner_kernel,
                         hook_outputs.manifest,
                     ] + ([
                         package_config,
                         pubspec,
                         graph,
                     ] + ([recordings] if recordings else []) if linking else []) +
                     (hook_outputs.link_inputs.to_list() if linking else []) + link_sources + toolchain_inputs,
            transitive = [toolchain.dart_sdk_files, toolchain.sdk_packages],
        ),
        tools = [toolchain.dart],
        outputs = [manifest] + output_files,
        mnemonic = "FlutterStandaloneHooks",
        execution_requirements = {"block-network": "1"},
    )
    output_groups = {"native_link_outputs": depset(output_files)}
    return struct(
        manifest = manifest,
        groups = OutputGroupInfo(**output_groups),
    )

standalone_asset_bundle_rule = rule(
    doc = """Experimental: builds one Target OS's `flutter_assets` tree from declared inputs.

The output matches `flutter_assets` for eligible apps, without running `flutter build bundle`
or any build hook. Every hook package needs a recipe at its locked version. Tester bundles
include root dev dependencies, skip the hook gate and omit `NativeAssetsManifest.json`;
pass the tester shader flags through `shader_args`.
Rejects `flavors:`, `default-flavor:`, `deferred-components:`,
`transformers:`, shader resolution variants, and asset keys other than `path` and `platforms`. No stability promise.""",
    implementation = _standalone_asset_bundle_impl,
    attrs = {
        "payload_kernel": attr.label(
            default = Label(":standalone_payload_kernel"),
            cfg = "exec",
            doc = "The compiled asset generator. Override only to test a different generator.",
        ),
        "assets": attr.label_list(allow_files = True, doc = "The app's declared asset, font, and shader source files."),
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
        "shader_args": attr.string_list(doc = "The platform's impellerc backend flags for platform and pubspec shaders."),
        "target_os": attr.string(mandatory = True, doc = "The Target OS the bundle is for; named in eligibility errors."),
        "test_bundle": attr.bool(
            default = False,
            doc = "Build host-test assets: include dev dependencies, skip the hook gate, and omit the native manifest.",
        ),
        "hook_outputs": attr.label(
            providers = [FlutterHookOutputsInfo],
            doc = "Platform-owned native outputs and manifest recipe.",
        ),
        "native_recorded_uses": attr.label_list(allow_files = True, doc = "Recorded uses for release link hooks."),
        "native_release": attr.bool(default = False, doc = "Run link hooks for a release bundle."),
        "_material_font": attr.label(default = "@flutter_sdk//:material_icons_font", allow_single_file = True),
        "_sdk_packages": attr.label_list(
            default = ["@flutter_sdk//:sdk_packages"],
            allow_files = True,
        ),
        "_shader_includes": attr.label_list(allow_files = True, default = ["@flutter_sdk//:shader_lib"]),
        "_impellerc": attr.label(default = "@flutter_sdk//:impellerc", executable = True, cfg = "exec", allow_single_file = True),
        "_dartvm": attr.label(default = "@flutter_sdk//:dartvm", executable = True, cfg = "exec", allow_single_file = True),
        "_native_hooks_kernel": attr.label(
            default = Label("//flutter/private:native_hooks_kernel"),
            cfg = "exec",
            allow_single_file = True,
        ),
    },
    toolchains = ["//flutter/private:flutter_toolchain_type"],
)
