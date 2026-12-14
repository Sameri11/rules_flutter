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
    if feature == "platforms":
        addition = "  assets:\n    - path: lib/\n      platforms: []\n"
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


def check(bazel, lockfile_mode, target, path, plant, label, expected):
    original = path.read_text()
    try:
        path.write_text(plant(original))
        result = subprocess.run(
            [
                bazel,
                "build",
                f"--lockfile_mode={lockfile_mode}",
                "--sandbox_default_allow_network=false",
                target,
            ],
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
    finally:
        path.write_text(original)
    if result.returncode == 0:
        raise SystemExit(f"{target}: standalone build unexpectedly succeeded")
    if expected not in result.stdout:
        raise SystemExit(f"{target}: expected {expected!r}; build output:\n{result.stdout}")
    print(f"{target} {label}: rejected with {expected}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bazel", default="bazel")
    parser.add_argument("--lockfile-mode", default="error")
    args = parser.parse_args()
    root = pathlib.Path.cwd()
    pubspec = root / "pubspec.yaml"
    # no_plugins' app opts in through flutter_core; pub_plugins' app stays on tar,
    # so its checks build the public flutter_standalone_assets fixture.
    target = "//:core_android_assets_action" if root.name == "no_plugins" else "//:standalone_parity_assets"
    for feature, expected in (
        ("shaders", "shaders: is not supported"),
        ("flavors", "flavors: is not supported"),
        ("default-flavor", "default-flavor: is not supported"),
        ("platforms", "platform-conditional assets are not supported"),
    ):
        check(args.bazel, args.lockfile_mode, target, pubspec, lambda text, feature = feature: planted(text, feature), feature, expected)
    if root.name == "pub_plugins":
        # Unregistering the recipe changes the module graph, which the lockfile
        # records; the planted graph is never locked.
        check(
            args.bazel,
            "off",
            target,
            root / "android" / "config.MODULE.bazel",
            without_recipe,
            "objective_c recipe removed",
            "hook package objective_c has no empty = True recipe for Target OS android",
        )


if __name__ == "__main__":
    main()
