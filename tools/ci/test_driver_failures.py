#!/usr/bin/env python3
"""Plant failures of the test-kernel driver's fetch and compile check, and check what consumers see.

Uses examples/no_plugins in two scratch output bases: one that evaluates the archive pin with the
archive blocked, and one that never runs in lock update mode. Bazel reuses a stored extension
result after an update, so only the second notices a missing pin.
"""
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
APP = ROOT / "examples/no_plugins"
CORE_CONSUMER = ROOT / "tests/core_consumer"
PRIVATE = ROOT / "rules_flutter_core/flutter/private"
RULE = PRIVATE / "test_kernel_driver.bzl"
SDK_PINS = PRIVATE / "sdk_pins.bzl"
SDK_TREE = PRIVATE / "sdk_tree.bzl"
DRIVER_DART = PRIVATE / "test_kernel_driver/driver.dart"
PARSER_DART = PRIVATE / "test_metadata/parser.dart"
LOCK = APP / "MODULE.bazel.lock"
CORE_LOCK = CORE_CONSUMER / "MODULE.bazel.lock"
APP_BUILD = APP / "BUILD.bazel"
EDITED = [RULE, SDK_PINS, SDK_TREE, DRIVER_DART, PARSER_DART, LOCK, CORE_LOCK, APP_BUILD]

BAZEL = os.environ.get("BAZEL", "bazel")
DRIVER = "@rules_flutter_core//flutter/private/test_kernel_driver:driver"
PARSER = "@rules_flutter_core//flutter/private/test_metadata:parser"
OPT_OUT = "--@rules_flutter_core//flutter:test_kernel_compiler=frontend_server"
MIRROR = "--downloader_config"
ARCHIVE = "cannot download https://github.com/dart-lang/sdk/archive/"
CHECK = "the compile check failed with exit code "
FALLBACK = "falling back to frontend_server"
NO_SDK = "The root module must declare flutter.sdk(version"
STRICT = "--lockfile_mode=error"
REFUSED = "Connection refused"
# Remote and disk hits would hide which compiler ran.
UNCACHED = ["--nocache_test_results", "--disk_cache=", "--noremote_accept_cached"]


def fail(message, output=""):
    raise SystemExit("{}\nFAIL: {}".format(output[-6000:], message))


class Base:
    """A module run in a scratch output base."""

    def __init__(self, work, name, module):
        self.path, self.module = work / name, module

    def run(self, *args):
        command, rest = args[0], args[1:]
        # A shared contents cache could serve a repository that a case needs fetched.
        done = subprocess.run(
            [BAZEL, "--output_base=" + str(self.path), command, "--repo_contents_cache=", "--color=no", *rest],
            cwd=self.module, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        )
        return done.returncode, done.stdout

    def ok(self, *args, says=()):
        code, output = self.run(*args)
        if code:
            fail("expected success: " + " ".join(args), output)
        self.check(args, output, says)
        return output

    def fails(self, *args, says, never=()):
        code, output = self.run(*args)
        if not code:
            fail("expected failure: " + " ".join(args), output)
        self.check(args, output, says)
        for text in never:
            if text in output:
                fail("{!r} must not appear: {}".format(text, " ".join(args)), output)

    def check(self, args, output, says):
        for text in says:
            if text not in output:
                fail("missing {!r}: {}".format(text, " ".join(args)), output)

    def shutdown(self):
        subprocess.run([BAZEL, "--output_base=" + str(self.path), "shutdown"], cwd=self.module, capture_output=True)

    def external(self, suffix):
        return sorted(p for p in (self.path / "external").glob("*" + suffix) if not p.name.startswith("@"))


def replace(path, old, new):
    text = path.read_text()
    if text.count(old) != 1:
        fail("{} has {} matches for {!r}".format(path.name, text.count(old), old))
    path.write_text(text.replace(old, new))


def edit_pin(text, change):
    """The lock with the driver's facts changed; there must be exactly one version pinned."""
    data = json.loads(text)
    keys = [key for key in data.get("facts", {}) if key.endswith("%test_driver_archive_pin")]
    if len(keys) != 1 or len(data["facts"][keys[0]]) != 1:
        fail("expected one driver pin in the lock, found {}".format(keys))
    change(data["facts"], keys[0])
    return json.dumps(data, indent=2) + "\n"


def runners(path):
    text, decoder, position, found = path.read_text(), json.JSONDecoder(), 0, []
    while text[position:].strip():
        position += len(text[position:]) - len(text[position:].lstrip())
        entry, position = decoder.raw_decode(text, position)
        spawn = entry.get("spawn", entry)
        if spawn.get("mnemonic") == "DartTestKernel":
            tool = any(i.get("path", "").endswith("/driver.dill") and i.get("isTool") for i in spawn.get("inputs", []))
            found.append((spawn.get("runner"), tool))
    return found


def test_with(base, log, worker, *flags):
    """Runs the uncached tests and checks which compiler built every kernel."""
    log.unlink(missing_ok=True)
    output = base.ok("test", STRICT, *UNCACHED, "--execution_log_json_file=" + str(log), *flags, "//:tests")
    kernels = runners(log)
    if not kernels or any((runner == "worker", tool) != (worker, worker) for runner, tool in kernels):
        fail("expected {} kernels, got {}".format("worker" if worker else "frontend_server", kernels), output)
    if (FALLBACK in output) != (not worker and OPT_OUT not in flags):
        fail("wrong fallback warning", output)
    return output


def main():
    originals = {path: path.read_bytes() for path in EDITED}
    work = Path(tempfile.mkdtemp()).resolve()
    recording, strict = Base(work, "recording", APP), Base(work, "strict", APP)
    no_sdk = Base(work, "no-sdk", CORE_CONSUMER)
    times, started = [], [time.monotonic()]

    def done(case):
        times.append((case, time.monotonic() - started[0]))
        print("OK: {} ({:.0f} s)".format(*times[-1]), flush=True)
        started[0] = time.monotonic()

    def restore(*paths):
        for path in paths:
            path.write_bytes(originals[path])

    def downloader(name, text):
        config = work / name
        config.write_text(text)
        return "--downloader_config=" + str(config)

    try:
        # Bazel retries a refused connection for over a minute; a blocked host fails at once, without a warning.
        refused = downloader("refused.cfg", "rewrite github.com/dart-lang/sdk/archive/(.*) localhost:1/$1\n")
        no_archive = downloader("archive.cfg", "rewrite github.com/dart-lang/sdk/archive/(.*) blocked.invalid/$1\nblock blocked.invalid\n")
        no_pub = downloader("pub.cfg", "rewrite pub.dev/api/archives/(.*) blocked.invalid/$1\nblock blocked.invalid\n")
        exec_log = work / "exec.json"

        # A lock written before the pin existed, as an upgrading consumer has.
        facts = json.loads(LOCK.read_text()).get("facts", {})
        if any(key.endswith("%test_driver_archive_pin") for key in facts):
            LOCK.write_text(edit_pin(LOCK.read_text(), lambda all_facts, key: all_facts.pop(key)))
        recording.fails("mod", "deps", "--lockfile_mode=update", refused, says=[ARCHIVE, REFUSED, MIRROR, OPT_OUT])
        done("archive blocked while recording the pin")

        recording.ok("mod", "deps", "--lockfile_mode=update")
        pinned = LOCK.read_text()
        test_with(recording, exec_log, False, OPT_OUT, no_archive)
        fetched = recording.external("+test_kernel_driver_src") + recording.external("+test_kernel_driver_check")
        if fetched:
            fail("the opt-out fetched {}".format(fetched))
        recording.shutdown()
        done("opt-out runs tests without fetching the driver")

        LOCK.write_text(edit_pin(pinned, lambda all_facts, key: all_facts.pop(key)))
        strict.ok("build", "--nobuild", STRICT, "//:core")
        strict.fails("test", STRICT, "//:tests", says=["has changed its facts", "bazel mod deps --lockfile_mode=update"])
        LOCK.write_text(pinned)
        done("strict lock without the pin")

        [recorded_pin] = next(
            values for key, values in json.loads(pinned)["facts"].items()
            if key.endswith("%test_driver_archive_pin")
        ).values()
        wrong_revision = "0" * 40
        if wrong_revision == recorded_pin["dart_revision"]:
            wrong_revision = "1" * 40

        def wrong_dart_revision(all_facts, key):
            [pin] = all_facts[key].values()
            pin["dart_revision"] = wrong_revision

        LOCK.write_text(edit_pin(pinned, wrong_dart_revision))
        strict.fails(
            "build", "--nobuild", STRICT, DRIVER,
            says=[
                "MODULE.bazel.lock records Dart revision " + wrong_revision,
                "but the Flutter SDK has " + recorded_pin["dart_revision"],
                "Remove the test_driver_archive_pin entry from the lock",
                "bazel mod deps --lockfile_mode=update",
            ],
        )
        LOCK.write_text(edit_pin(LOCK.read_text(), lambda all_facts, key: all_facts.pop(key)))
        recording.ok("mod", "deps", "--lockfile_mode=update")
        recording.shutdown()
        repaired = json.loads(LOCK.read_text())
        [repaired_pin] = next(
            values for key, values in repaired["facts"].items()
            if key.endswith("%test_driver_archive_pin")
        ).values()
        if repaired_pin["dart_revision"] != recorded_pin["dart_revision"]:
            fail("the update instruction did not repair the Dart revision", json.dumps(repaired_pin))
        strict.ok("build", "--nobuild", STRICT, DRIVER)
        LOCK.write_text(pinned)
        done("wrong Dart revision, then repaired lock")

        with DRIVER_DART.open("a") as driver:
            driver.write("\nvoid _planted() => _doesNotExist();\n")
        output = test_with(strict, exec_log, False)
        warning = output[output.index(FALLBACK):]
        if "driver.dart:" not in warning or "'_doesNotExist'" not in warning or re.search(r"^result |[0-9a-f]{8}-[0-9a-f]{4}-", warning[:400], re.M):
            fail("the warning must show the compile error and no protocol lines", output)
        restore(DRIVER_DART)
        test_with(strict, exec_log, True)
        done("driver that does not compile, then restored")

        def check_fails(says):
            strict.fails("build", "--nobuild", STRICT, DRIVER, says=[*says, OPT_OUT], never=[FALLBACK, MIRROR])

        replace(RULE, '    _write_build(rctx, "driver.dart", packages)\n',
                '    _write_build(rctx, "driver.dart", packages)\n    rctx.file("package_config.json", "not json")\n')
        check_fails([CHECK + "254", "Problem in packages configuration file"])
        restore(RULE)
        replace(RULE, 'str(rctx.path("driver-check.dill"))', 'str(rctx.path("absent/driver-check.dill"))')
        check_fails([CHECK + "255", "PathNotFoundException"])
        restore(RULE)
        strict.ok("build", "--nobuild", STRICT, DRIVER)
        done("broken compile checks")

        # The same SDK label, revision and lock, with other bytes.
        replace(SDK_TREE, 'ctx.symlink("bin/cache/dart-sdk/lib/_internal/vm_platform_strong.dill", "vm_platform_strong.dill")',
                'ctx.file("vm_platform_strong.dill", "not a kernel")')
        check_fails([CHECK + "255", "Not a .dill file"])
        restore(SDK_TREE)
        strict.ok("build", "--nobuild", STRICT, DRIVER)
        done("changed compiler file, then restored")

        def refetch(*args, target=DRIVER, **expected):
            source = DRIVER_DART if target == DRIVER else PARSER_DART
            source.write_bytes(originals[source] + "// {}\n".format(time.time_ns()).encode())
            strict.fails("build", "--nobuild", STRICT, *args, target, **expected)
            restore(source)

        empty = "--repository_cache=" + str(work / "empty")
        refetch(empty, no_archive, says=[ARCHIVE, MIRROR, OPT_OUT])
        refetch(empty, no_pub, says=["cannot download https://pub.dev/api/archives/", MIRROR, OPT_OUT])
        refetch(empty, no_pub, target=PARSER, says=["cannot download https://pub.dev/api/archives/", MIRROR], never=[OPT_OUT])
        done("blocked downloads")

        def zero(all_facts, key):
            [pin] = all_facts[key].values()
            pin["sdk_sha256"] = "0" * 64

        LOCK.write_text(edit_pin(pinned, zero))
        strict.fails("build", "--nobuild", STRICT, DRIVER, says=["Checksum was", ARCHIVE])
        LOCK.write_text(pinned)
        replace(RULE, "        for name in wave:\n            if name in local:", '        hosted.pop("collection", None)\n        for name in wave:\n            if name in local:')
        strict.fails("build", "--nobuild", STRICT, DRIVER, says=["pubspec.lock has no hosted package collection"], never=[FALLBACK])
        restore(RULE)
        done("wrong sha256 and missing package")

        replace(SDK_PINS, "    host = _host_key(module_ctx)\n", "    host = None\n")
        unsupported = "Flutter SDK provisioning does not support host"
        strict.ok("mod", "deps", STRICT, no_archive)
        with APP_BUILD.open("a") as build:
            build.write('\nfilegroup(name = "unrelated_probe")\n')
        strict.ok("build", STRICT, no_archive, "//:unrelated_probe")
        restore(APP_BUILD)
        for target in [DRIVER, PARSER]:
            strict.fails("build", "--nobuild", STRICT, no_archive, target, says=[unsupported])
        strict.ok("mod", "deps", "--lockfile_mode=update", no_archive)
        if LOCK.read_text() != pinned:
            fail("an unsupported host changed the lock")
        restore(SDK_PINS)
        done("unsupported host")

        no_sdk.ok("mod", "deps", "--lockfile_mode=" + os.environ.get("BAZEL_LOCKFILE_MODE", "error"), no_archive)
        lock = CORE_LOCK.read_text()
        no_sdk.ok("mod", "deps", STRICT, no_archive)
        no_sdk.ok("build", STRICT, no_archive, "//:core_action")
        for target in [DRIVER, PARSER]:
            no_sdk.fails("build", "--nobuild", STRICT, no_archive, target, says=[NO_SDK])
        if CORE_LOCK.read_text() != lock:
            fail("a consumer without an SDK changed its lock")
        done("no SDK selected")
    finally:
        restore(*EDITED)
        for base in [recording, strict, no_sdk]:
            if base.path.exists():
                base.shutdown()
        for directory, _, _ in os.walk(work):
            os.chmod(directory, 0o700)
        shutil.rmtree(work, ignore_errors=True)
    print("OK: {} cases in {:.0f} s".format(len(times), sum(seconds for _, seconds in times)))


if __name__ == "__main__":
    # Raise on termination too, so the sources are restored and the output bases removed.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    main()
