#!/usr/bin/env python3
"""Run isolated Bzlmod repository-generation probes for BuildConfig validation.

Run explicitly with:

    python3 tests/consumer/build_config_probe.py

Each case copies the checked-in consumer fixture into a temporary module, changes
only its build_config_field tags, and runs `bazel query @flutter_plugins//:all`.
Every case must fail with its own diagnostic, so the cases can share one output base.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests" / "consumer"

CASES = {
    "absent_package": (
        [
            'package = "missing_build_config_package", name = "MISSING_VALUE", type = "String", value = "x"',
        ],
        "build_config_field package(s) absent or non-standard:\n  missing_build_config_package.MISSING_VALUE",
    ),
    "duplicate_field": (
        [
            'package = "build_config_plugin", name = "DUPLICATE_VALUE", type = "String", value = "one"',
            'package = "build_config_plugin", name = "DUPLICATE_VALUE", type = "String", value = "two"',
        ],
        "Duplicate BuildConfig field build_config_plugin.DUPLICATE_VALUE",
    ),
    "built_in_collision": (
        [
            'package = "build_config_plugin", name = "DEBUG", type = "boolean", value = "true"',
        ],
        "BuildConfig field build_config_plugin.DEBUG collides with generated built-in",
    ),
    "unsupported_type": (
        [
            'package = "build_config_plugin", name = "UNSUPPORTED_VALUE", type = "char", value = "x"',
        ],
        "Unsupported BuildConfig type for build_config_plugin.UNSUPPORTED_VALUE: char",
    ),
    "invalid_typed_value": (
        [
            'package = "build_config_plugin", name = "INVALID_VALUE", type = "int", value = "1.5"',
        ],
        "Invalid BuildConfig value for build_config_plugin.INVALID_VALUE (int): 1.5",
    ),
    "out_of_range_value": (
        [
            'package = "build_config_plugin", name = "OUT_OF_RANGE", type = "float", value = "3.5e38"',
        ],
        "BuildConfig value for build_config_plugin.OUT_OF_RANGE is outside finite float range",
    ),
    "both_sources": (
        [
            'package = "build_config_plugin", name = "BOTH_VALUE", type = "String", value = "x", value_from = "package_version"',
        ],
        "build_config_plugin.BOTH_VALUE must set exactly one of value or value_from",
    ),
    "neither_source": (
        [
            'package = "build_config_plugin", name = "NEITHER_VALUE", type = "String"',
        ],
        "build_config_plugin.NEITHER_VALUE must set exactly one of value or value_from",
    ),
    "unsupported_value_from": (
        [
            'package = "build_config_plugin", name = "UNSUPPORTED_SOURCE", type = "String", value_from = "environment"',
        ],
        "Unsupported BuildConfig value_from for build_config_plugin.UNSUPPORTED_SOURCE: environment",
    ),
}


def tag(declaration: str) -> str:
    attrs = [part.strip() for part in declaration.split(", ")]
    return "plugins.build_config_field(\n" + "\n".join(
        "    " + part + "," for part in attrs
    ) + "\n)\n"


def replace_tags(config: str, declarations: list[str]) -> str:
    pattern = re.compile(r"plugins\.build_config_field\(\n.*?\n\)\n", re.DOTALL)
    config = pattern.sub("", config)
    insertion = "\n".join(tag(declaration) for declaration in declarations)
    return config.replace("plugins.project(\n", insertion + "\nplugins.project(\n", 1)


def query_copy(tmp: Path, edit) -> subprocess.CompletedProcess[str]:
    """Queries a fresh copy of the consumer whose Android config `edit` changed."""
    workspace = tmp / "consumer"
    shutil.rmtree(workspace, ignore_errors=True)
    shutil.copytree(
        FIXTURE,
        workspace,
        ignore=shutil.ignore_patterns("bazel-*", "MODULE.bazel.lock", "*.checked"),
    )
    module = workspace / "MODULE.bazel"
    text = module.read_text()
    for name in ("rules_flutter_core", "rules_flutter_android"):
        text = text.replace(
            'path = "../../{}"'.format(name),
            'path = "{}"'.format(ROOT / name),
        )
    module.write_text(text)
    (workspace / ".bazelrc").write_text("common --enable_bzlmod\n")
    config_path = workspace / "android" / "config.MODULE.bazel"
    config_path.write_text(edit(config_path.read_text()))
    return subprocess.run(
        [
            "bazel",
            "--output_user_root=" + str(tmp / "output-user-root"),
            "query",
            "--lockfile_mode=update",
            "--noshow_progress",
            "--noshow_loading_progress",
            "@flutter_plugins//:all",
        ],
        cwd=workspace,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )


def run_case(tmp: Path, name: str, declarations: list[str], expected: str) -> None:
    result = query_copy(tmp, lambda config: replace_tags(config, declarations))
    if result.returncode == 0:
        raise AssertionError("{} unexpectedly succeeded".format(name))
    if expected not in result.stdout:
        raise AssertionError(
            "{} diagnostic did not contain {!r}:\n{}".format(name, expected, result.stdout),
        )
    print("{}: rejected with {}".format(name, expected))


def run_missing_consumer_rule_case(tmp: Path) -> None:
    result = query_copy(
        tmp,
        lambda config: config.replace(
            "plugins.project(\n",
            'plugins.package(name = "namespace_bare", consumer_rules = ["android/missing.pro"])\n\n'
            "plugins.project(\n",
            1,
        ),
    )
    expected = "consumer_rules file does not exist relative to its package root: android/missing.pro"
    if result.returncode == 0 or expected not in result.stdout:
        raise AssertionError(
            "explicit missing consumer rule was not rejected with its path:\n" + result.stdout
        )
    print("explicit missing consumer rule: rejected with the selected path")


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="rules-flutter-build-config-") as directory:
        tmp = Path(directory)
        try:
            for name, (declarations, expected) in CASES.items():
                run_case(tmp, name, declarations, expected)
            run_missing_consumer_rule_case(tmp)
        finally:
            subprocess.run(
                ["bazel", "--output_user_root=" + str(tmp / "output-user-root"), "shutdown"],
                cwd=tmp / "consumer",
                check=False,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
    return 0


if __name__ == "__main__":
    sys.exit(main())
