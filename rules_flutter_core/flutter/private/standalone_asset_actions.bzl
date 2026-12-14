"""Declared standalone asset-generation inputs and actions."""

load(":hook_packages.bzl", "FlutterHookPackagesInfo", "staged_hook_packages")
load(":pubspec.bzl", "FlutterPubspecInfo")

visibility(["//flutter", "//flutter:__subpackages__"])

_GENERATOR_PACKAGES = [
    ("collection", "@flutter_tools//:standalone_generator_collection"),
    ("meta", "@flutter_tools//:standalone_generator_meta"),
    ("path", "@flutter_tools//:standalone_generator_path"),
    ("source_span", "@flutter_tools//:standalone_generator_source_span"),
    ("string_scanner", "@flutter_tools//:standalone_generator_string_scanner"),
    ("term_glyph", "@flutter_tools//:standalone_generator_term_glyph"),
    ("yaml", "@flutter_tools//:standalone_generator_yaml"),
]

def _relative_path(from_dir, to_dir):
    source = from_dir.split("/")
    target = to_dir.split("/")
    common = 0
    for index in range(min(len(source), len(target))):
        if source[index] != target[index]:
            break
        common += 1
    return "/".join([".."] * (len(source) - common) + target[common:]) or "."

def _standalone_payload_kernel_impl(ctx):
    sdk = ctx.toolchains["//flutter/private:flutter_toolchain_type"].flutter
    package_configs = [
        file
        for file in ctx.attr._generator_packages[DefaultInfo].files.to_list()
        if file.basename.endswith(".packages.json")
    ]
    if len(package_configs) != 1:
        fail("{}: expected one standalone generator package config".format(ctx.label))
    config = package_configs[0]
    output = ctx.actions.declare_file(ctx.label.name + ".dill")
    ctx.actions.run(
        executable = sdk.dartaotruntime,
        arguments = [
            sdk.frontend_server.path,
            "--target=vm",
            "--sdk-root=" + sdk.dart.dirname + "/dart-sdk/",
            "--platform=../vm_platform_strong.dill",
            "--filesystem-root=.",
            "--filesystem-scheme=org-dartlang-root",
            "--packages=org-dartlang-root:///" + config.path,
            "--no-print-incremental-dependencies",
            "--output-dill=" + output.path,
            "org-dartlang-root:///" + ctx.file._payload.path,
        ],
        inputs = depset(
            direct = [ctx.file._payload, config, sdk.frontend_server, sdk.vm_platform_strong],
            transitive = [
                ctx.attr._generator_packages[DefaultInfo].files,
                sdk.dart_sdk_files,
            ],
        ),
        tools = [sdk.dartaotruntime],
        outputs = [output],
        mnemonic = "FlutterStandaloneKernel",
    )
    return [DefaultInfo(files = depset([output]))]

standalone_payload_kernel = rule(
    implementation = _standalone_payload_kernel_impl,
    attrs = {
        "_payload": attr.label(default = "//flutter/private:standalone_asset_payload.dart", allow_single_file = True),
        "_generator_packages": attr.label(default = ":generator_package_config"),
    },
    toolchains = ["//flutter/private:flutter_toolchain_type"],
)

def _generator_package_config_impl(ctx):
    config = ctx.actions.declare_file(ctx.label.name + ".packages.json")
    packages = []
    inputs = []
    for index in range(len(_GENERATOR_PACKAGES)):
        name = _GENERATOR_PACKAGES[index][0]
        files = ctx.attr.packages[index][DefaultInfo].files.to_list()
        pubspecs = [file for file in files if file.basename == "pubspec.yaml"]
        if len(pubspecs) != 1:
            fail("{}: expected one pubspec.yaml for generator dependency {}".format(ctx.label, name))
        pubspec = pubspecs[0]
        packages.append({
            "name": name,
            "rootUri": _relative_path(config.dirname, pubspec.dirname) + "/",
            "packageUri": "lib/",
        })
        inputs.extend(files)
    ctx.actions.write(config, json.encode({"configVersion": 2, "packages": packages}) + "\n")
    return [DefaultInfo(files = depset([config] + inputs))]

generator_package_config = rule(
    implementation = _generator_package_config_impl,
    attrs = {
        "packages": attr.label_list(
            default = [Label(label) for _, label in _GENERATOR_PACKAGES],
            allow_files = True,
        ),
    },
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
    toolchain = ctx.toolchains["//flutter/private:flutter_toolchain_type"].flutter
    shader_targets = ctx.attr.shader_targets
    config = ctx.attr._generator_packages[DefaultInfo].files.to_list()
    package_configs = [file for file in config if file.basename.endswith(".packages.json")]
    if len(package_configs) != 1:
        fail("{}: expected one standalone generator package config".format(ctx.label))
    package_config = package_configs[0]
    payload_kernels = [
        file for file in ctx.attr.payload_kernel[DefaultInfo].files.to_list()
        if file.extension == "dill"
    ]
    if len(payload_kernels) != 1:
        fail("{}: expected one compiled standalone generator kernel".format(ctx.label))
    payload_kernel = payload_kernels[0]
    pubspec = ctx.attr.pubspec[FlutterPubspecInfo].src
    package_config_input = ctx.file.package_config
    hook_packages = []
    package_versions = {}
    for target in ctx.attr.pub_srcs:
        if FlutterHookPackagesInfo in target:
            hook_info = target[FlutterHookPackagesInfo]
            hook_packages = staged_hook_packages(
                hook_info.package_dirs,
                [file.path for file in ctx.files.pub_srcs],
            )
            package_versions = {
                name: hook_info.package_versions.get(name, "")
                for name in hook_packages
            }
            break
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
    payload_out = ctx.actions.declare_directory(ctx.label.name + "/payload")
    args = ctx.actions.args()
    args.add(payload_kernel)

    args.add("--app-pubspec", pubspec)
    args.add("--package-config", package_config_input)
    args.add("--package-graph", graph)
    args.add("--package-config-base", pubspec.dirname + "/.dart_tool")
    args.add("--hook-packages", json.encode(package_versions))
    args.add("--empty-hook-recipes", json.encode(ctx.attr.empty_hook_recipes))
    args.add("--material-font", font)
    args.add("--out", payload_out.path)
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
        )
        shaders.append(compiled)
    ctx.actions.run(
        executable = dart,
        arguments = [args],
        inputs = depset(
            direct = [payload_kernel, pubspec, package_config_input, graph, font, package_config] + ctx.files._sdk_licenses + ctx.files._sdk_package_pubspecs,
            transitive = [
                depset(ctx.files.assets + ctx.files.pub_srcs + ctx.files.path_deps),
                ctx.attr._generator_packages[DefaultInfo].files,
                toolchain.dart_sdk_files,
            ],
        ),
        outputs = [payload_out],
        mnemonic = "FlutterStandalonePayload",
        progress_message = "Generating Flutter assets %{label}",
        execution_requirements = {"block-network": "1"},
    )
    ctx.actions.run_shell(
        command = """set -eu
payload=$1
out=$2
shift 2
mkdir -p "$out"
cp -R "$payload"/. "$out"/
if [ "$#" -gt 0 ]; then
    mkdir -p "$out/shaders"
    cp "$@" "$out/shaders/"
fi
""",
        arguments = [payload_out.path, out.path] + [shader.path for shader in shaders],
        inputs = [payload_out] + shaders,
        outputs = [out],
        mnemonic = "FlutterStandaloneAssemble",
        execution_requirements = {"block-network": "1"},
    )
    return [DefaultInfo(files = depset([out]))]

standalone_asset_bundle_rule = rule(
    doc = """Builds an experimental APK asset tree from declared inputs. Eligible only when every hook package has an empty recipe for its resolved version. It rejects shaders, flavors, deferred components, transformers, and asset keys other than path; it executes no hooks. Host tests are unaffected, and this option has no stability promise.""",
    implementation = _standalone_asset_bundle_impl,
    attrs = {
        "payload_kernel": attr.label(default = ":standalone_payload_kernel"),
        "assets": attr.label_list(allow_files = True),
        "pubspec": attr.label(mandatory = True, providers = [FlutterPubspecInfo]),
        "package_config": attr.label(mandatory = True, allow_single_file = True),
        "pub_srcs": attr.label_list(allow_files = True, mandatory = True),
        "path_deps": attr.label_list(allow_files = True),
        "shader_targets": attr.label_list(allow_files = True),
        "shader_args": attr.string_list(),
        "empty_hook_recipes": attr.string_dict(),
        "_payload": attr.label(default = "//flutter/private:standalone_asset_payload.dart", allow_single_file = True),
        "_material_font": attr.label(default = "@flutter_sdk//:material_icons_font", allow_single_file = True),
        "_sdk_licenses": attr.label_list(
            default = ["@flutter_sdk//:flutter_license", "@flutter_sdk//:sky_engine_license"],
            allow_files = True,
        ),
        "_sdk_package_pubspecs": attr.label_list(
            default = ["@flutter_sdk//:packages/flutter/pubspec.yaml", "@flutter_sdk//:bin/cache/pkg/sky_engine/pubspec.yaml"],
            allow_files = True,
        ),
        "_shader_includes": attr.label_list(allow_files = True, default = ["@flutter_sdk//:shader_lib"]),
        "_impellerc": attr.label(default = "@flutter_sdk//:impellerc", executable = True, cfg = "exec", allow_single_file = True),
        "_generator_packages": attr.label(default = ":generator_package_config"),
    },
    toolchains = ["//flutter/private:flutter_toolchain_type"],
)
