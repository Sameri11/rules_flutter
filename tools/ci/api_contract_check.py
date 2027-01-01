#!/usr/bin/env python3
"""Check the public call forms of the Android app, assets, run and test macros with strict consumer queries.

Run from tests/consumer. Each case writes one disposable package, queries it
with the lock mode from BAZEL_LOCKFILE_MODE and removes the package, also after
a failure. A valid form must return exactly its expected labels, and its tags
must hold. A rejected form must fail with the expected message on stderr.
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
STDERR_TAIL_LINES = 6

ANDROID_LOAD = 'load("@rules_flutter_android//flutter:defs.bzl", "FLUTTER_ANDROID", "flutter_android_app", "flutter_assets")'
CORE_LOAD = 'load("@rules_flutter_core//flutter:defs.bzl", "flutter_run")'
TEST_LOAD = 'load("@rules_flutter_core//flutter:defs.bzl", "flutter_test", "flutter_test_suite", "flutter_package")'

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
DEBUG_MANIFEST = '<manifest xmlns:android="http://schemas.android.com/apk/res/android" />\n'
DEBUG_MANIFEST_FILES = (("src/debug/AndroidManifest.xml", DEBUG_MANIFEST),)


class CheckError(Exception):
    pass


@dataclass(frozen=True)
class Case:
    name: str
    build: str
    # None: the query must succeed with exactly `labels`. Otherwise a regex the stderr must match.
    rejection: Optional[str] = None
    # Valid forms only: the complete label set, relative to the package, as in `app`.
    labels: tuple[str, ...] = ()
    # Valid forms only: (label, tag) pairs. Labels do not show tags, so each is queried with attr(tags, ...).
    tags: tuple[tuple[str, str], ...] = ()
    # Files written beside BUILD.bazel, as (relative path, text).
    files: tuple[tuple[str, str], ...] = ()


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


def test_suite(*arguments: str) -> str:
    return (
        TEST_LOAD
        + "\n\n"
        + call("flutter_package", ['name = "package"', 'pub = "@pub"', 'pubspec = "//:fixture_pubspec"', "srcs = []"])
        + "\n\n"
        + call("flutter_test_suite", ['name = "contract"', 'package = ":package"', 'srcs = ["test/package_test.dart"]', *arguments])
    )


APP_LABELS = (
    "app",
    "app_binary",
    "app_check_test",
    "app_deployable",
    "app_inputs",
    "app_inputs_bundle",
    "app_inputs_embedding",
    "app_inputs_kernel_free_bundle",
    "app_inputs_maven_repository",
    "app_inputs_native",
    "app_inputs_pubspec",
    "app_inputs_registrant",
    "app_manifest",
)


CASES = (
    Case(
        "app_core_positional_name",
        app('"app"', CORE, "plugins = None"),
        labels=APP_LABELS,
    ),
    Case(
        "app_debug_manifest_none",
        app('"app"', CORE, "plugins = None", "debug_manifest = None"),
        labels=APP_LABELS,
        files=DEBUG_MANIFEST_FILES,
    ),
    Case(
        "app_debug_manifest_omitted",
        app('"app"', CORE, "plugins = None"),
        labels=(*APP_LABELS, "app_debug_manifest"),
        files=DEBUG_MANIFEST_FILES,
    ),
    Case("app_reused_inputs", app('"app"', 'inputs = "//:hand_wired_inputs"'), labels=("app", "app_binary", "app_check_test", "app_deployable", "app_manifest")),
    Case(
        "flutter_test_device_false",
        build(TEST_LOAD, "flutter_test", ['name = "contract"', 'package = "//:package"', 'src = "test/package_test.dart"', "device = False"]),
        r"flutter_test contract: `device` is not supported; declare a flutter_integration_test to run on a device",
    ),
    Case(
        "flutter_test_dill_none",
        build(TEST_LOAD, "flutter_test", ['name = "contract"', 'package = "//:package"', 'src = "test/package_test.dart"', "dill = None"]),
        r"flutter_test contract: `dill` is not supported; remove it; the kernel is compiled from src",
    ),
    Case(
        "flutter_test_suite_device_false",
        test_suite("device = False"),
        r"flutter_test_suite contract: `device` is not supported; declare a flutter_integration_test to run on a device",
        files=(("test/package_test.dart", "void main() {}\\n"),),
    ),
    Case(
        "flutter_test_suite_dill_none",
        test_suite("dill = None"),
        r"flutter_test_suite contract: `dill` is not supported; remove it; the kernel is compiled from src",
        files=(("test/package_test.dart", "void main() {}\\n"),),
    ),
    Case(
        "run_positional_tags",
        build(
            CORE_LOAD,
            "flutter_run",
            ['"run"', '["manual"]', 'app = "//mixed_platform:fake_deployable"', 'visibility = ["//visibility:public"]'],
        ),
        labels=("run",),
        tags=(("run", "manual"), ("run", "ibazel_notify_changes")),
    ),
    Case(
        "assets_three_positional",
        assets('"assets"', "FLUTTER_ANDROID.target_platforms", '"@rules_flutter_android//flutter:native_build_env"'),
        labels=("assets", "assets_target_slices"),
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
        labels=("assets", "assets_target_slices", "reuse"),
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


def query(expression: str) -> QueryResult:
    argv = [BAZEL, "query", "--lockfile_mode=" + lock_mode(), "--noshow_progress", "--output=label", expression]
    result = subprocess.run(argv, capture_output=True, text=True)
    return QueryResult(result.returncode, result.stdout, result.stderr)


def stderr_tail(result: QueryResult) -> str:
    lines = result.stderr.strip().splitlines()[-STDERR_TAIL_LINES:]
    return "\n    ".join(lines) or "(empty stderr)"


def labels_of(result: QueryResult) -> set[str]:
    return {line.strip() for line in result.stdout.splitlines() if line.strip()}


def check_valid(case: Case, package: str, run_query: Callable[[str], QueryResult]) -> str:
    result = run_query(package + ":all")
    if result.returncode != 0:
        raise CheckError("{}: query failed with status {}; stderr tail:\n    {}".format(case.name, result.returncode, stderr_tail(result)))
    labels = labels_of(result)
    if not labels:
        raise CheckError("{}: query succeeded with no labels".format(case.name))
    expected = {"{}:{}".format(package, name) for name in case.labels}
    missing = sorted(expected - labels)
    extra = sorted(labels - expected)
    if missing or extra:
        raise CheckError("{}: labels differ from the expected set: missing {}, extra {}".format(case.name, missing, extra))
    for label, tag in case.tags:
        tagged = run_query("attr(tags, {}, {}:all)".format(tag, package))
        if tagged.returncode != 0:
            raise CheckError("{}: tag query failed with status {}; stderr tail:\n    {}".format(case.name, tagged.returncode, stderr_tail(tagged)))
        if "{}:{}".format(package, label) not in labels_of(tagged):
            raise CheckError("{}: {}:{} lacks tag {}".format(case.name, package, label, tag))
    return "accepted, {} labels, {} tags".format(len(labels), len(case.tags))


def check_rejected(case: Case, package: str, run_query: Callable[[str], QueryResult]) -> str:
    result = run_query(package + ":all")
    if result.returncode == 0:
        raise CheckError("{}: rejected form was accepted".format(case.name))
    if not re.search(case.rejection, result.stderr):
        raise CheckError("{}: rejected with an unexpected message; expected /{}/; stderr tail:\n    {}".format(case.name, case.rejection, stderr_tail(result)))
    return "rejected as expected"


def classify(case: Case, package: str, run_query: Callable[[str], QueryResult]) -> str:
    """Return a one-line outcome, or raise CheckError."""
    if case.rejection is None:
        return check_valid(case, package, run_query)
    return check_rejected(case, package, run_query)


def write_case(workspace: Path, case: Case) -> Path:
    directory = workspace / (PACKAGE_PREFIX + case.name)
    if directory.exists():
        raise CheckError("refusing to overwrite existing {}".format(directory.name))
    directory.mkdir()
    (directory / "BUILD.bazel").write_text(case.build)
    for relative, text in case.files:
        path = directory / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    return directory


def run_cases(workspace: Path, cases: tuple[Case, ...], run_query: Callable[[str], QueryResult]) -> list[str]:
    """Return one line per case; a failed case's line starts with FAIL and may continue with a stderr tail."""
    lines = []
    for case in cases:
        directory = write_case(workspace, case)
        try:
            lines.append("{}: {}".format(case.name, classify(case, "//" + directory.name, run_query)))
        except CheckError as error:
            lines.append("FAIL {}".format(error))
        finally:
            shutil.rmtree(directory)
    return lines


def selftest() -> None:
    package = "//valid"
    valid = Case("valid", "", labels=("app", "app_debug_manifest"), tags=(("app", "manual"),))
    rejected = Case("rejected", "", r"needle")
    labels_ok = "//valid:app\n//valid:app_debug_manifest\n"

    def answers(labels_out: str = labels_ok, tags_out: str = "//valid:app\n") -> Callable[[str], QueryResult]:
        def run_query(expression: str) -> QueryResult:
            if expression.startswith("attr("):
                return QueryResult(0, tags_out, "")
            return QueryResult(0, labels_out, "WARNING: noise\n")

        return run_query

    def expect_failure(case: Case, run_query: Callable[[str], QueryResult], needle: str) -> None:
        try:
            classify(case, package, run_query)
        except CheckError as error:
            assert needle in str(error), str(error)
        else:
            raise AssertionError("{} was not rejected: {}".format(case.name, needle))

    assert classify(valid, package, answers()) == "accepted, 2 labels, 1 tags"
    expect_failure(valid, answers(labels_out=labels_ok + "//valid:extra\n"), "extra ['//valid:extra']")
    expect_failure(valid, answers(labels_out="//valid:app\n"), "missing ['//valid:app_debug_manifest']")
    expect_failure(valid, answers(tags_out=""), "//valid:app lacks tag manual")

    def tag_query_fails(expression: str) -> QueryResult:
        if expression.startswith("attr("):
            return QueryResult(1, "", "ERROR: tag query broke")
        return QueryResult(0, labels_ok, "")

    expect_failure(valid, tag_query_fails, "tag query failed with status 1")
    expect_failure(valid, lambda expression: QueryResult(1, "", "ERROR: first\nERROR: last line"), "ERROR: first\n    ERROR: last line")
    expect_failure(valid, lambda expression: QueryResult(0, "\n", "WARNING: only diagnostics"), "no labels")

    assert classify(rejected, package, lambda expression: QueryResult(1, "", "ERROR: a needle")) == "rejected as expected"
    expect_failure(rejected, lambda expression: QueryResult(0, "//valid:app\n", "needle"), "rejected form was accepted")
    expect_failure(rejected, lambda expression: QueryResult(1, "", "ERROR: another failure"), "ERROR: another failure")

    with tempfile.TemporaryDirectory() as directory:
        workspace = Path(directory)

        def broken(expression: str) -> QueryResult:
            raise RuntimeError("bazel unavailable")

        try:
            run_cases(workspace, (valid,), broken)
        except RuntimeError:
            pass
        else:
            raise AssertionError("query exception was swallowed")
        assert not any(workspace.iterdir()), "package left behind after a failed query"

        lines = run_cases(workspace, (valid, rejected), lambda expression: QueryResult(0, "//x:all\n", ""))
        assert lines[0].startswith("FAIL valid:") and lines[1].startswith("FAIL rejected:"), lines
        assert not any(workspace.iterdir()), "package left behind after a run"

        files = Case("files", "", labels=("app",), files=DEBUG_MANIFEST_FILES)
        package_dir = workspace / (PACKAGE_PREFIX + "files")

        def manifest_present(expression: str) -> QueryResult:
            assert (package_dir / "src/debug/AndroidManifest.xml").is_file(), "debug manifest not written before the query"
            return QueryResult(0, "//{}:app\n".format(package_dir.name), "")

        run_cases(workspace, (files,), manifest_present)
        assert not any(workspace.iterdir()), "package with files left behind"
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
