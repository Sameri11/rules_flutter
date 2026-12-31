"""The contract between a package recipe and the app.

A *recipe* is a Starlark macro, written in the consuming project, that builds one
pub package the generated rules cannot describe -- a package whose native half is
downloaded rather than compiled, or that ships a Dart build hook instead of an
Android module. `//flutter/private:plugins.bzl` generates a BUILD file that loads
the macro by canonical label and calls it; everything the macro then does happens
in the *user's* repo mapping, so a recipe can use rulesets this module has never
heard of.

Two halves, and they are deliberately not symmetrical:

  * **In** is a plain `struct` in a generated `package_info.bzl`. It cannot be a
    provider -- a recipe is a macro, it runs during loading, and providers do not
    exist until analysis.

  * **Out** is `FlutterNativeInfo`, returned by a real target the recipe defines.

A recipe may supply native outputs for Flutter's native-asset manifest and
optional link hooks. Build hooks do not run on the standalone path; the
manifest writer comes from flutter_tools.

The shape
---------
One contribution per platform, with libraries keyed by *slice*.

A slice identifies one buildable variant of a platform: an ABI on Android, an
`.xcframework` LibraryIdentifier on Apple. Apple's identifiers are reused
verbatim, because a slice there is not an architecture -- device and simulator
differ by variant, and one slice can carry several architectures.

Platform is a target attribute rather than a prefix on a dict key because
`code_assets` maps an asset id to the name the VM resolves it by, and that name
is platform-specific. Bazel attributes cannot nest dicts, so the platform either
rides in the key as an encoding or moves up to the target. As an attribute with
a fixed value set, a typo names itself instead of surfacing later as a missing
library.
"""

load("@rules_cc//cc:find_cc_toolchain.bzl", "find_cpp_toolchain", "use_cc_toolchain")
load("@rules_flutter_core//flutter:composition.bzl", "FlutterHookOutputsInfo")
load(":android.bzl", "android_assets_platform_transition")

visibility(["//flutter"])
AndroidLinkToolchainInfo = provider(
    doc = "Tools and inputs for Android native linking.",
    fields = ["compiler", "linker", "archiver", "files"],
)

def _android_link_toolchain_impl(ctx):
    cc_toolchain = find_cpp_toolchain(ctx)
    return [AndroidLinkToolchainInfo(
        compiler = cc_toolchain.compiler_executable,
        linker = cc_toolchain.ld_executable,
        archiver = cc_toolchain.ar_executable,
        files = cc_toolchain.all_files,
    )]

android_link_toolchain = rule(
    implementation = _android_link_toolchain_impl,
    fragments = ["cpp"],
    toolchains = use_cc_toolchain(),
)

# `dart_aot_kernel`'s `target_os` names, not a second vocabulary. The list grows
# with the platform table; macOS is absent until there is something to build for
# it, and is named separately rather than folded into an `apple` -- flutter_tools
# keys the native-assets manifest that way, and the two resolve a code asset by
# different paths, so one entry covering both would have to be split later.
PLATFORMS = ["android", "ios"]

_ANDROID_HOOK_SLICE_ORDER = ["armeabi-v7a", "arm64-v8a", "x86_64"]

FlutterNativeInfo = provider(
    doc = "Native libraries a package contributes to one platform's bundle.",
    fields = {
        "platform": "str, one of PLATFORMS.",
        "libraries": "dict[str, depset[File]] keyed by slice.",
        "empty": "bool, True when the recipe declared `empty = True` and contributed no library.",
        "package_version": "The version supplied by the recipe for hook outputs.",
        "code_assets": "Dart native-asset ids and the file basenames supplied in each slice.",
        "link_inputs": "dict[str, depset[File]] keyed by slice.",
        "link_to": "Package name of the hook/link.dart that consumes link inputs, or empty for this package.",
    },
)

def _flutter_native_contribution_impl(ctx):
    libraries = {
        slice_id: target[DefaultInfo].files.to_list()
        for slice_id, target in ctx.attr.libraries.items()
    }
    link_inputs = {
        slice_id: target[DefaultInfo].files.to_list()
        for slice_id, target in ctx.attr.link_inputs.items()
    }

    # An Apple slice identifier already begins with its platform name, so
    # checking that turns the redundancy into a cross-check: a bare arch, or
    # another platform's slice, is a copy-paste error and says so here.
    for slice_id in libraries:
        if ctx.attr.platform != "android" and not slice_id.startswith(ctx.attr.platform + "-"):
            fail("{}: slice '{}' does not belong to platform '{}'.".format(
                ctx.label,
                slice_id,
                ctx.attr.platform,
            ))

    libs = []
    for files in libraries.values():
        libs.extend(files)
    linked_files = []
    for files in link_inputs.values():
        linked_files.extend(files)

    # A recipe that produces a well-formed target and no library is the exact
    # failure this milestone exists to prevent: it builds green and dies on the
    # first FFI call. Declaring emptiness is allowed; arriving at it silently is
    # not.
    if not libs and not linked_files and not ctx.attr.empty:
        fail(
            ("Recipe for {} contributed no native library.\n" +
             "If that is correct -- the package builds entirely from source, or " +
             "needs nothing at runtime -- pass empty = True to say so " +
             "deliberately. Otherwise the app will build and then fail on the " +
             "first call into this package.").format(ctx.label),
        )

    # The .so gate is Android's, not the contract's. An Apple contribution is a
    # .framework bundle with an Info.plist and a versioned layout, so the old
    # unconditional check rejected the *correct* Darwin artifact.
    if ctx.attr.platform == "android":
        for f in libs:
            if not f.basename.endswith(".so"):
                fail("{}: an android library must be a .so, got {}".format(
                    ctx.label,
                    f.basename,
                ))

    # The filename is load bearing twice over, and neither use is checked
    # anywhere else. A plugin's Kotlin calls System.loadLibrary("<name>", so the
    # file must be lib<name>.so; a code asset is named in the bundle's
    # NativeAssetsManifest.json by bare filename. Asserting here turns a silent
    # runtime miss into a build error.
    # A basename or a trailing path, because platforms name an asset
    # differently: a bare soname on Android, a path into a bundle on Apple.
    # Comparing basenames alone rejects the latter.
    names = [f.basename for f in libs + linked_files]
    paths = [f.path for f in libs + linked_files]

    def _contributed(expected):
        if expected in names:
            return True
        for path in paths:
            if path.endswith("/" + expected):
                return True
        return False

    for asset_id, expected in ctx.attr.code_assets.items():
        if not _contributed(expected) and not linked_files:
            fail(
                ("Recipe for {} declares code asset\n  {}\n  -> {}\n" +
                 "but contributed no library with that name. Got: {}.\n" +
                 "The name must match the bundle's NativeAssetsManifest.json, " +
                 "which the Dart VM resolves the asset by.").format(
                    ctx.label,
                    asset_id,
                    expected,
                    ", ".join(names) if names else "(nothing)",
                ),
            )

    return [
        FlutterNativeInfo(
            platform = ctx.attr.platform,
            libraries = {s: depset(f) for s, f in libraries.items()},
            empty = ctx.attr.empty and not libs and not linked_files,
            package_version = ctx.attr.package_version,
            code_assets = ctx.attr.code_assets,
            link_inputs = {s: depset(f) for s, f in link_inputs.items()},
            link_to = ctx.attr.link_to,
        ),
        DefaultInfo(files = depset(libs + linked_files)),
    ]

flutter_native_contribution = rule(
    implementation = _flutter_native_contribution_impl,
    doc = """Declares native outputs supplied by a package recipe.

`package_version` is required when `code_assets` supplies a hook package's
outputs and is checked against the resolved package version. Every recipe must
define one of these, named `<package>_flutter_native`; the generated aggregate
collects them by that name.""",
    attrs = {
        "platform": attr.string(
            default = "android",
            values = PLATFORMS,
            doc = """Platform this contribution targets.

One contribution per platform, rather than one carrying every platform's
fields. That keeps every attribute a simple type -- notably `code_assets`, whose
*value* is platform-specific (`libsqlite3.so` against
`sqlite3.framework/sqlite3`) and which Bazel cannot express as a nested dict.""",
        ),
        "libraries": attr.string_keyed_label_dict(
            allow_files = True,
            doc = """Slice -> the library for that slice.

On Android a slice is an ABI (`arm64-v8a`). On Apple it is an .xcframework
LibraryIdentifier (`ios-arm64`, `ios-arm64_x86_64-simulator`), used verbatim so
the key matches the directory the artifact ships in.""",
        ),
        "code_assets": attr.string_dict(
            doc = """Dart native-asset id -> the .so filename the VM resolves it by.

Generates the manifest entries; checked against the supplied libraries so a
renamed or missing library is caught here.""",
        ),
        "link_inputs": attr.string_keyed_label_dict(
            allow_files = True,
            doc = "Slice -> one static input file consumed by a link hook.",
        ),
        "link_to": attr.string(
            doc = "Package with hook/link.dart that consumes the link inputs; defaults to this package.",
        ),
        "empty": attr.bool(
            default = False,
            doc = "Assert deliberately that this package contributes no library.",
        ),
        "package_version": attr.string(
            doc = "Version these outputs were built for; must equal the resolved package version.",
        ),
    },
)

def _flutter_hook_outputs_impl(ctx):
    packages = {}
    link_inputs = []
    link_outputs = {slice_id: {} for slice_id in ctx.attr.slices}
    has_link_inputs = False
    for target, package_name in ctx.attr.contributions.items():
        info = target[FlutterNativeInfo]
        if info.platform != ctx.attr.target_os:
            continue
        if info.empty:
            if package_name in ctx.attr.versions:
                packages[package_name] = {"version": ctx.attr.versions[package_name], "empty": True}
            continue
        if not info.code_assets:
            if package_name in ctx.attr.versions:
                fail("{}: recipe for {} supplies no code_assets and is not empty".format(ctx.label, package_name))
            continue
        if not info.package_version:
            fail("{}: package_version is required for supplied outputs for {}".format(ctx.label, package_name))
        assets = []
        if info.link_inputs:
            has_link_inputs = True
            link_to = info.link_to or package_name
            if link_to not in ctx.attr.link_hook_packages:
                fail("{}: link_to package {} does not provide hook/link.dart".format(ctx.label, link_to))
            package_link_inputs = {}
            debug_assets = []
            for asset_id, file_name in info.code_assets.items():
                assets.append({"id": asset_id, "file": file_name, "link_mode": "static"})
                for slice_id in ctx.attr.slices:
                    files = info.libraries.get(slice_id, depset()).to_list()
                    matches = [file for file in files if file.basename == file_name]
                    if len(matches) != 1:
                        fail("{}: expected exactly one debug {} file for {} in slice {}; found {}".format(ctx.label, file_name, asset_id, slice_id, len(matches)))
                debug_assets.append({"id": asset_id, "file": file_name, "link_mode": "dynamic_bundled"})
            for slice_id in ctx.attr.slices:
                files = info.link_inputs.get(slice_id, depset()).to_list()
                if len(files) != 1:
                    fail("{}: expected exactly one link input for {} in slice {}; found {}".format(ctx.label, package_name, slice_id, len(files)))
                package_link_inputs[slice_id] = [files[0].path]
                link_inputs.extend(files)
                for asset_id, file_name in info.code_assets.items():
                    if asset_id in link_outputs[slice_id]:
                        fail("{}: duplicate link output for {} in slice {}".format(ctx.label, asset_id, slice_id))
                    link_outputs[slice_id][asset_id] = file_name
            packages[package_name] = {
                "version": info.package_version,
                "assets": assets,
                "debug_assets": debug_assets,
                "link_to": link_to,
                "link_inputs": package_link_inputs,
            }
        else:
            for asset_id, file_name in info.code_assets.items():
                for slice_id in ctx.attr.slices:
                    files = info.libraries.get(slice_id, depset()).to_list()
                    matches = [file for file in files if file.basename == file_name]
                    if len(matches) != 1:
                        fail("{}: expected exactly one {} file for {} in slice {}; found {}".format(ctx.label, file_name, asset_id, slice_id, len(matches)))
                assets.append({"id": asset_id, "file": file_name, "link_mode": "dynamic_bundled"})
            packages[package_name] = {
                "version": info.package_version,
                "assets": assets,
            }
    slice_order = [slice_id for slice_id in _ANDROID_HOOK_SLICE_ORDER if slice_id in ctx.attr.slices]
    if len(slice_order) != len(ctx.attr.slices):
        fail("{}: slices contain an unsupported Android architecture".format(ctx.label))
    slice_entries = [
        "{}:{}".format(json.encode(slice_id), ctx.attr.slices[slice_id])
        for slice_id in slice_order
    ]
    output = ctx.actions.declare_file(ctx.label.name + ".json")
    manifest = (
        '{"target_os":' + json.encode(ctx.attr.target_os) +
        ',"slices":{' + ", ".join(slice_entries) + "}" +
        ',"packages":' + json.encode(packages) + "}\n"
    )
    ctx.actions.write(output, manifest)
    link_toolchain = None
    if has_link_inputs:
        if ctx.attr.link_toolchain == None:
            fail("{}: link inputs require an Android C/C++ toolchain".format(ctx.label))
        toolchain_target = ctx.attr.link_toolchain
        if type(toolchain_target) == "list":
            if len(toolchain_target) != 1:
                fail("{}: expected one Android C/C++ toolchain provider".format(ctx.label))
            toolchain_target = toolchain_target[0]
        toolchain = toolchain_target[AndroidLinkToolchainInfo]
        link_toolchain = struct(
            compiler = toolchain.compiler,
            linker = toolchain.linker,
            archiver = toolchain.archiver,
            files = toolchain.files,
        )
    return [
        DefaultInfo(files = depset([output] + link_inputs)),
        FlutterHookOutputsInfo(
            target_os = ctx.attr.target_os,
            manifest = output,
            supplied_packages = [name for name, package in packages.items() if not package.get("empty", False)],
            link_inputs = depset(link_inputs),
            link_outputs = link_outputs,
            link_toolchain = link_toolchain,
        ),
    ]

flutter_hook_outputs = rule(
    implementation = _flutter_hook_outputs_impl,
    doc = "Generates one platform's native-output manifest from package recipes.",
    attrs = {
        "contributions": attr.label_keyed_string_dict(providers = [FlutterNativeInfo], doc = "flutter_native_contribution targets, each mapped to its package name. Contributions whose platform differs from `target_os` are skipped."),
        "slices": attr.string_dict(doc = "Slice id -> hooks protocol code configuration JSON."),
        "versions": attr.string_dict(doc = "Package name -> resolved package version."),
        "link_hook_packages": attr.string_dict(doc = "Package names that provide hook/link.dart."),
        "link_toolchain": attr.label(
            cfg = android_assets_platform_transition,
            providers = [AndroidLinkToolchainInfo],
            doc = "Android NDK tools for link hooks, required when there are link inputs. The plugin hub sets it; the provider it requires is not public.",
        ),
        "target_os": attr.string(mandatory = True, values = PLATFORMS, doc = "Target OS represented by the outputs."),
    },
)
