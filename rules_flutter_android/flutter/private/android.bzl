"""Android manifest and asset-path helpers used by composed app targets."""
load("@rules_android//providers:providers.bzl", "ApkInfo")

load("@rules_flutter_core//flutter:composition.bzl", "FlutterArtifactInfo", "FlutterPubspecInfo")
load("@rules_flutter_core//flutter:defs.bzl", "FlutterRunSourcesInfo")
load("//flutter:abis.bzl", "ABIS")
load("//flutter/private:abis.bzl", "bazel_platform")

visibility(["//flutter"])
_ANDROID_DEFAULT_PLATFORM = bazel_platform(ABIS.keys()[0])

def _android_assets_platform_transition_impl(settings, _attr):
    android_platforms = settings["//command_line_option:android_platforms"]
    platforms = android_platforms[:1] if android_platforms else [_ANDROID_DEFAULT_PLATFORM]
    return {"//command_line_option:platforms": platforms}

android_assets_platform_transition = transition(
    implementation = _android_assets_platform_transition_impl,
    inputs = ["//command_line_option:android_platforms"],
    outputs = ["//command_line_option:platforms"],
)

def _inputs_bundle_impl(ctx):
    (core,) = ctx.attr.core
    artifact = core[FlutterArtifactInfo]
    src = artifact.kernel_free_assets
    out = ctx.actions.declare_directory(ctx.label.name + "/flutter_assets")
    ctx.actions.run_shell(
        outputs = [out],
        inputs = [src],
        command = 'mkdir -p "{out}" && cp -RL "{src}"/. "{out}"/'.format(out = out.path, src = src.path),
        mnemonic = "FlutterAssetCopy",
        progress_message = "Copying the Flutter assets of %{label}",
    )
    return [
        DefaultInfo(files = depset([out])),
        OutputGroupInfo(kernel = depset([artifact.kernel]) if artifact.kernel != None else depset()),
    ] + ([core[FlutterRunSourcesInfo]] if FlutterRunSourcesInfo in core else [])

_inputs_bundle = rule(
    implementation = _inputs_bundle_impl,
    doc = "The core's flutter_assets tree, copied under this target's name.",
    attrs = {
        "core": attr.label(mandatory = True, providers = [FlutterArtifactInfo], cfg = android_assets_platform_transition),
    },
)

# Keep the private binding so this remains a rule kind, not a macro or alias.
flutter_android_assets = _inputs_bundle

_ANDROID_SDK_TOOLCHAIN = Label("@rules_android//toolchains/android_sdk:toolchain_type")

def _flutter_android_apk_overlay_impl(ctx):
    kernels = ctx.attr.bundle[OutputGroupInfo].kernel.to_list()
    if len(kernels) != 1:
        fail("{}: APK kernel overlay requires exactly one debug kernel".format(ctx.label))
    sdk = ctx.toolchains[_ANDROID_SDK_TOOLCHAIN].android_sdk_info
    appended = ctx.actions.declare_file(ctx.label.name + ".appended.apk")
    aligned = ctx.actions.declare_file(ctx.label.name + ".aligned.apk")
    signed = ctx.actions.declare_file(ctx.label.name + ".apk")
    ctx.actions.run_shell(
        inputs = [ctx.file.apk, kernels[0]],
        outputs = [appended],
        env = {
            "APK_INPUT": ctx.file.apk.path,
            "KERNEL_INPUT": kernels[0].path,
            "APK_OUTPUT": appended.path,
        },
        command = "python3 -c 'import os, shutil, zipfile; shutil.copyfile(os.environ[\"APK_INPUT\"], os.environ[\"APK_OUTPUT\"]); z=zipfile.ZipFile(os.environ[\"APK_OUTPUT\"], \"a\"); z.write(os.environ[\"KERNEL_INPUT\"], \"assets/flutter_assets/kernel_blob.bin\", compress_type=zipfile.ZIP_STORED); z.close()'",
        mnemonic = "FlutterApkKernelOverlay",
        progress_message = "Adding the Flutter kernel to %{label}",
    )
    ctx.actions.run(
        executable = sdk.zip_align,
        inputs = [appended],
        outputs = [aligned],
        arguments = ["-P", "16", "4", appended.path, aligned.path],
        mnemonic = "AndroidZipAlign",
        progress_message = "Zipaligning %{label}",
    )
    signing_keys = ctx.files.debug_signing_keys or ([ctx.file.debug_key] if ctx.file.debug_key else [])
    signing_inputs = [aligned] + signing_keys
    signing_args = ["sign", "--alignment-preserved", "true"]
    if ctx.file.debug_signing_lineage_file:
        signing_inputs.append(ctx.file.debug_signing_lineage_file)
        signing_args.extend(["--lineage", ctx.file.debug_signing_lineage_file.path])
    for index, key in enumerate(signing_keys):
        if index:
            signing_args.append("--next-signer")
        signing_args.extend(["--ks", key.path, "--ks-pass", "pass:android"])
    signing_args.extend([
        "--v1-signing-enabled", str(ctx.fragments.android.apk_signing_method_v1).lower(),
        "--v2-signing-enabled", str(ctx.fragments.android.apk_signing_method_v2).lower(),
    ])
    if ctx.fragments.android.apk_signing_method_v4 != None:
        signing_args.extend(["--v4-signing-enabled", str(ctx.fragments.android.apk_signing_method_v4).lower()])
    if ctx.attr.key_rotation_min_sdk:
        signing_args.extend(["--rotation-min-sdk-version", ctx.attr.key_rotation_min_sdk])
    signing_args.extend(["--out", signed.path, aligned.path])
    ctx.actions.run(
        executable = sdk.apk_signer,
        inputs = signing_inputs,
        outputs = [signed],
        arguments = signing_args,
        mnemonic = "ApkSignerTool",
        progress_message = "Signing %{label}",
    )
    apk_info = ctx.attr.binary[ApkInfo]
    binary_outputs = ctx.attr.binary[DefaultInfo].files.to_list()
    binary_files = [f for f in binary_outputs if f.basename in [
        ctx.attr.binary.label.name + "_deploy.jar",
        ctx.attr.binary.label.name + "_unsigned.apk",
    ]]
    return [
        DefaultInfo(files = depset([signed] + binary_files)),
        ApkInfo(
            signed_apk = signed,
            unsigned_apk = apk_info.unsigned_apk,
            deploy_jar = apk_info.deploy_jar,
            coverage_metadata = apk_info.coverage_metadata,
            signing_keys = apk_info.signing_keys,
            signing_lineage = apk_info.signing_lineage,
            signing_min_v3_rotation_api_version = apk_info.signing_min_v3_rotation_api_version,
            keystore = apk_info.keystore,
        ),
    ]

flutter_android_apk_overlay = rule(
    implementation = _flutter_android_apk_overlay_impl,
    attrs = {
        "apk": attr.label(mandatory = True, allow_single_file = [".apk"]),
        "bundle": attr.label(mandatory = True),
        "binary": attr.label(mandatory = True),
        "debug_key": attr.label(
            default = Label("@rules_android//tools/android:debug_keystore"),
            allow_single_file = True,
            cfg = "exec",
        ),
        "debug_signing_keys": attr.label_list(allow_files = True),
        "debug_signing_lineage_file": attr.label(allow_single_file = True),
        "key_rotation_min_sdk": attr.string(),
    },
    toolchains = [_ANDROID_SDK_TOOLCHAIN],
    fragments = ["android"],
)

def _flutter_android_manifest_impl(ctx):
    out = ctx.actions.declare_file(ctx.label.name + "/AndroidManifest.xml")
    args = ctx.actions.args()
    pubspec = ctx.attr.pubspec[FlutterPubspecInfo]
    args.add(ctx.file._injector)
    args.add("--version-name", pubspec.build_name)
    args.add("--version-code", pubspec.build_number)
    args.add("--manifest", ctx.file.manifest)
    args.add("--out", out)
    ctx.actions.run_shell(
        command = 'exec python3 "$@"',
        arguments = [args],
        inputs = [
            pubspec.build_name,
            pubspec.build_number,
            ctx.file.manifest,
            ctx.file._injector,
        ],
        outputs = [out],
        mnemonic = "FlutterAndroidManifest",
        progress_message = "Injecting pubspec version into AndroidManifest %{label}",
    )
    return [DefaultInfo(files = depset([out]))]

flutter_android_manifest = rule(
    implementation = _flutter_android_manifest_impl,
    doc = "Injects pubspec version facts into an Android manifest.",
    attrs = {
        "manifest": attr.label(allow_single_file = [".xml"], mandatory = True),
        "pubspec": attr.label(mandatory = True, providers = [FlutterPubspecInfo]),
        "_injector": attr.label(
            default = "//flutter/private:inject_version.py",
            allow_single_file = True,
        ),
    },
)

# buildifier: disable=unnamed-macro
def flutter_assets_dir(assets):
    """Returns android_binary's assets_dir for a flutter_assets target."""
    label = native.package_relative_label(assets)
    return "/".join([
        component
        for component in [label.workspace_root, label.package, label.name]
        if component
    ])
