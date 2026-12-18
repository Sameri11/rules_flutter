#!/usr/bin/env python3
"""Guard standalone native-hook action counts and manifest-only inputs."""

import argparse
import re
import subprocess
import sys


class GuardError(ValueError):
    pass


def _actions(output):
    return [part for part in output.split("action '")[1:] if part.startswith("FlutterStandaloneHooks ")]


def _inputs(action):
    lines = action.splitlines()
    start = next((i for i, line in enumerate(lines) if line.strip().startswith("Inputs:")), None)
    if start is None:
        raise GuardError("hooks action has no Inputs section")
    values = [lines[start].partition(":")[2]]
    for line in lines[start + 1:]:
        if line.strip().startswith(("Outputs:", "Mnemonic:", "Command Line:")):
            break
        values.append(line)
    return "\n".join(values)


def _input_paths(action):
    return [
        item.strip().strip("[]")
        for item in _inputs(action).split(",")
        if item.strip().strip("[]")
    ]


def _is_dart_toolchain_input(path):
    if not path.startswith("external/"):
        return False
    repository = path.split("/", 2)[1]
    return (
        repository.endswith("flutter_sdk") or
        repository.startswith("sameri11_rules_flutter_core++pub+flutter_tools-") or
        path.endswith("/flutter/private/standalone_native_hooks.dart")
    )


def _platform_surface(action):
    lines = action.splitlines()
    surface = []
    in_command = False
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("Command Line:"):
            in_command = True
        elif stripped.startswith(("Inputs:", "Outputs:", "Environment Variables:")):
            in_command = False
        if line == lines[0] or stripped.startswith(("Mnemonic:", "Configuration:", "ActionKey:")) or in_command:
            if not _is_dart_toolchain_input(stripped.rstrip(" \\").strip("'\"")):
                surface.append(line)
    return "\n".join(surface)


def check(output, returncode, target, expected_count, manifest_only=False):
    if returncode:
        raise GuardError("aquery failed for {} with status {}: {}".format(target, returncode, output.strip()))
    actions = _actions(output)
    if not output.strip():
        raise GuardError("aquery returned no actions for {}".format(target))
    if not actions and expected_count:
        raise GuardError("aquery returned no FlutterStandaloneHooks actions for {}".format(target))
    if len(actions) != expected_count:
        raise GuardError("{} has {} FlutterStandaloneHooks actions; expected {}".format(target, len(actions), expected_count))
    if manifest_only:
        for action in actions:
            for path in _input_paths(action):
                if path.endswith(".so") or (path.endswith(".dart") and not _is_dart_toolchain_input(path)):
                    raise GuardError("{} hooks action has a non-toolchain .dart or .so input: {}".format(target, path))
    return len(actions)


def selftest():
    valid = "action 'FlutterStandaloneHooks //demo'\n  Inputs: [external/sameri11_rules_flutter_core++flutter+flutter_sdk/dart-sdk/lib/ffi/abi.dart, manifest.json]\n  Command Line: --target-os=fake\n  Outputs:\n    hooks.json\n"
    check(valid, 0, "demo", 1, manifest_only=True)
    planted = valid.replace("manifest.json", "bad.so")
    planted_dart = valid.replace("manifest.json", "package/hook.dart")
    try:
        check(planted_dart, 0, "demo", 1, manifest_only=True)
    except GuardError:
        pass
    else:
        raise GuardError("guard accepted a planted hook .dart input")
    try:
        check(planted, 0, "demo", 1, manifest_only=True)
    except GuardError:
        pass
    else:
        raise GuardError("guard accepted a planted .so input")
    for count in (1, 0):
        for output, status, label in (("query failed", 1, "query error"), ("", 0, "empty result")):
            try:
                check(output, status, "demo", count)
            except GuardError:
                pass
            else:
                raise GuardError("guard accepted {} for count {}".format(label, count))
    payload = "action 'FlutterStandalonePayload //empty'\n  Mnemonic: FlutterStandalonePayload\n"
    check(payload, 0, "empty", 0)
    try:
        check(valid + payload, 0, "empty", 0)
    except GuardError:
        pass
    else:
        raise GuardError("guard accepted a hooks action for an empty recipe")
    fake_action = "action 'FlutterStandaloneHooks //fake'\n  Inputs: [native_outputs.json]\n  Command Line: --target-os=fake\n  Outputs:\n    assets.zip\n"
    if re.search(r"\b(?:android|arm64|armeabi|x86_64|ndk|abi)\b", _platform_surface(fake_action), re.IGNORECASE):
        raise GuardError("fake-platform guard rejected a neutral action")
    planted_platform = fake_action.replace("--target-os=fake", "--target-os=android")
    if not re.search(r"\b(?:android|arm64|armeabi|x86_64|ndk|abi)\b", _platform_surface(planted_platform), re.IGNORECASE):
        raise GuardError("fake-platform guard accepted a planted platform term")
    print("PASS: hooks graph guard rejects a planted .so input and platform leak, query error, and empty result")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bazel", default="bazel")
    parser.add_argument("--target")
    parser.add_argument("--count", type=int, default=1)
    parser.add_argument("--manifest-only", action="store_true")
    parser.add_argument("--no-platform-terms", action="store_true")
    parser.add_argument("--fixture-compiles", action="store_true")
    parser.add_argument("--selftest", action="store_true")
    args, bazel_args = parser.parse_known_args()
    if bazel_args[:1] == ["--"]:
        bazel_args = bazel_args[1:]
    if args.selftest:
        selftest()
        return
    if not args.target:
        parser.error("--target is required unless --selftest is used")
    mnemonic = "FlutterStandalone(Hooks|Payload)" if args.no_platform_terms or args.count == 0 else "FlutterStandaloneHooks"
    expression = "mnemonic('{}', deps({}))".format(mnemonic, args.target)
    result = subprocess.run(
        [args.bazel, "aquery", expression, "--output=text", "--include_artifacts", *bazel_args],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    if result.returncode:
        raise GuardError("aquery failed for {} with status {}: {}".format(args.target, result.returncode, result.stderr.strip()))
    count = check(result.stdout, result.returncode, args.target, args.count, args.manifest_only)
    if args.no_platform_terms or args.count == 0:
        actions = result.stdout.split("action '")[1:]
        if not any(re.search(r"^\s*Mnemonic:\s*FlutterStandalonePayload\s*$", action, re.MULTILINE) for action in actions):
            raise GuardError("{} has no FlutterStandalonePayload action".format(args.target))
    if args.no_platform_terms:
        for action in actions:
            if not re.search(r"^\s*Mnemonic:\s*FlutterStandalone(?:Hooks|Payload)\s*$", action, re.MULTILINE):
                continue
            match = re.search(r"\b(?:android|arm64|armeabi|x86_64|ndk|abi)\b", _platform_surface(action), re.IGNORECASE)
            if match:
                raise GuardError("{} hooks action contains platform term {!r}".format(args.target, match.group()))
    if args.fixture_compiles:
        expression = "mnemonic('CppCompile', deps({}))".format(args.target)
        result = subprocess.run(
            [args.bazel, "aquery", expression, "--output=text", "--include_artifacts", *bazel_args],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        if result.returncode:
            raise GuardError("fixture compile aquery failed: {}".format(result.stderr.strip()))
        compiles = [
            action for action in result.stdout.split("action '")[1:]
            if action.startswith("Compiling fixtures/link_fixture/src/fixture.c")
        ]
        configurations = set()
        for action in compiles:
            inputs = _inputs(action)
            if "fixtures/link_fixture/src/fixture.c" not in inputs or not re.search(r"external/[^/]*androidndk/.*clang", inputs):
                raise GuardError("fixture compile does not declare its source and NDK compiler")
            if re.search(r"/(?:Users|home)/|ANDROID_(?:HOME|NDK_HOME|SDK_ROOT)", action):
                raise GuardError("fixture compile depends on a host path or SDK environment")
            match = re.search(r"^\s*Configuration:\s*(.+)$", action, re.MULTILINE)
            if match:
                configurations.add(match.group(1))
        if len(configurations) < 3:
            raise GuardError("fixture compiles do not cover three slice configurations")
        print("PASS: fixture compiles declare their source and toolchain in {} configurations".format(len(configurations)))
    print("PASS: {} has {} FlutterStandaloneHooks action(s)".format(args.target, count))


if __name__ == "__main__":
    try:
        main()
    except GuardError as error:
        sys.exit(str(error))
