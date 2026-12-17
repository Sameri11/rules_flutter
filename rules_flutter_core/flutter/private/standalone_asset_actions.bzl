"""Declared standalone asset-generation inputs and actions."""

load(":rules.bzl", "FlutterNativeBuildEnvInfo")
load(":hook_packages.bzl", "FlutterHookPackagesInfo")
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
    coverage = ctx.file.hook_recipe_coverage if not ctx.attr.test_bundle else None
    if coverage:
        args.add("--hook-recipe-coverage", coverage)
    native_manifest = None
    if (ctx.attr.hook_files or ctx.attr.hook_source) and not ctx.attr.test_bundle:
        native_manifest = _standalone_native_hooks(ctx, package_config_input, pubspec, graph, hook_info)
        args.add("--native-assets-manifest", native_manifest.manifest)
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
    inputs = depset(
        direct = [payload_kernel, pubspec, package_config_input, graph, font] + shaders + ctx.files.hook_recipe_coverage + ctx.files._sdk_packages + ([native_manifest.manifest] if native_manifest else []),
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
        outputs = [out],
        mnemonic = "FlutterStandalonePayload",
        progress_message = "Generating Flutter assets %{label}",
        execution_requirements = {"block-network": "1"},
    )
    return [DefaultInfo(files = depset([out]))] + ([native_manifest.groups] if native_manifest else [])

def _standalone_native_hooks(ctx, package_config, pubspec, graph, hook_info):
    toolchain = ctx.toolchains["//flutter/private:flutter_toolchain_type"].flutter
    recording_files = ctx.files.native_recorded_uses
    if len(recording_files) > 1:
        fail("{}: expected at most one recorded uses file".format(ctx.label))
    recordings = recording_files[0] if recording_files else None
    slices = ["arm64-v8a", "armeabi-v7a", "x86_64"]
    supplied_ids = [asset for asset in ctx.attr.hook_outputs if asset.startswith("package:sqlite3/")]
    supplied = bool(ctx.attr.hook_files)
    if supplied and len(supplied_ids) != 1:
        fail("{}: expected exactly one supplied sqlite3 asset".format(ctx.label))
    supplied_id = supplied_ids[0] if supplied else ""
    names = [name for asset, name in ctx.attr.hook_outputs.items() if not supplied or asset != supplied_id]
    outputs = {
        abi: [ctx.actions.declare_file(ctx.label.name + "/hooks/libraries/" + abi + "/" + name) for name in names]
        for abi in slices
    }
    manifest = ctx.actions.declare_file(ctx.label.name + "/hooks/NativeAssetsManifest.json")
    hook_inputs = {abi: {} for abi in slices}
    files = []
    source = ctx.file.hook_source
    build_env = ctx.attr.native_build_env[FlutterNativeBuildEnvInfo] if ctx.attr.native_build_env else None
    if source and build_env == None:
        fail("{}: native_build_env is required for source-built native hooks".format(ctx.label))
    for target, name in ctx.attr.hook_files.items():
        target_files = target[DefaultInfo].files.to_list()
        if len(target_files) != 1:
            fail("{}: each hook input must provide exactly one file".format(ctx.label))
        if name != ctx.attr.hook_outputs[supplied_id] or target_files[0].basename != name:
            fail("{}: supplied library {} must be named {}".format(ctx.label, target.label, ctx.attr.hook_outputs[supplied_id]))
        target_label = str(target.label)
        matching_abis = [abi for abi in slices if abi.replace("-", "_") in target_label]
        if len(matching_abis) != 1:
            fail("{}: hook input {} must identify one of {}".format(ctx.label, target.label, slices))
        abi = matching_abis[0]
        if hook_inputs[abi]:
            fail("{}: duplicate supplied library for {}".format(ctx.label, abi))
        hook_inputs[abi][target_files[0].path] = name
    if supplied:
        for abi in slices:
            if len(hook_inputs[abi]) != 1:
                fail("{}: missing supplied library for {}".format(ctx.label, abi))
    routed = {}
    if ctx.attr.hook_link_files and ctx.attr.native_release:
        if ctx.attr.hook_link_to not in hook_info.link_hook_packages:
            fail("{}: routed asset requires link hook package {}".format(ctx.label, ctx.attr.hook_link_to))
        if not ctx.attr.hook_link_asset.startswith("package:") or "/" not in ctx.attr.hook_link_asset:
            fail("{}: invalid routed asset id {}".format(ctx.label, ctx.attr.hook_link_asset))
        for target, name in ctx.attr.hook_link_files.items():
            target_files = target[DefaultInfo].files.to_list()
            matching = [abi for abi in slices if abi.replace("-", "_") in str(target.label)]
            if len(target_files) != 1 or len(matching) != 1 or target_files[0].basename != name:
                fail("{}: routed input {} must provide one named file for one ABI".format(ctx.label, target.label))
            abi = matching[0]
            if abi in routed:
                fail("{}: duplicate routed library for {}".format(ctx.label, abi))
            routed[abi] = target_files[0].path
            files.extend(target_files)
        for abi in slices:
            if abi not in routed:
                fail("{}: missing routed library for {}".format(ctx.label, abi))
    ctx.actions.run_shell(
        command = """set -eu
export PATH=/usr/bin:/bin
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
export HOME="$work/home"
mkdir -p "$HOME"
dart=$1; packages=$2; script=$3; cc=$4; ld=$5; ar=$6; shift 6
export FLUTTER_HOOK_CC="$PWD/$cc"
export FLUTTER_HOOK_LD="$PWD/$ld"
export FLUTTER_HOOK_AR="$PWD/$ar"
"$dart" --packages="$packages" "$script" "$work" "$@"
""",
        arguments = [
            toolchain.dart.path,
            toolchain.tools_package_config.path,
            ctx.file._asset_hooks.path,
            build_env.compiler.path,
            build_env.linker.path,
            build_env.archiver.path,
            pubspec.path,
            package_config.path,
            graph.path,
            toolchain.dart.path,
            manifest.path,
            json.encode(ctx.attr.hook_outputs),
            json.encode({abi: list(entries.values()) for abi, entries in hook_inputs.items()}),
            json.encode(ctx.attr.hook_versions),
            source.path if source else "",
            str(build_env.target_ndk_api) if build_env else "",
            recordings.path if recordings else "",
            json.encode(hook_info.link_hook_packages),
            "release" if ctx.attr.native_release else "debug",
            supplied_id,
            json.encode(routed),
            ctx.attr.hook_link_asset,
            ctx.attr.hook_link_to,
        ] + slices,
        inputs = depset(
            direct = [ctx.file._asset_hooks, pubspec, package_config, graph, toolchain.tools_package_config] + ctx.files.pub_srcs + ctx.files.path_deps + files + ([source] if source else []) + ([recordings] if recordings else []),
            transitive = [toolchain.dart_sdk_files, toolchain.sdk_packages, toolchain.tools_packages] + ([build_env.files] if build_env else []),
        ),
        tools = [toolchain.dart] + ([build_env.compiler, build_env.linker, build_env.archiver] if build_env else []),
        outputs = [manifest] + [output for files in outputs.values() for output in files],
        mnemonic = "FlutterStandaloneHooks",
        execution_requirements = {"block-network": "1"},
    )
    return struct(
        manifest = manifest,
        groups = OutputGroupInfo(**{
            "standalone_native_" + abi.replace("-", "_"): depset(files)
            for abi, files in outputs.items()
        }),
    )

standalone_asset_bundle_rule = rule(
    doc = """Experimental: builds one Target OS's `flutter_assets` tree from declared inputs.

The output matches `flutter_assets` for eligible apps, without running `flutter build bundle`
or any package hook. Eligible only when `hook_recipe_coverage` covers every hook package at its
locked version, except for tester bundles. Tester bundles include root dev dependencies, skip the
hook gate, omit `NativeAssetsManifest.json`; pass the tester shader flags through `shader_args`.
Rejects `shaders:`, `flavors:`, `default-flavor:`, `deferred-components:`,
`transformers:`, and asset keys other than `path`. No stability promise.""",
    implementation = _standalone_asset_bundle_impl,
    attrs = {
        "payload_kernel": attr.label(
            default = Label(":standalone_payload_kernel"),
            cfg = "exec",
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
        "test_bundle": attr.bool(
            default = False,
            doc = "Build host-test assets: include dev dependencies, skip hook coverage, and omit the native manifest.",
        ),
        "hook_recipe_coverage": attr.label(
            allow_single_file = [".json"],
            doc = """`{"target_os": ..., "packages": {name: version}}`: the hook packages whose Package Recipe
declares `empty = True` for `target_os`, at the locked version. Unset covers none.""",
        ),
        "hook_files": attr.label_keyed_string_dict(allow_files = True),
        "hook_source": attr.label(allow_single_file = True),
        "hook_versions": attr.string_dict(doc = "Package name -> recipe's checked version."),
        "hook_outputs": attr.string_dict(doc = "Code asset id -> staged library basename."),
        "hook_link_files": attr.label_keyed_string_dict(allow_files = True),
        "hook_link_asset": attr.string(),
        "hook_link_to": attr.string(),
        "native_build_env": attr.label(cfg = "exec"),
        "native_recorded_uses": attr.label(allow_files = True),
        "native_release": attr.bool(),
        "_asset_hooks": attr.label(default = Label(":standalone_native_hooks.dart"), allow_single_file = True),
        "_material_font": attr.label(default = "@flutter_sdk//:material_icons_font", allow_single_file = True),
        "_sdk_packages": attr.label_list(
            default = ["@flutter_sdk//:sdk_packages"],
            allow_files = True,
        ),
        "_shader_includes": attr.label_list(allow_files = True, default = ["@flutter_sdk//:shader_lib"]),
        "_impellerc": attr.label(default = "@flutter_sdk//:impellerc", executable = True, cfg = "exec", allow_single_file = True),
        "_dartvm": attr.label(default = "@flutter_sdk//:dartvm", executable = True, cfg = "exec", allow_single_file = True),
    },
    toolchains = ["//flutter/private:flutter_toolchain_type"],
)
