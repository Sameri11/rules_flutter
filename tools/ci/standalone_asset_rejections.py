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
        addition = f"  assets:\n    - path: lib/\n      {key}: []\n"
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
    # As if the recipe had checked an older objective_c than the lock resolves.
    return '{"target_os": "android", "packages": {"objective_c": "9.4.0"}}\n'


def check(bazel, lockfile_mode, target, plants, label, expected):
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
        ("deferred-components", "deferred-components: is not supported"),
        ("transformers", "transformers: is not supported"),
        ("platforms", "platform-conditional assets are not supported"),
        ("flavors-asset", "flavor-conditional assets are not supported"),
        ("transformers-asset", "asset transformers are not supported"),
    ):
        check(
            args.bazel,
            args.lockfile_mode,
            target,
            [(pubspec, lambda text, feature = feature: planted(text, feature))],
            feature,
            expected,
        )
    if root.name == "pub_plugins":
        # Unregistering the recipe changes the module graph, which the lockfile
        # records; the planted graph is never locked.
        check(
            args.bazel,
            "off",
            target,
            [(root / "android" / "config.MODULE.bazel", without_recipe)],
            "objective_c recipe removed",
            "hook package objective_c has no empty = True recipe for Target OS android",
        )
        check(
            args.bazel,
            args.lockfile_mode,
            target,
            [(root / "BUILD.bazel", with_planted_coverage), (root / _PLANTED_COVERAGE, stale_coverage)],
            "objective_c coverage at an older version",
            "hook package objective_c version 9.5.0 is not covered by its empty = True recipe (checked 9.4.0)",
        )


if __name__ == "__main__":
    main()
