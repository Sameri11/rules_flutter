#!/usr/bin/env python3
"""Exercise stale and current Pub locks through Bazel builds."""

import argparse
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


FRAME = "PUB LOCK CHECK FAILED"


def replace_once(path, old, new):
    text = path.read_text()
    if text.count(old) != 1:
        raise RuntimeError("expected one occurrence of {!r} in {}".format(old, path))
    path.write_text(text.replace(old, new, 1))


def add_dependency(path, marker, name, version="^1.0.0"):
    replace_once(path, marker, marker + "\n  {}: {}".format(name, version))


def run(command, cwd, expect_failure=False, framed=True, log=None, expected_text=None):
    result = subprocess.run(command, cwd=cwd, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if log:
        log.write_text("$ {}\n{}".format(" ".join(map(str, command)), result.stdout))
    okay = result.returncode != 0 if expect_failure else result.returncode == 0
    if framed and expect_failure:
        okay = okay and FRAME in result.stdout
    if expected_text is not None:
        okay = okay and expected_text in result.stdout
    if not okay:
        raise RuntimeError("command had unexpected result (exit {}): {}\n{}".format(result.returncode, " ".join(map(str, command)), result.stdout))
    return result.stdout


def replace_lock_package(path, package, old, new):
    text = path.read_text()
    start = text.index("  {}:\n".format(package))
    end = text.find("\n  ", start + len(package) + 4)
    while end >= 0 and text[end + 3] == " ":
        end = text.find("\n  ", end + 3)
    if end < 0:
        end = text.find("\nsdks:", start)
    block = text[start:end]
    if block.count(old) != 1:
        raise RuntimeError("expected one {!r} in lock package {}".format(old, package))
    path.write_text(text[:start] + block.replace(old, new, 1) + text[end:])


def set_hosted_source(manifest, lock, package, url):
    manifest_text = manifest.read_text()
    marker = "  {}:".format(package)
    line = next((line for line in manifest_text.splitlines() if line.startswith(marker + " ")), None)
    if line is None:
        raise RuntimeError("expected simple version constraint for {}".format(package))
    version = line[len(marker):].strip()
    replacement = "{}\n    hosted: {}\n    version: {}".format(marker, url, version)
    manifest.write_text(manifest_text.replace(line, replacement, 1))
    replace_lock_package(
        lock, package, 'url: "https://pub.dev"', 'url: "{}"'.format(url)
    )




class Matrix:
    def __init__(self, repo, workspace, bazel, logs):
        self.repo = repo
        self.workspace = workspace
        self.bazel = bazel
        self.logs = logs
        self.index = 0

    def case(self, name, target="//:app_core", args=(), expect_failure=False, framed=True, expected_text=None):
        self.index += 1
        log = self.logs / ("{:02d}-{}.log".format(self.index, name.replace("/", "_")))
        command = self.bazel + ["build", target, "--lockfile_mode=update"] + list(args)
        if expect_failure:
            command.append("--keep_going")
        run(command, self.workspace, expect_failure=expect_failure, framed=framed, log=log, expected_text=expected_text)
        print("PASS {} ({}; {})".format(name, "expected failure" if expect_failure else "expected success", log))

    def run_target(self, name, command, expect_failure=False, framed=False):
        self.index += 1
        log = self.logs / ("{:02d}-{}.log".format(self.index, name.replace("/", "_")))
        run(self.bazel + command, self.workspace, expect_failure=expect_failure, framed=framed, log=log)
        print("PASS {} ({}; {})".format(name, "expected failure" if expect_failure else "expected success", log))


def run_matrix(repo, bazel, logs):
    consumer_source = repo / "tests/consumer"
    directory = Path(tempfile.mkdtemp(prefix="pub_lock_cases_"))
    workspace = directory / "consumer"
    output_base = directory / "output_base"
    try:
        shutil.copytree(
            consumer_source,
            workspace,
            symlinks=True,
            ignore=shutil.ignore_patterns("bazel-*", ".dart_tool", "build"),
        )
        bazelrc = workspace / ".bazelrc"
        bazelrc.write_text(
            bazelrc.read_text()
            .replace("import %workspace%/../../.bazelrc.cache", "import " + str(repo / ".bazelrc.cache"))
            .replace(
                "build --downloader_config=../.bazelrc.android.downloader",
                "build --downloader_config=" + str(repo / "tests/.bazelrc.android.downloader"),
            )
        )
        module = workspace / "MODULE.bazel"
        module.write_text(
            module.read_text()
            .replace("../../rules_flutter_core", str(repo / "rules_flutter_core"))
            .replace("../../rules_flutter_android", str(repo / "rules_flutter_android"))
        )
        git_build = workspace / "git_sources/smooth_git/BUILD.bazel"
        git_build.write_text(
            'load("@rules_flutter_android//flutter:defs.bzl", "FLUTTER_ANDROID")\n'
            'load("@rules_flutter_core//flutter:defs.bzl", "flutter_core")\n'
            + git_build.read_text()
            + """

flutter_core(
    name = "git_core",
    assets = [],
    native_build_env = "@rules_flutter_android//flutter:native_build_env",
    platforms = [FLUTTER_ANDROID],
    pub = "@smooth_git_pub",
)
"""
        )
        (workspace / "git_sources/smooth_git/lib").mkdir(parents=True, exist_ok=True)
        (workspace / "git_sources/smooth_git/lib/main.dart").write_text("void main() {}\n")
        git_binary = shutil.which("git")
        if not git_binary:
            raise RuntimeError("Git is required by the case matrix")
        marker = workspace / "git-override-marker"
        copied_git = workspace / "pub_lock_case_git.sh"
        copied_git.write_text("#!/bin/sh\necho invoked >> {}\necho PUB_LOCK_GIT_OVERRIDE_MARKER >&2\nexit 1\n".format(shlex.quote(str(marker))))
        copied_git.chmod(0o755)
        root_build = workspace / "BUILD.bazel"
        root_build.write_text(root_build.read_text() + '\nexports_files(["pub_lock_case_git.sh"], visibility = ["//visibility:public"])\n')
        matrix = Matrix(repo, workspace, [bazel, "--output_base=" + str(output_base)], logs)

        pubspec = workspace / "pubspec.yaml"
        lock = workspace / "pubspec.lock"

        matrix.case("current-hosted-sdk")
        matrix.case("current-git", "//git_sources/smooth_git:git_core")
        git_manifest = workspace / "git_sources/smooth_git/pubspec.yaml"
        git_lock = workspace / "git_sources/smooth_git/pubspec.lock"
        original_git_manifest = git_manifest.read_text()
        original_git_lock = git_lock.read_text()
        try:
            replace_once(
                git_manifest,
                "      ref: HEAD\n",
                "      ref: HEAD\n  openfoodfacts_flutter_lints_example:\n    git:\n      url: https://github.com/openfoodfacts/openfoodfacts_flutter_lints.git\n      ref: HEAD\n      path: example\n",
            )
            marker = "\nsdks:\n"
            replace_once(
                git_lock,
                marker,
                '\n  openfoodfacts_flutter_lints_example:\n    dependency: "direct dev"\n    description:\n      path: example\n      ref: HEAD\n      resolved-ref: c651c20edc29d0e2a0e3e38bb55edaceba9df27e\n      url: "https://github.com/openfoodfacts/openfoodfacts_flutter_lints.git"\n    source: git\n    version: "0.0.0"\nsdks:\n',
            )
            matrix.case("same-url-git-packages", "//git_sources/smooth_git:git_core")
        finally:
            git_manifest.write_text(original_git_manifest)
            git_lock.write_text(original_git_lock)
        matrix.case(
            "git-label-flag-override",
            "//git_sources/smooth_git:git_core",
            args=("--@rules_flutter_core//flutter:git=//:pub_lock_case_git.sh",),
            expect_failure=True,
            expected_text="PUB_LOCK_GIT_OVERRIDE_MARKER",
        )
        matrix.case(
            "git-label-flag-override-exec-exclusion",
            "//git_sources/smooth_git:git_core",
            args=(
                "--@rules_flutter_core//flutter:git=//:pub_lock_case_git.sh",
                "--incompatible_exclude_starlark_flags_from_exec_config=true",
            ),
            expect_failure=True,
            expected_text="PUB_LOCK_GIT_OVERRIDE_MARKER",
        )
        matrix.case("override-repo-check-on", "//git_sources/override_repo:git_override_package")

        original = pubspec.read_text()
        try:
            add_dependency(pubspec, "  cupertino_icons: ^1.0.8", "meta", "^1.18.3")
            matrix.case("root-dependency-added", expect_failure=True)
        finally:
            pubspec.write_text(original)

        original = pubspec.read_text()
        try:
            replace_once(pubspec, "  cupertino_icons: ^1.0.8\n", "")
            matrix.case("root-dependency-removed", expect_failure=True)
        finally:
            pubspec.write_text(original)

        original = pubspec.read_text()
        try:
            replace_once(pubspec, "  cupertino_icons: ^1.0.8", "  cupertino_icons: ^2.0.0")
            matrix.case("root-dependency-changed", expect_failure=True)
        finally:
            pubspec.write_text(original)

        nested = workspace / "fixtures/production_probe/pubspec.yaml"
        original = nested.read_text()
        try:
            add_dependency(nested, "  shared_probe:\n    path: ../shared_probe", "absent_pub_lock_case", "^1.0.0")
            matrix.case("path-package-dependency-added", expect_failure=True)
        finally:
            nested.write_text(original)

        member = workspace / "pub_workspace/member/pubspec.yaml"
        original = member.read_text()
        try:
            add_dependency(member, "  workspace_member_b:\n    path: ../member_b", "absent_pub_lock_case", "^1.0.0")
            matrix.case("workspace-member-dependency-added", "//pub_workspace/app:core", expect_failure=True)
        finally:
            member.write_text(original)

        original = lock.read_text()
        try:
            replace_lock_package(lock, "cupertino_icons", 'dependency: "direct main"', "dependency: transitive")
            matrix.case("directness-drift", expect_failure=True)
        finally:
            lock.write_text(original)

        original = lock.read_text()
        try:
            replace_once(lock, 'dart: ">=3.13.0-0 <4.0.0"', 'dart: ">=99.0.0 <100.0.0"')
            matrix.case("falsified-sdk-range", expect_failure=True)
        finally:
            lock.write_text(original)

        original_lock = lock.read_bytes()
        original_override = workspace / "pubspec_overrides.yaml"
        override_dir = workspace / "fixtures/override_icons"
        root_build = workspace / "BUILD.bazel"
        original_root_build = root_build.read_text()
        try:
            override_dir.mkdir(parents=True)
            (override_dir / "pubspec.yaml").write_text(
                'name: cupertino_icons\nversion: "1.0.8"\nenvironment:\n  sdk: ">=3.13.0-0 <4.0.0"\n'
            )
            override_build = override_dir / "BUILD.bazel"
            override_build.write_text(
                'package(default_visibility = ["//visibility:public"])\n'
                'filegroup(name = "srcs", srcs = glob(["lib/**/*.dart"]) + ["pubspec.yaml"])\n'
            )
            (override_dir / "lib").mkdir()
            (override_dir / "lib/icons.dart").write_text("class CupertinoIcons {}\n")
            original_override.write_text(
                "dependency_overrides:\n  cupertino_icons:\n    path: fixtures/override_icons\n"
            )
            replace_once(
                root_build,
                '        ":shared_probe_srcs",\n    ],\n    platforms = [FLUTTER_ANDROID],',
                '        ":shared_probe_srcs",\n        "//fixtures/override_icons:srcs",\n    ],\n    platforms = [FLUTTER_ANDROID],',
            )
            matrix.run_target("generate-lock-with-overrides", ["run", "--lockfile_mode=update", "@rules_flutter_core//flutter", "--", "pub", "get"])
            matrix.case("lock-from-overrides", expect_failure=True)
        finally:
            lock.write_bytes(original_lock)
            root_build.write_text(original_root_build)
            original_override.unlink(missing_ok=True)
            shutil.rmtree(override_dir, ignore_errors=True)
        git_lock = workspace / "git_sources/smooth_git/pubspec.lock"
        git_lock_original = git_lock.read_text()
        try:
            replace_once(git_lock, "ref: HEAD", "ref: main")
            matrix.case("stale-git", "//git_sources/smooth_git:git_core", expect_failure=True)
            matrix.case(
                "stale-git-check-disabled",
                "//git_sources/smooth_git:git_core",
                args=(
                    "--@rules_flutter_core//flutter:check_pub_lock=false",
                    "--incompatible_exclude_starlark_flags_from_exec_config=true",
                ),
            )
        finally:
            git_lock.write_text(git_lock_original)

        private_manifest_original = pubspec.read_text()
        private_lock_original = lock.read_text()
        try:
            set_hosted_source(pubspec, lock, "cupertino_icons", "https://pub.flutter-io.cn")
            matrix.case("current-private-host")
            replace_lock_package(
                lock,
                "cupertino_icons",
                'url: "https://pub.flutter-io.cn"',
                'url: "https://pub.dev"',
            )
            matrix.case("stale-private-host", expect_failure=True)
        finally:
            pubspec.write_text(private_manifest_original)
            lock.write_text(private_lock_original)

        path_source = workspace / "fixtures/production_probe/lib/production_probe.dart"
        original = path_source.read_text()
        try:
            path_source.write_text(original + chr(10) + "// Lock-neutral source edit." + chr(10))
            matrix.case("path-package-edit-keeps-lock")
        finally:
            path_source.write_text(original)

        matrix.case("current-workspace-path", "//pub_workspace/app:core", expected_text=None)
        matrix.run_target("refresh-git-lock", ["run", "@rules_flutter_core//flutter:pub_get_all"])

        member_original = member.read_text()
        try:
            replace_once(member, "path: ../../fixtures/dev_only_probe", "path: ../../../../outside_dep")
            matrix.case(
                "path-dependency-outside-staging",
                "//pub_workspace/app:core",
                expect_failure=True,
                expected_text="Path dependency dev_only_probe at ../../../../outside_dep resolves outside the staged execroot.",
            )
        finally:
            member.write_text(member_original)

        saved_lock = lock.read_bytes()
        try:
            lock.unlink()
            matrix.run_target("pub-get-all-repairs-missing-lock", ["run", "@rules_flutter_core//flutter:pub_get_all", "--lockfile_mode=update"])
            matrix.case("build-after-pub-get-all")
        finally:
            if lock.exists():
                lock.unlink()
            lock.write_bytes(saved_lock)

        saved_lock = lock.read_bytes()
        try:
            lock_text = saved_lock.decode()
            insert_at = lock_text.index("sdks:\n")
            lock.write_text(lock_text[:insert_at] + '\n  absent_sdk_package:\n    dependency: "direct main"\n    description: flutter\n    source: sdk\n    version: "0.0.1"\n' + lock_text[insert_at:])
            matrix.run_target("pub-get-all-removes-missing-sdk-package", ["run", "@rules_flutter_core//flutter:pub_get_all", "--lockfile_mode=update"])
            matrix.case("build-after-sdk-package-refresh")
        finally:
            lock.write_bytes(saved_lock)

        saved_lock = lock.read_bytes()
        try:
            lock.unlink()
            matrix.run_target("per-root-pub-get-repairs-missing-lock", ["run", "--lockfile_mode=update", "@rules_flutter_core//flutter", "--", "pub", "get"])
            matrix.case("build-after-per-root-pub-get")
        finally:
            if lock.exists():
                lock.unlink()
            lock.write_bytes(saved_lock)

        secondary = workspace / "git_sources/smooth_git/pubspec.lock"
        saved_git_lock = secondary.read_bytes()
        try:
            secondary.unlink()
            matrix.run_target("missing-lock-per-package-use-repo-error", ["build", "//:app_core", "--lockfile_mode=update"], expect_failure=True, framed=False)
            matrix.run_target("missing-lock-per-package-pub-get-all-error", ["run", "@rules_flutter_core//flutter:pub_get_all", "--lockfile_mode=update"], expect_failure=True, framed=False)
        finally:
            secondary.write_bytes(saved_git_lock)

        old_sdk_lock = repo / "tools/ci/fixtures/archive_consumer_flutter_3_47.pubspec.lock"
        saved_lock = lock.read_bytes()
        try:
            lock.write_bytes(old_sdk_lock.read_bytes())
            matrix.case(
                "3.47-lock-under-3.50-sdk",
                expect_failure=True,
                expected_text="flutter_test from sdk depends on stack_trace",
            )
        finally:
            lock.write_bytes(saved_lock)

        print("Pub lock matrix: {} cases passed".format(matrix.index))
    finally:
        if workspace.exists():
            subprocess.run(
                [bazel, "--output_base=" + str(output_base), "clean", "--expunge"],
                cwd=workspace,
                check=False,
            )
        shutil.rmtree(directory, ignore_errors=True)


def selftest():
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp) / "pubspec.yaml"
        path.write_text("dependencies:\n  cupertino_icons: ^1.0.8\n")
        add_dependency(path, "  cupertino_icons: ^1.0.8", "meta", "^1.18.3")
        if "meta: ^1.18.3" not in path.read_text():
            raise AssertionError("dependency mutation did not persist")
        replace_once(path, "meta: ^1.18.3", "meta: ^1.19.0")
        if "meta: ^1.19.0" not in path.read_text():
            raise AssertionError("unique replacement did not persist")
        try:
            replace_once(path, "absent", "unused")
        except RuntimeError:
            pass
        else:
            raise AssertionError("non-unique replacement was accepted")
    print("PASS Pub lock matrix selftest")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--selftest", action="store_true")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--bazel", default=os.environ.get("BAZEL", "bazel"))
    parser.add_argument("--log-dir", type=Path, default=Path(tempfile.gettempdir()) / "pub-lock-case-matrix")
    args = parser.parse_args(argv)
    if args.selftest:
        return selftest()
    args.log_dir.mkdir(parents=True, exist_ok=True)
    run_matrix(args.root.resolve(), args.bazel, args.log_dir.resolve())
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        print("FAIL Pub lock matrix: {}".format(error), file=sys.stderr)
        raise SystemExit(1)
