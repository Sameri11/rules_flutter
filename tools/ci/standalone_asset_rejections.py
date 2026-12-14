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


def check(bazel, lockfile_mode, target, pubspec, feature, expected):
    original = pubspec.read_text()
    try:
        pubspec.write_text(planted(original, feature))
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
        pubspec.write_text(original)
    if result.returncode == 0:
        raise SystemExit(f"{feature}: standalone build unexpectedly succeeded")
    if expected not in result.stdout:
        raise SystemExit(f"{feature}: expected {expected!r}; build output:\n{result.stdout}")
    print(f"{feature}: rejected with {expected}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bazel", default="bazel")
    parser.add_argument("--lockfile-mode", default="error")
    args = parser.parse_args()
    root = pathlib.Path.cwd()
    pubspec = root / "pubspec.yaml"
    target = "//:core_android_assets_action" if root.name == "no_plugins" else "//:app_android_assets_action"
    for feature, expected in (
        ("shaders", "shaders: is not supported"),
        ("flavors", "flavors: is not supported"),
        ("default-flavor", "default-flavor: is not supported"),
        ("platforms", "platform-conditional assets are not supported"),
    ):
        check(args.bazel, args.lockfile_mode, target, pubspec, feature, expected)
    if root.name == "pub_plugins":
        check(
            args.bazel,
            args.lockfile_mode,
            "//:missing_hook_recipe_assets",
            pubspec,
            "hook-recipe",
            "hook package objective_c has no empty = True recipe",
        )


if __name__ == "__main__":
    main()
