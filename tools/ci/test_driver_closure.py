#!/usr/bin/env python3
"""Compiles the test-kernel driver and the metadata parser from Flutter's own pubspec.lock.

For one Flutter release: takes the pub closure from the lock (version and sha256), the compiler
packages from the Dart SDK source archive, compiles both programs with that SDK's frontend_server,
and compares the driver's one-shot output with frontend_server's on the kernel fixture.
Exits 1 when a required step fails. --plant corrupts the reference, so the run must fail.
"""

import argparse
import filecmp
import hashlib
import io
import json
import pathlib
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.request
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
CORE = ROOT / "rules_flutter_core"
DRIVER = CORE / "flutter/private/test_kernel_driver/driver.dart"
PARSER = CORE / "flutter/private/test_metadata/parser.dart"
FIXTURE = CORE / "tests/test_kernel_driver"
CONFORMANCE = CORE / "tests/flutter_test_conformance/test"
SDK_PKGS = ["_fe_analyzer_shared", "build_integration", "front_end", "kernel", "vm"]
STORAGE = "https://storage.googleapis.com/flutter_infra_release/flutter"
RAW = "https://raw.githubusercontent.com"
HOST = "darwin-arm64" if platform.system() == "Darwin" else "linux-x64"


def get(url):
    for attempt in range(6):
        try:
            with urllib.request.urlopen(url, timeout=180) as response:
                return response.read()
        except urllib.error.HTTPError as error:
            if error.code == 404 or attempt == 5:
                raise RuntimeError(f"{url}: {error}") from error
        except OSError:
            if attempt == 5:
                raise
        time.sleep(5 * (attempt + 1))


def untar(data, dest, strip):
    """Unpacks a .tar.gz, dropping `strip` leading path components."""
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tf:
        for member in tf.getmembers():
            parts = pathlib.PurePosixPath(member.name).parts[strip:]
            if parts and (member.isdir() or member.isfile()):
                member.name = "/".join(parts)
                tf.extract(member, dest, filter="data")


def unzip(url, dest):
    with zipfile.ZipFile(io.BytesIO(get(url))) as archive:
        for info in archive.infolist():
            path = archive.extract(info, dest)
            mode = info.external_attr >> 16
            if mode and not info.is_dir():
                pathlib.Path(path).chmod(mode)


def hosted_packages(lock):
    pattern = (r'^  (\S+):\n    dependency:.*\n    description:\n      name: \S+\n'
               r'      sha256: "?(\w+)"?\n      url: .*\n    source: hosted\n    version: "?([^"\n]+)"?')
    return {m[1]: (m[3], m[2]) for m in re.finditer(pattern, lock, re.M)}


def runtime_deps(pubspec):
    block = re.search(r"^dependencies:[ \t]*\n((?:[ \t]+.*\n|[ \t]*#.*\n|\n)*)", pubspec + "\n", re.M)
    return re.findall(r"^  (\w+):", block[1], re.M) if block else []


def language_version(pubspec):
    return re.search(r"""^environment:\n(?:[ \t]+.*\n|#.*\n|\n)*?[ \t]+sdk:\D*(\d+\.\d+)""", pubspec, re.M)[1]


class Release:
    def __init__(self, version, work):
        self.version, self.work = version, work
        raw = f"{RAW}/flutter/flutter/{version}"
        self.lock = hosted_packages(get(f"{raw}/pubspec.lock").decode())
        declared = re.search(r"'dart_revision':\s*'(\w+)'", get(f"{raw}/DEPS").decode())[1]
        engine = get(f"{raw}/bin/internal/engine.version").decode().strip()
        self.engine = json.loads(get(f"{STORAGE}/{engine}/engine_stamp.json"))["content_hash"]
        unzip(f"{STORAGE}/{self.engine}/dart-sdk-{HOST}.zip", work)
        unzip(f"{STORAGE}/{self.engine}/flutter_patched_sdk.zip", work)
        self.sdk = work / "dart-sdk"
        self.revision = (self.sdk / "revision").read_text().strip()
        if self.revision != declared:
            raise RuntimeError(f"dart-sdk/revision {self.revision} != DEPS dart_revision {declared}")
        start = time.time()
        archive = get(f"https://github.com/dart-lang/sdk/archive/{self.revision}.tar.gz")
        self.archive_sha256 = hashlib.sha256(archive).hexdigest()
        untar(archive, work / "sdk", 1)
        self.archive_seconds = round(time.time() - start, 1)
        self.deps = (work / "sdk/DEPS").read_text()
        self.git_seconds, self.git_differences = self.sparse_git()

    def sparse_git(self):
        """Fetches only the compiler packages with git; returns (seconds, files that differ from the archive)."""
        repo = self.work / "sdk-git"
        start = time.time()

        def git(*args):
            return subprocess.run(["git", "-C", repo, *args], check=True, capture_output=True, text=True).stdout

        repo.mkdir()
        git("init", "-q")
        git("remote", "add", "origin", "https://github.com/dart-lang/sdk.git")
        git("config", "core.sparseCheckout", "true")
        (repo / ".git/info/sparse-checkout").write_text(
            "".join(f"/pkg/{name}/lib/\n/pkg/{name}/pubspec.yaml\n" for name in SDK_PKGS))
        git("fetch", "-q", "--depth=1", "--filter=blob:none", "origin", self.revision)
        git("checkout", "-q", "--detach", "FETCH_HEAD")
        if git("rev-parse", "HEAD").strip() != self.revision:
            raise RuntimeError("git fetched another commit")
        seconds = round(time.time() - start, 1)

        def files(root):
            return {str(path.relative_to(root)): path.read_bytes() for name in SDK_PKGS
                    for path in [root / "pkg" / name / "pubspec.yaml", *(root / "pkg" / name / "lib").rglob("*")] if path.is_file()}

        fetched, archived = files(repo), files(self.work / "sdk")
        return seconds, sorted(name for name in fetched.keys() | archived.keys() if fetched.get(name) != archived.get(name))

    def dep_rev(self, name):
        return re.search(rf'"{name}":\s*"(\w+)"', self.deps)[1]

    def pub(self, name, version, sha256):
        root = f"pub/{name}-{version}/"
        if not (self.work / root).exists():
            data = get(f"https://pub.dev/api/archives/{name}-{version}.tar.gz")
            if hashlib.sha256(data).hexdigest() != sha256:
                raise RuntimeError(f"{name}-{version}: sha256 differs from the lock")
            untar(data, self.work / root, 0)
        return root

    def git(self, repo, rev, path):
        if not (self.work / repo).exists():
            untar(get(f"https://github.com/dart-lang/{repo}/archive/{rev}.tar.gz"), self.work / repo, 1)
        return f"{repo}/{path}/"

    def closure(self, roots, sdk_packages, overrides):
        """Walks runtime dependencies from `roots`; returns {name: root directory}."""
        found, queue = {}, list(roots)
        while queue:
            name = queue.pop()
            if name in found:
                continue
            if name in sdk_packages:
                found[name] = f"sdk/pkg/{name}/"
            elif name in overrides:
                found[name] = overrides[name]()
            else:
                found[name] = self.pub(name, *self.lock[name])
            queue += runtime_deps((self.work / found[name] / "pubspec.yaml").read_text())
        return found

    def compile(self, label, main, packages, with_language_version):
        """Same argv as _frontend_compile. Returns (dill or None, compiler output)."""
        entries = []
        for name, root in sorted(packages.items()):
            entry = {"name": name, "rootUri": root, "packageUri": "lib/"}
            if with_language_version:
                entry["languageVersion"] = language_version((self.work / root / "pubspec.yaml").read_text())
            entries.append(entry)
        (self.work / "package_config.json").write_text(json.dumps({"configVersion": 2, "packages": entries}))
        shutil.copy(main, self.work / main.name)
        out = self.work / f"{label}.dill"
        result = subprocess.run([
            self.sdk / "bin/dartaotruntime", self.sdk / "bin/snapshots/frontend_server_aot.dart.snapshot",
            "--target=vm", "--no-print-incremental-dependencies",
            "--platform=vm_platform_strong.dill", f"--sdk-root={self.sdk}/lib/_internal/",
            f"-Dsdk_hash={self.revision[:10]}", f"--filesystem-root={self.work}",
            "--filesystem-scheme=org-dartlang-root", "--packages=org-dartlang-root:///package_config.json",
            f"--output-dill={out}", f"org-dartlang-root:///{main.name}",
        ], capture_output=True, text=True)
        log = result.stdout + result.stderr
        return (out if result.returncode == 0 and out.exists() else None), log

    def identity(self, driver, entry, defines, plant):
        """True when the driver's one-shot output equals frontend_server's, as identity.bzl checks."""
        out = pathlib.Path(tempfile.mkdtemp(dir=self.work))
        shared = [
            "--sdk-root", f"{self.work}/flutter_patched_sdk/", "--target", "flutter",
            "--no-print-incremental-dependencies", "-Ddart.vm.profile=false", "-Ddart.vm.product=false",
            "--enable-asserts", "--track-widget-creation", "--no-link-platform", *defines,
            "--filesystem-root", ".", "--filesystem-scheme", "org-dartlang-root",
            "--packages", "org-dartlang-root:///package_config.json",
        ]
        frontend = [self.sdk / "bin/dartaotruntime", self.sdk / "bin/snapshots/frontend_server_aot.dart.snapshot"]

        def run(args):
            subprocess.run([str(a) for a in args], cwd=FIXTURE, check=True, stdout=subprocess.DEVNULL)

        run([*frontend, *shared, "--output-dill", out / "seed.dill", "package:kernel_fixture/seed.dart"])
        seeded = [*shared, "--import-dill", out / "seed.dill", "--split-output-by-packages", "--no-embed-source-text"]
        run([*frontend, *seeded, "--output-dill", out / "kernel.dill", f"org-dartlang-root:///{entry}"])
        reference = (out / "kernel.dill-main.dilp").read_bytes()
        for piece in (out / "kernel.dill-packages").read_text().split():
            if piece != "main":
                reference += (out / f"kernel.dill-{piece}.dilp").read_bytes()
        if plant:
            reference = reference[:-1] + bytes([reference[-1] ^ 1])
        (out / "reference.dill").write_bytes(reference)
        run([self.sdk / "bin/dart", driver, *seeded, "--entry-scheme", "org-dartlang-root",
             "--entry-path", entry, "--output-dill", out / "driver.dill"])
        return bool(reference) and filecmp.cmp(out / "reference.dill", out / "driver.dill", shallow=False)

    def parse(self, parser, label):
        """The parser's output, or its error, for each annotated conformance test."""
        results = {}
        for test in sorted(CONFORMANCE.glob("*_test.dart")):
            if not re.search(r"^@(TestOn|Tags|Timeout|Skip|OnPlatform|Retry)", test.read_text(), re.M):
                continue
            out = self.work / f"{label}.metadata.dart"
            out.unlink(missing_ok=True)
            result = subprocess.run([self.sdk / "bin/dart", parser, test.name, test, out], capture_output=True, text=True)
            results[test.name] = out.read_text() if result.returncode == 0 else f"exit {result.returncode}: {result.stderr}"
        return results


def pins():
    namespace = {}
    exec((CORE / "flutter/private/test_kernel_driver/pins.bzl").read_text().split("def version_key")[0], namespace)
    return namespace


def main():
    args = argparse.ArgumentParser()
    args.add_argument("version")
    args.add_argument("--plant", action="store_true")
    args = args.parse_args()
    work = pathlib.Path(tempfile.mkdtemp(prefix="driver-closure-")).resolve()
    row, failed = {"flutter": args.version, "host": HOST}, []
    try:
        release = Release(args.version, work)
        row |= {"dart_revision": release.revision, "engine": release.engine, "sdk_archive_sha256": release.archive_sha256,
                "archive seconds": release.archive_seconds, "git seconds": release.git_seconds,
                "git differs from archive": release.git_differences}
        if release.git_differences:
            failed.append("git sources")
        pinned = pins()

        git = {
            "package_config": lambda: release.git("tools", release.dep_rev("tools_rev"), "pkgs/package_config"),
            "record_use": lambda: release.git("native", release.dep_rev("native_rev"), "pkgs/record_use"),
        }
        arms = {"lock": {}, "git package_config": ["package_config"], "git record_use": ["record_use"], "git both": list(git)}
        driver = None
        for arm, names in arms.items():
            packages = release.closure(SDK_PKGS, SDK_PKGS, {name: git[name] for name in names})
            dill, log = release.compile("driver", DRIVER, packages, False)
            row[f"driver: {arm}"] = "compiles" if dill else "FAILS"
            if not dill:
                print(f"--- driver, {arm}\n{log[:6000]}")
                continue
            row["driver arm"], row["driver closure"], driver = arm, packages, dill
            break
        if not driver:
            failed.append("driver compile")
        else:
            row["driver sha256"] = hashlib.sha256(driver.read_bytes()).hexdigest()
            row["plain identical"] = release.identity(driver, "test/plain_test.dart", [], args.plant)
            row["defines identical"] = release.identity(
                driver, "test/defines_test.dart", ["-DFIXTURE_ENABLED=true", "-DFIXTURE_NAME=bazel"], args.plant)
            failed += [key for key in ("plain identical", "defines identical") if not row[key]]
            dill, log = release.compile("driver_lang", DRIVER, packages, True)
            row["driver with languageVersion"] = "compiles" if dill else "FAILS"
            if not dill:
                print(f"--- driver, languageVersion\n{log[:6000]}")

        control = pinned["PINS"].get(args.version)
        if control:
            for name, version, sha256 in control["pub_archives"]:
                release.pub(name, version, sha256)
            release.git("native", control["native_commit"], "pkgs/record_use")
            dill, _ = release.compile("driver_pins", DRIVER, {name: root for name, root, _ in control["packages"]}, False)
            row["control driver sha256"] = hashlib.sha256(dill.read_bytes()).hexdigest()

        packages = release.closure(["test_core"], [], {})
        row["parser closure"] = packages
        parser, log = release.compile("parser", PARSER, packages, True)
        row["parser: lock"] = "compiles" if parser else "FAILS"
        if not parser:
            print(f"--- parser\n{log[:6000]}")
            failed.append("parser compile")
        bare, log = release.compile("parser_bare", PARSER, packages, False)
        row["parser without languageVersion"] = "compiles" if bare else "FAILS"
        newest = {name: release.pub(name, version, sha256) for name, version, sha256, _ in pinned["PARSER_PINS"]["3.50.1"]["pub_archives"]}
        row["parser closure differs from 3.50.1 pins"] = sorted(set(packages.values()) ^ set(newest.values()))
        old, log = release.compile("parser_pins", PARSER, newest, True)
        row["parser: 3.50.1 pins"] = "compiles" if old else "FAILS"
        if parser:
            got = release.parse(parser, "lock")
            row["parsed files"] = {name: text.splitlines()[-1][:200] for name, text in got.items()}
            if old:
                row["parser output equals 3.50.1 pins"] = got == release.parse(old, "pins")
        row["failed"] = failed
        print("ROW " + json.dumps(row))
    finally:
        shutil.rmtree(work, ignore_errors=True)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
