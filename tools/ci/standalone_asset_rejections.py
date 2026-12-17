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
    if feature in ("platforms", "flavors-asset", "transformers-asset"):
        key = feature.removesuffix("-asset")
        asset_section = text.find("  assets:\n", position + len(marker))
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


_COVERAGE = 'hook_recipe_coverage = "@flutter_plugins//:hook_recipe_coverage"'
_PLANTED_COVERAGE = "standalone_rejection_coverage.json"


def with_planted_coverage(text):
    if _COVERAGE not in text:
        raise RuntimeError("expected the hub's hook recipe coverage in BUILD.bazel")
    return text.replace(_COVERAGE, f'hook_recipe_coverage = "{_PLANTED_COVERAGE}"')


def stale_coverage(_):
    return '{"target_os": "android", "packages": {"objective_c": "9.4.0"}}\n'


_HOOKLESS_SRCS = """
filegroup(
    name = "standalone_rejection_hook_package_srcs",
    srcs = glob(["fixtures/hook_package/**"], exclude = ["fixtures/hook_package/hook/**"]),
    visibility = ["//standalone_mixed:__pkg__"],
)
"""

_UNCOVERED_ASSETS = """
flutter_standalone_assets(
    name = "standalone_rejection_hook",
    assets = ["assets/standalone-marker.txt"],
    package_config = "@standalone_mixed_pub//:project_package_config.json",
    path_deps = ["//:standalone_rejection_hook_package_srcs"],
    pub_srcs = ["@standalone_mixed_pub//:all"],
    pubspec = ":pubspec",
    shader_args = FLUTTER_ANDROID.shader_compiler_args,
    shader_targets = FLUTTER_ANDROID.shader_targets,
    target_os = "android",
)
"""


def with_hookless_srcs(text):
    return text + _HOOKLESS_SRCS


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
    try:
        for path, plant in plants:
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
    parser.add_argument("bazel_flags", nargs="*")
    args = parser.parse_args()
    root = pathlib.Path.cwd()
    if root.name == "consumer":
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
            [(root / "BUILD.bazel", with_hookless_srcs), (root / "standalone_mixed" / "BUILD.bazel", with_uncovered_assets)],
            "hook files missing from path_deps",
            "hook package hook_package has no empty = True recipe for Target OS android",
        )
        return
    pubspec = root / "pubspec.yaml"
    target = "//:core_android_assets_action" if root.name == "no_plugins" else "//:standalone_parity_assets"
    for feature, expected in (
        ("shaders", "shaders: is not supported"),
        ("flavors", "flavors: is not supported"),
        ("default-flavor", "default-flavor: is not supported"),
        ("deferred-components", "deferred-components: is not supported"),
        ("transformers", "transformers: is not supported"),
        ("platforms", "platform-conditional assets are not supported"),
        ("flavors-asset", "flavor-conditional assets are not supported"),
        ("transformers-asset", "asset transformers are not supported"),
        ("standalone-rejection-key", 'Unexpected child "standalone-rejection-key" found under "flutter".'),
    ):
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
        check(
            args.bazel,
            "off",
            args.bazel_flags,
            target,
            [(root / "android" / "config.MODULE.bazel", without_recipe)],
            "objective_c recipe removed",
            "hook package objective_c has no empty = True recipe for Target OS android",
        )
        check(
            args.bazel,
            args.lockfile_mode,
            args.bazel_flags,
            target,
            [(root / "BUILD.bazel", with_planted_coverage), (root / _PLANTED_COVERAGE, stale_coverage)],
            "objective_c coverage at an older version",
            "hook package objective_c version 9.5.0 is not covered by its empty = True recipe (checked 9.4.0)",
        )


if __name__ == "__main__":
    main()
