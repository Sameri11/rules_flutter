#!/usr/bin/env python3
"""Check the public call forms of the Android app, assets and run macros with strict consumer queries.

Run from tests/consumer. Each case writes one disposable package, queries its
`:all` label with the lock mode from BAZEL_LOCKFILE_MODE and removes the package,
also after a failure. Valid forms must load with labels on stdout. Rejected forms
must fail with the expected message on stderr.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

BAZEL = os.environ.get("BAZEL", "bazel")
PACKAGE_PREFIX = "api_contract_"

ANDROID_LOAD = 'load("@rules_flutter_android//flutter:defs.bzl", "FLUTTER_ANDROID", "flutter_android_app", "flutter_assets")'
CORE_LOAD = 'load("@rules_flutter_core//flutter:defs.bzl", "flutter_run")'

CORE = 'core = "//:app_core"'
APP_OPTIONS = [
    'manifest_values = {"applicationId": "com.example.contract"}',
    "resource_files = []",
    'tags = ["manual"]',
]
ASSET_OPTIONS = [
    'package_config = "@pub//:project_package_config.json"',
    'pub_srcs = ["@pub//:all"]',
    'pubspec = "//:fixture_pubspec"',
    'tags = ["manual"]',
]


class CheckError(Exception):
    pass


@dataclass(frozen=True)
class Case:
    name: str
    build: str
    # None: the query must succeed with labels. Otherwise a regex the stderr must match.
    rejection: Optional[str] = None


@dataclass(frozen=True)
class QueryResult:
    returncode: int
    stdout: str
    stderr: str


def call(macro: str, arguments: list[str]) -> str:
    return macro + "(\n" + "".join("    {},\n".format(argument) for argument in arguments) + ")\n"


def build(load: str, macro: str, arguments: list[str]) -> str:
    return load + "\n\n" + call(macro, arguments)


def app(*arguments: str) -> str:
    return build(ANDROID_LOAD, "flutter_android_app", [*arguments, *APP_OPTIONS])


def assets(*arguments: str) -> str:
    return build(ANDROID_LOAD, "flutter_assets", [*arguments, *ASSET_OPTIONS])


CASES = (
    Case("app_core_positional_name", app('"app"', CORE, "plugins = None")),
    Case("app_debug_manifest_none", app('"app"', CORE, "plugins = None", "debug_manifest = None")),
    Case("app_reused_inputs", app('"app"', 'inputs = "//:hand_wired_inputs"')),
    Case(
        "run_positional_tags",
        build(
            CORE_LOAD,
            "flutter_run",
            ['"run"', '["manual"]', 'app = "//mixed_platform:fake_deployable"', 'visibility = ["//visibility:public"]'],
        ),
    ),
    Case(
        "assets_three_positional",
        assets('"assets"', "FLUTTER_ANDROID.target_platforms", '"@rules_flutter_android//flutter:native_build_env"'),
    ),
    Case(
        "assets_reused_target_slices",
        assets('"assets"', "FLUTTER_ANDROID.target_platforms")
        + "\n"
        + call(
            "flutter_assets",
            [
                'name = "reuse"',
                "target_platforms = FLUTTER_ANDROID.target_platforms",
                'target_slices = [":assets_target_slices"]',
                *ASSET_OPTIONS,
            ],
        ),
    ),
    Case(
        "app_debug_platforms",
        app('"app"', CORE, "plugins = None", "debug_platforms = []"),
        r"`debug_platforms` is supplied by the Android app macro",
    ),
    Case(
        "app_missing_debug_manifest",
        app('"app"', CORE, "plugins = None", 'debug_manifest = "missing.xml"'),
        r"debug_manifest missing\.xml does not exist",
    ),
    Case(
        "app_plugins_without_core",
        app('"app"', "plugins = None"),
        r"pass `core`, the flutter_core target, or `inputs`",
    ),
    Case(
        "app_core_without_plugins",
        app('"app"', CORE),
        r"pass `plugins`",
    ),
    Case(
        "app_second_positional",
        app('"app"', '"//:app_core"', "plugins = None"),
        r"accepts no more than 1 positional argument",
    ),
    Case(
        "app_inputs_with_plugins",
        app('"app"', 'inputs = "//:hand_wired_inputs"', "plugins = None"),
        r"`plugins` belongs to that inputs target",
    ),
    Case(
        "run_without_app",
        build(CORE_LOAD, "flutter_run", ['"run"']),
        r"missing 1 required keyword-only argument: app",
    ),
    Case(
        "run_third_positional",
        build(CORE_LOAD, "flutter_run", ['"run"', "[]", '"//mixed_platform:fake_deployable"']),
        r"accepts no more than 2 positional arguments",
    ),
    Case(
        "assets_without_inputs",
        build(ANDROID_LOAD, "flutter_assets", ['"assets"', "FLUTTER_ANDROID.target_platforms"]),
        r"missing 3 required keyword-only arguments: pubspec, package_config, pub_srcs",
    ),
)


def lock_mode() -> str:
    return os.environ.get("BAZEL_LOCKFILE_MODE", "error")


def query(target: str) -> QueryResult:
    argv = [BAZEL, "query", "--lockfile_mode=" + lock_mode(), "--noshow_progress", "--output=label", target]
    result = subprocess.run(argv, capture_output=True, text=True)
    return QueryResult(result.returncode, result.stdout, result.stderr)


def classify(case: Case, result: QueryResult) -> str:
    """Return a one-line outcome, or raise CheckError. Labels come from stdout only."""
    if case.rejection is None:
        if result.returncode != 0:
            tail = result.stderr.strip().splitlines()[-1:] or [""]
            raise CheckError("{}: query failed with status {}: {}".format(case.name, result.returncode, tail[0]))
        labels = [line for line in result.stdout.splitlines() if line.strip()]
        if not labels:
            raise CheckError("{}: query succeeded with no labels".format(case.name))
        return "accepted, {} labels".format(len(labels))
    if result.returncode == 0:
        raise CheckError("{}: rejected form was accepted".format(case.name))
    if not re.search(case.rejection, result.stderr):
        raise CheckError("{}: rejected with an unexpected message".format(case.name))
    return "rejected as expected"


def write_case(workspace: Path, case: Case) -> Path:
    directory = workspace / (PACKAGE_PREFIX + case.name)
    if directory.exists():
        raise CheckError("refusing to overwrite existing {}".format(directory.name))
    directory.mkdir()
    (directory / "BUILD.bazel").write_text(case.build)
    return directory


def run_cases(workspace: Path, cases: tuple[Case, ...], run_query: Callable[[str], QueryResult]) -> list[str]:
    """Return one line per case; a failed case's line starts with FAIL."""
    lines = []
    for case in cases:
        directory = write_case(workspace, case)
        try:
            lines.append("{}: {}".format(case.name, classify(case, run_query("//{}:all".format(directory.name)))))
        except CheckError as error:
            lines.append("FAIL {}".format(error))
        finally:
            shutil.rmtree(directory)
    return lines


def selftest() -> None:
    valid = Case("valid", "")
    rejected = Case("rejected", "", r"needle")

    assert classify(valid, QueryResult(0, "//valid:all\n", "WARNING: noise\n")) == "accepted, 1 labels"
    for result in (
        QueryResult(1, "", "ERROR: broken"),
        QueryResult(0, "\n", "WARNING: only diagnostics"),
    ):
        try:
            classify(valid, result)
        except CheckError:
            pass
        else:
            raise AssertionError("valid form was not rejected: {}".format(result))

    assert classify(rejected, QueryResult(1, "", "ERROR: a needle")) == "rejected as expected"
    for result in (
        QueryResult(0, "//valid:all\n", "needle"),
        QueryResult(1, "", "ERROR: another failure"),
    ):
        try:
            classify(rejected, result)
        except CheckError:
            pass
        else:
            raise AssertionError("rejected form was not failed: {}".format(result))

    with tempfile.TemporaryDirectory() as directory:
        workspace = Path(directory)

        def broken(target: str) -> QueryResult:
            raise RuntimeError("bazel unavailable")

        try:
            run_cases(workspace, (valid,), broken)
        except RuntimeError:
            pass
        else:
            raise AssertionError("query exception was swallowed")
        assert not any(workspace.iterdir()), "package left behind after a failed query"

        lines = run_cases(workspace, (valid, rejected), lambda target: QueryResult(0, "//x:all\n", ""))
        assert lines[0].startswith("valid:") and lines[1].startswith("FAIL rejected:"), lines
        assert not any(workspace.iterdir()), "package left behind after a run"
    print("api_contract_check selftest passed")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--selftest", action="store_true", help="run the parsing and cleanup checks without Bazel")
    args = parser.parse_args()
    if args.selftest:
        selftest()
        return 0

    workspace = Path.cwd()
    if not (workspace / "MODULE.bazel").is_file():
        print("run from tests/consumer", file=sys.stderr)
        return 2
    lines = run_cases(workspace, CASES, query)
    for line in lines:
        print(line)
    failures = [line for line in lines if line.startswith("FAIL ")]
    if failures:
        print("{} of {} public call forms failed".format(len(failures), len(CASES)), file=sys.stderr)
        return 1
    print("{} public call forms checked".format(len(CASES)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
