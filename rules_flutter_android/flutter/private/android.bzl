"""Android manifest and asset-path helpers used by composed app targets."""

load("@bazel_skylib//rules:common_settings.bzl", "BuildSettingInfo")
load("@rules_android//providers:providers.bzl", "AndroidBinaryNativeLibsInfo", "ApkInfo")
load("@rules_flutter_core//flutter:composition.bzl", "FlutterArtifactInfo", "FlutterPubspecInfo")
load("@rules_flutter_core//flutter:defs.bzl", "FlutterRunSourcesInfo")
load("//flutter:abis.bzl", "ABIS")
load("//flutter/private:abis.bzl", "bazel_platform")

visibility(["//flutter"])
_ANDROID_DEFAULT_PLATFORM = bazel_platform(ABIS.keys()[0])

def _android_neutral_transition_impl(_settings, _attr):
    return {
        "//command_line_option:Android configuration distinguisher": "main",
        "//command_line_option:android_compiler": None,
        "//command_line_option:android_platforms": [],
        "//command_line_option:compiler": None,
        "//command_line_option:dynamic_mode": "default",
        "//command_line_option:platforms": ["@platforms//host:host"],
    }

android_neutral_transition = transition(
    implementation = _android_neutral_transition_impl,
    inputs = [],
    outputs = [
        "//command_line_option:Android configuration distinguisher",
        "//command_line_option:android_compiler",
        "//command_line_option:android_platforms",
        "//command_line_option:compiler",
        "//command_line_option:dynamic_mode",
        "//command_line_option:platforms",
    ],
)

def _android_assets_platform_transition_impl(settings, _attr):
    android_platforms = settings["//command_line_option:android_platforms"]
    platforms = android_platforms[:1] if android_platforms else [_ANDROID_DEFAULT_PLATFORM]
    return {"//command_line_option:platforms": platforms}

android_assets_platform_transition = transition(
    implementation = _android_assets_platform_transition_impl,
    inputs = ["//command_line_option:android_platforms"],
    outputs = ["//command_line_option:platforms"],
)

_KernelFreeBundleInfo = provider(
    doc = "Marks a kernel-free Flutter asset tree and carries the kernel removed from it.",
    fields = {"kernel": "File: the debug JIT kernel, or None in release."},
)

def _inputs_bundle_impl(ctx):
    (core,) = ctx.attr.core
    artifact = core[FlutterArtifactInfo]
    src = artifact.kernel_free_assets if ctx.attr.kernel_free else artifact.assets
    out = ctx.actions.declare_directory(ctx.label.name + "/flutter_assets")
    ctx.actions.run_shell(
        outputs = [out],
        inputs = [src],
        command = 'mkdir -p "{out}" && cp -RL "{src}"/. "{out}"/'.format(out = out.path, src = src.path),
        mnemonic = "FlutterAssetCopy",
        progress_message = "Copying the Flutter assets of %{label}",
    )
    result = [DefaultInfo(files = depset([out]))]
    if ctx.attr.kernel_free:
        result.append(_KernelFreeBundleInfo(kernel = artifact.kernel))
    if FlutterRunSourcesInfo in core:
        result.append(core[FlutterRunSourcesInfo])
    return result

_inputs_bundle = rule(
    implementation = _inputs_bundle_impl,
    doc = "Copies the full Flutter asset tree, or its kernel-free form, under this target's name.",
    attrs = {
        "core": attr.label(mandatory = True, providers = [FlutterArtifactInfo], cfg = android_assets_platform_transition),
        "kernel_free": attr.bool(),
    },
)

# Keep the private binding so this remains a rule kind, not a macro or alias.
flutter_android_assets = _inputs_bundle

_ANDROID_SDK_TOOLCHAIN = Label("@rules_android//toolchains/android_sdk:toolchain_type")

def _flutter_android_kernel_overlay_impl(ctx):
    apk_info = ctx.attr.binary[ApkInfo]
    signed = ctx.outputs.signed_apk
    unsigned = ctx.outputs.unsigned_apk
    deploy_jar = ctx.outputs.deploy_jar
    mode = ctx.attr._mode[BuildSettingInfo].value
    (kernel_free_bundle,) = ctx.attr.kernel_free_bundle
    if _KernelFreeBundleInfo not in kernel_free_bundle:
        fail("{}: kernel_free_bundle must name a flutter_android_inputs `<inputs>_kernel_free_bundle` target, got {}".format(ctx.label, kernel_free_bundle.label))
    signing_outputs = []

    if mode == "release":
        ctx.actions.symlink(output = signed, target_file = apk_info.signed_apk)
        ctx.actions.symlink(output = unsigned, target_file = apk_info.unsigned_apk)
        ctx.actions.symlink(output = deploy_jar, target_file = apk_info.deploy_jar)
    else:
        kernel = kernel_free_bundle[_KernelFreeBundleInfo].kernel

        sdk = ctx.toolchains[_ANDROID_SDK_TOOLCHAIN].android_sdk_info
        aligned = ctx.actions.declare_file(ctx.label.name + ".aligned.apk")
        ctx.actions.run_shell(
            inputs = [apk_info.unsigned_apk, kernel, ctx.file._add_kernel],
            outputs = [unsigned],
            command = 'exec python3 "$@"',
            arguments = [ctx.file._add_kernel.path, apk_info.unsigned_apk.path, kernel.path, unsigned.path],
            mnemonic = "FlutterApkKernelOverlay",
            progress_message = "Adding the Flutter kernel to %{label}",
        )
        ctx.actions.run(
            executable = sdk.zip_align,
            inputs = [unsigned],
            outputs = [aligned],
            arguments = ["-P", "16", str(ctx.attr.zipalign_alignment), unsigned.path, aligned.path],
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
            "--v1-signing-enabled",
            str(ctx.fragments.android.apk_signing_method_v1).lower(),
            "--v1-signer-name",
            "CERT",
            "--v2-signing-enabled",
            str(ctx.fragments.android.apk_signing_method_v2).lower(),
        ])
        signing_outputs = [signed]
        if ctx.fragments.android.apk_signing_method_v4 != None:
            signing_args.extend(["--v4-signing-enabled", str(ctx.fragments.android.apk_signing_method_v4).lower()])
            if ctx.fragments.android.apk_signing_method_v4:
                idsig = ctx.actions.declare_file(signed.basename + ".idsig")
                signing_outputs.append(idsig)
        if ctx.attr.key_rotation_min_sdk:
            signing_args.extend(["--rotation-min-sdk-version", ctx.attr.key_rotation_min_sdk])
        signing_args.extend(["--out", signed.path, aligned.path])
        ctx.actions.run(
            executable = sdk.apk_signer,
            inputs = signing_inputs,
            outputs = signing_outputs,
            arguments = signing_args,
            mnemonic = "ApkSignerTool",
            progress_message = "Signing %{label}",
        )
        ctx.actions.symlink(output = deploy_jar, target_file = apk_info.deploy_jar)

    return [
        DefaultInfo(files = depset([signed, unsigned, deploy_jar] + (signing_outputs[1:] if mode != "release" else []))),
        ApkInfo(
            signed_apk = signed,
            unsigned_apk = unsigned,
            deploy_jar = apk_info.deploy_jar,
            coverage_metadata = apk_info.coverage_metadata,
            signing_keys = apk_info.signing_keys,
            signing_lineage = apk_info.signing_lineage,
            signing_min_v3_rotation_api_version = apk_info.signing_min_v3_rotation_api_version,
            keystore = apk_info.keystore,
        ),
        ctx.attr.binary[AndroidBinaryNativeLibsInfo],
        ctx.attr.binary[OutputGroupInfo],
    ]

flutter_android_kernel_overlay = rule(
    implementation = _flutter_android_kernel_overlay_impl,
    doc = "Adds the Flutter JIT kernel to a kernel-free Android APK.",
    attrs = {
        "binary": attr.label(
            mandatory = True,
            providers = [ApkInfo, AndroidBinaryNativeLibsInfo],
            doc = "The stock `android_binary` that packages `kernel_free_bundle` as its assets. Its unsigned APK receives the kernel.",
        ),
        "kernel_free_bundle": attr.label(
            mandatory = True,
            cfg = android_assets_platform_transition,
            doc = "The `<inputs>_kernel_free_bundle` target of a `flutter_android_inputs` call. Supplies the debug kernel.",
        ),
        "debug_key": attr.label(
            default = Label("@rules_android//tools/android:debug_keystore"),
            allow_single_file = True,
            cfg = "exec",
            doc = "Keystore that signs the debug APK when `debug_signing_keys` is empty. Pass the binary's value.",
        ),
        "debug_signing_keys": attr.label_list(
            allow_files = True,
            doc = "Keystores that sign the debug APK, in signer order. Pass the binary's value.",
        ),
        "debug_signing_lineage_file": attr.label(
            allow_single_file = True,
            doc = "Signing certificate lineage for key rotation. Pass the binary's value.",
        ),
        "key_rotation_min_sdk": attr.string(doc = "Minimum SDK version for key rotation. Pass the binary's value."),
        "zipalign_alignment": attr.int(default = 4, doc = "Alignment of uncompressed entries in the final APK. Pass the binary's value."),
        "_mode": attr.label(default = Label("@rules_flutter_core//flutter:mode"), providers = [BuildSettingInfo]),
        "_add_kernel": attr.label(
            default = "//flutter/private:add_kernel_to_apk.py",
            allow_single_file = True,
        ),
    },
    outputs = {
        "signed_apk": "%{name}.apk",
        "unsigned_apk": "%{name}_unsigned.apk",
        "deploy_jar": "%{name}_deploy.jar",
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
        "manifest": attr.label(allow_single_file = [".xml"], mandatory = True, doc = "The app's AndroidManifest.xml. The output copies it with the pubspec's build name and build number written as the version. It must not declare `android:versionCode` or `android:versionName`."),
        "pubspec": attr.label(mandatory = True, providers = [FlutterPubspecInfo], doc = "A flutter_pubspec target. Its build name and build number become the manifest's version."),
        "_injector": attr.label(
            default = "//flutter/private:inject_version.py",
            allow_single_file = True,
        ),
    },
)

# buildifier: disable=unnamed-macro
def flutter_assets_dir(assets):
    """Returns the android_binary assets_dir value for an asset directory target.

    Args:
      assets: A label, or a relative label string, of a `flutter_assets` target, or of
        the `<name>_bundle` or `<name>_kernel_free_bundle` target of
        `flutter_android_inputs`. Pass that target itself, not a filegroup or alias
        that forwards it.

    Returns:
      The `<package>/<name>` path of that target. Targets in another repository get
      an `external/<repository>` prefix.
    """
    label = native.package_relative_label(assets)
    return "/".join([
        component
        for component in [label.workspace_root, label.package, label.name]
        if component
    ])
