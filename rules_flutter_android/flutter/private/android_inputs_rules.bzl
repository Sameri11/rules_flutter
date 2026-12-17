"""The Android inputs of a flutter_core artifact, one split per Android ABI.

`flutter_android_inputs` declares the android_library a consumer lists in its
android_binary deps. Each configured split reads its ABI from the Bazel platform,
takes the AOT library from core, the engine libraries from this ruleset's
Android-owned selection, and the plugin repository's libraries for that ABI.
The libraries reach the APK through CcInfo, not through a jar the app wraps.
If a split is analyzed without an Android platform, it yields a placeholder so
graph queries and `--nobuild` analysis can proceed; building the placeholder
fails with a clear diagnostic.
"""

load("@bazel_skylib//rules:common_settings.bzl", "BuildSettingInfo")
load("@rules_android//providers:providers.bzl", "AndroidCcLinkParamsInfo", "AndroidIdeInfo", "AndroidIdlInfo", "AndroidLibraryAarInfo", "AndroidLibraryResourceClassJarProvider", "AndroidLintRulesInfo", "AndroidNativeLibsInfo", "BaselineProfileProvider", "DataBindingV2Info", "StarlarkAndroidResourcesInfo")
load("@rules_android//rules:rules.bzl", "android_library")
load("@rules_cc//cc:find_cc_toolchain.bzl", "find_cpp_toolchain", "use_cc_toolchain")
load("@rules_cc//cc/common:cc_common.bzl", "cc_common")
load("@rules_cc//cc/common:cc_info.bzl", "CcInfo")
load("@rules_flutter_core//flutter:composition.bzl", "FlutterArtifactInfo", "FlutterCoreInfo")
load("@rules_flutter_core//flutter/private:hook_packages.bzl", "FlutterHookOutputsInfo")
load("@rules_java//java:defs.bzl", "java_import")
load("@rules_java//java/common:java_info.bzl", "JavaInfo")
load("@rules_java//java/common:proguard_spec_info.bzl", "ProguardSpecInfo")
load("//flutter:abis.bzl", "ABIS", "ABI_PLATFORM_ATTRS", "abi_from_platform")
load(":android.bzl", "android_assets_platform_transition", "flutter_android_assets")
load(":embedding.bzl", "ANNOTATION_JVM", "flutter_embedding_deps")
load(":maven_identity.bzl", "check_flutter_maven_repository", "flutter_maven_repository")
load(":native_files.bzl", "FlutterNativeFilesByAbiInfo")

visibility(["//flutter/...", "//tests/..."])

# The registrant of an app without plugins: an empty GeneratedPluginRegistrant.
_EMPTY_REGISTRANT = Label("//flutter/private:registrant/GeneratedPluginRegistrant.java")

_NO_ABI_MESSAGE = "ERROR: {} has no Android ABI, so it packages no native libraries. Set --android_platforms to the Android platforms to build."

FlutterSplitNativeInfo = provider(
    doc = "One split's native libraries, as its _split_native target packages them.",
    fields = {
        "abi": "str: the split's ABI, or None where the configuration is not an Android split.",
        "mode": "str: the core's mode, release or debug; None without an ABI.",
        "libraries": "list[File]: each library the split packages, under its basename.",
    },
)

WorkspacePluginTargetsInfo = provider(
    doc = "Root and workspace-member Android plugin targets.",
    fields = ["members", "root"],
)

# Providers consumed from Android library deps/exports. Keep dex info out:
# the Android dex aspect supplies it independently.
_ANDROID_PLUGIN_PROVIDERS = [
    AndroidCcLinkParamsInfo,
    AndroidIdlInfo,
    AndroidIdeInfo,
    AndroidLibraryAarInfo,
    AndroidLibraryResourceClassJarProvider,
    AndroidLintRulesInfo,
    AndroidNativeLibsInfo,
    BaselineProfileProvider,
    CcInfo,
    DataBindingV2Info,
    DefaultInfo,
    InstrumentedFilesInfo,
    OutputGroupInfo,
    ProguardSpecInfo,
    StarlarkAndroidResourcesInfo,
]

def _workspace_plugin_targets_impl(ctx):
    members = {}
    for i, path in enumerate(ctx.attr.member_paths):
        members[path] = struct(
            registrant = ctx.attr.member_registrants[i],
            native_files = ctx.attr.member_native_files[i],
        )
    return [WorkspacePluginTargetsInfo(
        members = members,
        root = struct(
            registrant = ctx.attr.root_registrant,
            native_files = ctx.attr.root_native_files,
        ),
    )]

workspace_plugin_targets = rule(
    implementation = _workspace_plugin_targets_impl,
    attrs = {
        "member_paths": attr.string_list(),
        "member_registrants": attr.label_list(),
        "member_native_files": attr.label_list(),
        "root_registrant": attr.label(mandatory = True),
        "root_native_files": attr.label(mandatory = True),
        "exports": attr.label_list(),
    },
)

def _select_workspace_plugins_impl(ctx):
    core_target = ctx.attr.core
    if type(core_target) == "list":
        if len(core_target) != 1:
            fail("{}: expected one configured Flutter core target, got {}".format(ctx.label, len(core_target)))
        core_target = core_target[0]
    info = core_target[FlutterCoreInfo]
    workspace = ctx.attr.workspace[WorkspacePluginTargetsInfo]
    selected = workspace.members.get(info.workspace_path, workspace.root)
    registrant = selected.registrant
    providers = [registrant[JavaInfo]]
    for provider in _ANDROID_PLUGIN_PROVIDERS:
        if provider in registrant:
            providers.append(registrant[provider])
    providers.append(selected.native_files[FlutterNativeFilesByAbiInfo])
    return providers

select_workspace_plugins = rule(
    implementation = _select_workspace_plugins_impl,
    attrs = {
        "core": attr.label(
            mandatory = True,
            providers = [FlutterCoreInfo],
            cfg = android_assets_platform_transition,
        ),
        "workspace": attr.label(mandatory = True, providers = [WorkspacePluginTargetsInfo]),
        "exports": attr.label_list(),
    },
)

def _split_providers(ctx, cc_toolchain, libraries, split):
    feature_configuration = cc_common.configure_features(
        ctx = ctx,
        cc_toolchain = cc_toolchain,
        requested_features = ctx.features,
        unsupported_features = ctx.disabled_features,
    )
    linker_input = cc_common.create_linker_input(
        owner = ctx.label,
        libraries = depset([
            cc_common.create_library_to_link(
                actions = ctx.actions,
                cc_toolchain = cc_toolchain,
                feature_configuration = feature_configuration,
                dynamic_library = f,
            )
            for f in libraries
        ]),
    )
    return [
        DefaultInfo(files = depset(libraries)),
        CcInfo(linking_context = cc_common.create_linking_context(
            linker_inputs = depset([linker_input]),
        )),
        split,
    ]


def _split_native_impl(ctx):
    cc_toolchain = find_cpp_toolchain(ctx)
    abi = abi_from_platform(ctx)

    if abi == None:
        # Analysed without an Android platform. Nothing is packaged: the
        # placeholder's action fails, so an APK build stops here with the
        # message and the graph still loads for `--nobuild` and `cquery`.
        placeholder = ctx.actions.declare_file(ctx.label.name + "/libunconfigured.so")
        ctx.actions.run_shell(
            outputs = [placeholder],
            command = "echo '{}' >&2; exit 1".format(_NO_ABI_MESSAGE.format(ctx.label)),
            mnemonic = "FlutterSplitNoAbi",
            progress_message = "Failing %{label}: no Android ABI",
        )
        return _split_providers(
            ctx,
            cc_toolchain,
            [placeholder],
            FlutterSplitNativeInfo(abi = None, mode = None, libraries = []),
        )

    # The platform names a CPU that Flutter does not build for, such as x86.
    if abi not in ABIS:
        fail("{}: the Android platform is {}, which Flutter has no ABI for. Supported ABIs: {}.".format(
            ctx.label,
            abi,
            sorted(ABIS),
        ))

    mode = ctx.attr._mode[BuildSettingInfo].value
    compilation_mode = ctx.var["COMPILATION_MODE"]
    if mode == "release" and compilation_mode != "opt":
        fail("{}: mode=release needs -c opt, but this build is -c {}. Build with -c opt, or build debug with --@rules_flutter_core//flutter:mode=debug.".format(
            ctx.label,
            compilation_mode,
        ))

    core_target = ctx.attr.core
    if type(core_target) == "list":
        if len(core_target) != 1:
            fail("{}: expected one configured Flutter core target, got {}".format(ctx.label, len(core_target)))
        core_target = core_target[0]
    info = core_target[FlutterArtifactInfo]

    libraries = []
    if info.aot != None:
        libraries.append(info.aot)

    # The engine is stripped here, as the engine jar was, so the APK carries
    # the same bytes the jar carried.
    for f in ctx.files.engine_libs:
        stripped = ctx.actions.declare_file("{}/{}".format(ctx.label.name, f.basename))
        ctx.actions.run(
            executable = cc_toolchain.strip_executable,
            arguments = ["--strip-unneeded", "-o", stripped.path, f.path],
            inputs = [f],
            tools = cc_toolchain.all_files,
            outputs = [stripped],
            mnemonic = "FlutterEngineStrip",
            progress_message = "Stripping " + f.basename + " for %{label}",
        )
        libraries.append(stripped)

    if ctx.attr.native_files != None:
        project = ctx.attr.native_files[FlutterNativeFilesByAbiInfo]
        if abi not in project.files:
            fail("{}: this split builds {}, but the plugin repository declares {}. Add {} to plugins.project(abis).".format(
                ctx.label,
                abi,
                sorted(project.files),
                abi,
            ))
        libraries.extend(project.files[abi].to_list())

    if ctx.attr.native_hooks != None and mode == "release":
        hook_target = ctx.attr.native_hooks
        if type(hook_target) == "list":
            if len(hook_target) != 1:
                fail("{}: expected one native hook action, got {}".format(ctx.label, len(hook_target)))
            hook_target = hook_target[0]
        if FlutterHookOutputsInfo in hook_target:
            hook_outputs = hook_target[FlutterHookOutputsInfo]
            if abi in hook_outputs.link_outputs:
                slice_ids = hook_outputs.link_outputs.keys()
                slice_index = slice_ids.index(abi)
                expected = hook_outputs.link_outputs[abi]
                group = hook_target[OutputGroupInfo]
                linked = [
                    file
                    for file in group.native_link_outputs.to_list()
                    if "/slice_{}/".format(slice_index) in file.path
                ]
                if len(linked) != len(expected):
                    fail("{}: expected {} linked native outputs for {}, found {}.".format(
                        ctx.label,
                        len(expected),
                        abi,
                        len(linked),
                    ))
                libraries.extend(linked)

    seen = {}
    for f in libraries:
        if f.basename in seen:
            fail("{}: two libraries are named {} in the {} split; the APK would carry one of them.".format(
                ctx.label,
                f.basename,
                abi,
            ))
        seen[f.basename] = f

    return _split_providers(
        ctx,
        cc_toolchain,
        libraries,
        FlutterSplitNativeInfo(abi = abi, mode = mode, libraries = libraries),
    )

_split_native = rule(
    implementation = _split_native_impl,
    doc = """One Android split's native libraries, packaged through CcInfo.

Listed in an android_binary's deps, so each split analyses under its own
platform. The ABI comes from that platform.""",
    attrs = dict(
        {
            "core": attr.label(
                mandatory = True,
                providers = [FlutterArtifactInfo],
                doc = "The flutter_core target, configured for this split.",
            ),
            "engine_libs": attr.label_list(
                allow_files = True,
                default = [Label("//flutter:engine_libs")],
                doc = "The Android ruleset's ABI-and-mode-selected engine libraries.",
            ),
            "native_files": attr.label(
                providers = [FlutterNativeFilesByAbiInfo],
                doc = "The plugin repository's flutter_native_files_by_abi. None for an app without plugins.",
            ),
            "native_hooks": attr.label(
                cfg = android_assets_platform_transition,
                doc = "The core's single manifest and link-output action.",
            ),
            "_mode": attr.label(
                default = Label("@rules_flutter_core//flutter:mode"),
                providers = [BuildSettingInfo],
            ),
        },
        **ABI_PLATFORM_ATTRS
    ),
    fragments = ["cpp"],
    toolchains = use_cc_toolchain(),
)

def flutter_android_inputs(name, core, plugins, maven_repo = None, tags = [], visibility = None):
    """Declares a flutter_core artifact's Android inputs as the target `<name>`.

    The consumer lists `<name>` in its android_binary deps. It exports the
    registrant, the embedding and the split's native libraries, so those reach
    the APK with no second dep. Nothing here names an ABI: each split reads its
    ABI from the platform it is built for.

    Args:
      name: the target a consumer lists. Also the prefix of `<name>_registrant`,
        `<name>_embedding`, `<name>_native`, `<name>_bundle`,
        `<name>_kernel_free_bundle` and `<name>_pubspec`, the core's pubspec alias.
      core: the flutter_core target. Its split is selected by the platform.
      plugins: the plugin repository, e.g. `"@flutter_plugins"`, or None for an
        app without plugins.
      maven_repo: optional Maven repository label. With plugins it defaults to
        that project's repository; without plugins it defaults to `@flutter_maven`.
      tags: tags for `<name>`. Each helper gets them plus `manual`.
      visibility: for `<name>`, `<name>_native`, `<name>_bundle`,
        `<name>_kernel_free_bundle` and `<name>_pubspec`, which a consumer
        in another package names.
    """
    tags = tags or []
    if plugins != None and not plugins.startswith("@"):
        fail("flutter_android_inputs {}: plugins must be a repository label such as \"@flutter_plugins\", or None; got {}.".format(
            name,
            repr(plugins),
        ))

    plugin_registrant = plugins + "//:generated_plugin_registrant" if plugins else None
    plugin_native_files = plugins + "//:flutter_native_files_by_abi" if plugins else None
    if plugins:
        select_workspace_plugins(
            name = name + "_plugin_subset",
            core = core,
            workspace = plugins + "//:workspace_plugin_targets",
            tags = tags + ["manual"] if "manual" not in tags else tags,
            exports = [plugins + "//:workspace_plugin_targets"],
        )
        plugin_registrant = ":" + name + "_plugin_subset"
        plugin_native_files = ":" + name + "_plugin_subset"

    # The caller's tags reach the helpers too, so a tag such as no-remote-cache
    # applies to the whole target set.
    helper_tags = tags if "manual" in tags else tags + ["manual"]

    if plugins:
        native.alias(
            name = name + "_maven_repository",
            actual = plugins + "//:maven_repository",
            tags = helper_tags,
            visibility = visibility,
        )
        embedding_deps = [plugins + "//:flutter_embedding_deps"]
        if maven_repo == None:
            validation = []
        else:
            check_flutter_maven_repository(
                name = name + "_maven_repo_check",
                project = plugins + "//:maven_repository",
                maven_repo = maven_repo + "//:pin",
                tags = helper_tags,
            )
            validation = [":" + name + "_maven_repo_check"]
    else:
        maven_repo = maven_repo or "@flutter_maven"
        flutter_maven_repository(
            name = name + "_maven_repository",
            maven_repo = maven_repo + "//:pin",
            visibility = visibility,
            tags = helper_tags,
        )
        embedding_deps = flutter_embedding_deps(maven_repo)
        validation = []

    java_import(
        name = name + "_embedding",
        jars = [Label("//flutter:embedding_jar")],
        deps = embedding_deps,
        tags = helper_tags,
    )

    # An alias to the core package's pubspec, not a rule over the core: the
    # binary's version read must not analyze the core's AOT outputs.
    native.alias(
        name = name + "_pubspec",
        actual = native.package_relative_label(core).same_package_label("pubspec"),
        tags = helper_tags,
        visibility = visibility,
    )

    if plugins:
        android_library(
            name = name + "_registrant",
            exports = [plugin_registrant],
            tags = helper_tags,
        )
    else:
        android_library(
            name = name + "_registrant",
            srcs = [_EMPTY_REGISTRANT],
            deps = [
                ":" + name + "_embedding",
                maven_repo + ANNOTATION_JVM,
            ],
            tags = helper_tags,
        )

    core_label = native.package_relative_label(core)
    _split_native(
        name = name + "_native",
        core = core,
        native_files = plugin_native_files,
        native_hooks = core_label.same_package_label(core_label.name + "_android_assets_action"),
        tags = helper_tags,
        # Split-native inputs exist only in Android split configurations.
        target_compatible_with = [Label("@platforms//os:android")],
        visibility = visibility,
    )

    flutter_android_assets(
        name = name + "_bundle",
        core = core,
        tags = helper_tags,
        visibility = visibility,
    )
    flutter_android_assets(
        name = name + "_kernel_free_bundle",
        core = core,
        kernel_free = True,
        tags = helper_tags,
        visibility = visibility,
    )

    # The engine's keep rules. They apply only to a binary that shrinks, so a
    # binary that sets no proguard_specs is unaffected.
    android_library(
        name = name,
        exports = [
            ":" + name + "_registrant",
            ":" + name + "_embedding",
            ":" + name + "_native",
        ] + embedding_deps + validation,
        proguard_specs = [Label("//flutter/private:engine_keep.pro")],
        tags = tags,
        visibility = visibility,
    )
