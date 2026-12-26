#!/usr/bin/env python3
"""Plant unsupported pubspec features and require the standalone action to reject them."""

import argparse
import pathlib
import subprocess


def planted(text, feature):
    marker = "flutter:\n"
    position = text.rfind(marker)
    if position < 0:
        raise RuntimeError("expected a top-level flutter: section in pubspec.yaml")
    if feature == "flavors-shader":
        addition = "  shaders:\n    - path: lib/rejection.frag\n      flavors: []\n"
    elif feature in ("flavors-asset", "transformers-asset", "filtered-absolute-asset"):
        asset_section = text.find("  assets:\n", position + len(marker))
        if feature == "filtered-absolute-asset":
            addition = "    - path: /invalid-asset.txt\n      platforms: [ios]\n"
        else:
            key = feature.removesuffix("-asset")
            addition = f"    - path: lib/\n      {key}: []\n"
        if asset_section >= 0:
            insert_at = asset_section + len("  assets:\n")
            return text[:insert_at] + addition + text[insert_at:]
        addition = "  assets:\n" + addition
    elif feature == "default-flavor":
        addition = "  default-flavor: standalone-rejection\n"
    else:
        addition = f"  {feature}: []\n"
    return text[: position + len(marker)] + addition + text[position + len(marker) :]


_OBJECTIVE_C_RECIPE = """plugins.package(
    name = "objective_c",
    bzl_file = "//bazel/flutter:objective_c.bzl",
)
"""


def without_recipe(text):
    if _OBJECTIVE_C_RECIPE not in text:
        raise RuntimeError("expected the objective_c recipe registration in config.MODULE.bazel")
    return text.replace(_OBJECTIVE_C_RECIPE, "")


def with_wrong_recipe_version(text):
    original = 'package_version = "3.5.0"'
    if original not in text:
        raise RuntimeError("expected the pinned sqlite3 recipe version")
    return text.replace(original, 'package_version = "0.0.0"', 1)


_UNCOVERED_ASSETS = """
flutter_standalone_assets(
    name = "standalone_rejection_hook",
    assets = ["assets/standalone-marker.txt"],
    package_config = "@standalone_mixed_pub//:project_package_config.json",
    path_deps = ["//:hook_package_srcs"],
    pub_srcs = ["@standalone_mixed_pub//:all"],
    pubspec = ":pubspec",
    shader_args = FLUTTER_ANDROID.shader_compiler_args,
    shader_targets = FLUTTER_ANDROID.shader_targets,
    target_os = "android",
)
"""


def with_uncovered_assets(text):
    return text + _UNCOVERED_ASSETS


def without_path_package_pubspecs(text):
    original = 'srcs = glob(["fixtures/parity_font_*/**"]),'
    replacement = 'srcs = glob(["fixtures/parity_font_*/**"], exclude = ["fixtures/parity_font_*/pubspec.yaml"]),'
    if original not in text:
        raise RuntimeError("expected parity_font_srcs to declare every path-package file")
    return text.replace(original, replacement)


def check(bazel, lockfile_mode, flags, target, plants, label, expected, clean_user_error=False):
    """Builds `target` with each `(path, plant)` applied; a missing path is created, then removed."""
    originals = {path: path.read_text() if path.exists() else None for path, _ in plants}
    created_dirs = []
    try:
        for path, plant in plants:
            if not path.parent.exists():
                path.parent.mkdir(parents=True)
                created_dirs.append(path.parent)
            path.write_text(plant(originals[path]))
        result = subprocess.run(
            [
                bazel,
                "build",
                f"--lockfile_mode={lockfile_mode}",
                "--sandbox_default_allow_network=false",
                *flags,
                target,
            ],
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
    finally:
        for path, original in originals.items():
            if original is None:
                path.unlink()
            else:
                path.write_text(original)
        for directory in reversed(created_dirs):
            directory.rmdir()
    if result.returncode == 0:
        raise SystemExit(f"{target}: standalone build unexpectedly succeeded")
    expected = (expected,) if isinstance(expected, str) else expected
    missing = [fragment for fragment in expected if fragment not in result.stdout]
    if missing:
        raise SystemExit(f"{target}: expected {missing!r}; build output:\n{result.stdout}")
    if clean_user_error and ("unexpected error:" in result.stdout or "#0 " in result.stdout):
        raise SystemExit(f"{target}: expected a concise user error; build output:\n{result.stdout}")
    print(f"{target} {label}: rejected with {expected}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bazel", default="bazel")
    parser.add_argument("--lockfile-mode", default="error")
    parser.add_argument("--version-only", action="store_true")
    parser.add_argument("bazel_flags", nargs="*")
    args = parser.parse_args()
    root = pathlib.Path.cwd()
    if root.name == "consumer":
        fixture = root / "standalone_parity"
        pubspec = fixture / "pubspec.yaml"
        target = "//standalone_parity:standalone_assets"
        for label, plants, expected in (
            (
                "shader-asset",
                [(pubspec, lambda text: text.replace("    - images/\n", "    - images/\n    - shaders/\n").replace(
                    "  shaders:\n", "  shaders:\n    - path: shaders/nested/bad.frag\n      platforms: [ios]\n"
                ))],
                'Shader "shaders/nested/bad.frag" is included in the asset directory "shaders/"',
            ),
            (
                "shader-asset-exact",
                [(pubspec, lambda text: text.replace("    - images/\n", "    - images/\n    - shaders/ios.frag\n"))],
                'Shader "shaders/ios.frag" is also defined as an asset',
            ),
            (
                "shader-platforms-unknown",
                [(pubspec, lambda text: text.replace(
                    "- path: shaders/ios.frag\n      platforms: [ios]",
                    "- path: shaders/ios.frag\n      platforms: [andriod]",
                ))],
                'Invalid platform(s): "andriod"',
            ),
            (
                "shader-variant",
                [(fixture / "shaders" / "2.0x" / "app.frag", lambda _: "variant")],
                "shader shaders/app.frag has unsupported resolution variants",
            ),
            (
                "shader-compile",
                [(fixture / "shaders" / "app.frag", lambda _: "invalid shader source\n")],
                ("shader shaders/app.frag: impellerc failure:", "exit code", "GLSL to SPIRV failed", "syntax error"),
            ),
            *(
                (
                    "platforms-" + label,
                    [(pubspec, lambda text, value=value: text.replace(
                        "    - images/\n", f"    - images/\n    - path: assets/android.txt\n      platforms: {value}\n"
                    ))],
                    expected,
                )
                for label, value, expected in (
                    ("scalar", "android", "Expected platforms to be a list of String"),
                    ("element", "[42]", "element at index 0 was a int"),
                    ("unknown", "[andriod]", 'Invalid platform(s): "andriod"'),
                )
            ),
        ):
            check(args.bazel, args.lockfile_mode, args.bazel_flags, target, plants, label, expected, clean_user_error=True)
        for target in (
            "//standalone_parity:standalone_assets",
            "//standalone_parity:standalone_test_assets",
        ):
            check(
                args.bazel,
                args.lockfile_mode,
                args.bazel_flags,
                target,
                [(root / "BUILD.bazel", without_path_package_pubspecs)],
                "path dependency pubspec missing in " + target,
                "FormatException: package parity_font_b is missing its declared pubspec.yaml input at fixtures/parity_font_b/pubspec.yaml; add pubspec.yaml to the filegroup passed in path_deps",
                clean_user_error=True,
            )
        check(
            args.bazel,
            args.lockfile_mode,
            args.bazel_flags,
            "//standalone_mixed:standalone_rejection_hook",
            [(root / "standalone_mixed" / "BUILD.bazel", with_uncovered_assets)],
            "hook outputs provider missing",
            "hook_outputs has no provider for Target OS android",
        )
        return
    pubspec = root / "pubspec.yaml"
    target = (
        "//:app_android_assets_action" if root.name == "demo_app" else
        "//:core_android_assets_action" if root.name == "no_plugins" else
        "//:standalone_parity_assets"
    )
    for feature, expected in (() if args.version_only else (
        ("flavors", "flavors: is not supported"),
        ("default-flavor", "default-flavor: is not supported"),
        ("deferred-components", "deferred-components: is not supported"),
        ("transformers", "transformers: is not supported"),
        ("flavors-asset", "flavor-conditional assets are not supported"),
        ("flavors-shader", "flavor-conditional assets are not supported"),
        ("transformers-asset", "asset transformers are not supported"),
        ("filtered-absolute-asset", "invalid asset path /invalid-asset.txt"),
        ("standalone-rejection-key", 'Unexpected child "standalone-rejection-key" found under "flutter".'),
    )):
        check(
            args.bazel,
            args.lockfile_mode,
            args.bazel_flags,
            target,
            [(pubspec, lambda text, feature = feature: planted(text, feature))],
            feature,
            expected,
        )
    if root.name == "pub_plugins":
        # `off` would re-evaluate every extension, and flutter's downloads all pinned
        # engine archives to do so. `update` re-evaluates only the edited one.
        try:
            check(
                args.bazel,
                "update",
                args.bazel_flags,
                target,
                [
                    (root / "android" / "config.MODULE.bazel", without_recipe),
                    (root / "MODULE.bazel.lock", lambda text: text),
                ],
                "objective_c recipe removed",
                "hook package objective_c has no recipe for Target OS android",
            )
        finally:
            # The server still holds the edited lock and would write it on shutdown;
            # analyzing the restored module replaces it.
            subprocess.run(
                [args.bazel, "build", "--nobuild", f"--lockfile_mode={args.lockfile_mode}", *args.bazel_flags, target],
                check=True,
            )
    if root.name == "demo_app":
        check(
            args.bazel,
            args.lockfile_mode,
            args.bazel_flags,
            target,
            [(root / "bazel" / "flutter" / "sqlite3.bzl", with_wrong_recipe_version)],
            "sqlite3 recipe version mismatch",
            "hook package sqlite3 recipe version 0.0.0 does not match lock version 3.5.0",
            clean_user_error=True,
        )


if __name__ == "__main__":
    main()
