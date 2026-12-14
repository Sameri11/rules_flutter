"""Declared standalone asset-generation inputs and actions."""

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
"$compiler" --sksl --runtime-stage-gles --runtime-stage-gles3 --runtime-stage-vulkan --iplr \\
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
    payload = ctx.file._payload
    pubspec = ctx.attr.pubspec[FlutterPubspecInfo].src
    package_config_input = ctx.file.package_config
    graph_files = [file for file in ctx.files.pub_srcs if file.basename == "package_graph.json"]
    if len(graph_files) != 1:
        fail("{}: expected one pub package graph".format(ctx.label))
    graph = graph_files[0]
    font = ctx.file._material_font
    dart = toolchain.dart
    impellerc = ctx.executable._impellerc
    shader_lib = impellerc.dirname + "/pieces/host_artifacts/shader_lib"
    shader_includes = ctx.files._shader_includes
    payload_out = ctx.actions.declare_directory(ctx.label.name + "/payload")
    args = ctx.actions.args()
    args.add("--packages=" + package_config.path)
    args.add(payload)
    args.add("--app-pubspec", pubspec)
    args.add("--package-config", package_config_input)
    args.add("--package-graph", graph)
    args.add("--package-config-base", pubspec.dirname + "/.dart_tool")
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
            arguments = [impellerc.path, shader_lib, shader.path, compiled.path],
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
            direct = [payload, pubspec, package_config_input, graph, font, package_config] + ctx.files._sdk_licenses,
            transitive = [
                depset(ctx.files.assets + ctx.files.pub_srcs + ctx.files.path_deps),
                ctx.attr._generator_packages[DefaultInfo].files,
                ctx.attr._shader_library[DefaultInfo].files,
                depset(shader_includes),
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
    implementation = _standalone_asset_bundle_impl,
    attrs = {
        "assets": attr.label_list(allow_files = True),
        "pubspec": attr.label(mandatory = True, providers = [FlutterPubspecInfo]),
        "package_config": attr.label(mandatory = True, allow_single_file = True),
        "pub_srcs": attr.label_list(allow_files = True, mandatory = True),
        "path_deps": attr.label_list(allow_files = True),
        "shader_targets": attr.label_list(allow_files = True),
        "_payload": attr.label(default = "//flutter/private:standalone_asset_payload.dart", allow_single_file = True),
        "_material_font": attr.label(default = "@flutter_sdk//:material_icons_font", allow_single_file = True),
        "_sdk_licenses": attr.label_list(
            default = ["@flutter_sdk//:flutter_license", "@flutter_sdk//:sky_engine_license"],
            allow_files = True,
        ),
        "_shader_includes": attr.label_list(allow_files = True, default = ["@flutter_sdk//:shader_lib"]),
        "_shader_library": attr.label(default = "@flutter_sdk//:shader_lib", allow_files = True),
        "_impellerc": attr.label(default = "@flutter_sdk//:impellerc", executable = True, cfg = "exec", allow_single_file = True),
        "_generator_packages": attr.label(default = ":generator_package_config"),
    },
    toolchains = ["//flutter/private:flutter_toolchain_type"],
)
