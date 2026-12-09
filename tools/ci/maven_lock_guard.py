#!/usr/bin/env python3
"""Require lock_file on Maven installs in CI root modules."""

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CI_ROOTS = (
    "rules_flutter_core",
    "rules_flutter_android",
    "tests/consumer",
    "tests/namespace_dynamic",
    "tests/core_consumer",
    "examples/demo_app",
    "examples/local_plugin",
    "examples/no_plugins",
    "examples/pub_plugins",
)

UNLOCKED_EXEMPTIONS = {
    ("rules_flutter_android/MODULE.bazel", "parity_maven"),
}


def _calls(text, name, path):
    """Return balanced call bodies, rejecting malformed source rather than skipping it."""
    found = []
    for match in re.finditer(r"(?<![\w.])" + name + r"\s*\(", text):
        start = match.end()
        depth = 1
        quote = None
        escaped = False
        comment = False
        for index in range(start, len(text)):
            char = text[index]
            if comment:
                if char == "\n":
                    comment = False
                continue
            if quote:
                if escaped:
                    escaped = False
                elif char == "\\":
                    escaped = True
                elif char == quote:
                    quote = None
                continue
            if char == "#":
                comment = True
            elif char in "\"'":
                quote = char
            elif char == "(":
                depth += 1
            elif char == ")":
                depth -= 1
                if depth == 0:
                    found.append(text[start:index])
                    break
        else:
            raise ValueError(f"{path}: unterminated {name}( call")
    return found


def _module_files(root, module_dir):
    pending = [module_dir / "MODULE.bazel"]
    seen = set()
    while pending:
        path = pending.pop()
        if path in seen:
            continue
        seen.add(path)
        if not path.is_file():
            raise ValueError(f"missing module file: {path.relative_to(root)}")
        text = path.read_text(encoding="utf-8")
        for include in _calls(text, "include", path.relative_to(root)):
            labels = re.findall(r"(?:file\s*=\s*)?\"(//[^\"]+\.MODULE\.bazel)\"", include)
            if len(labels) != 1:
                raise ValueError(f"{path.relative_to(root)}: cannot parse include()")
            label = labels[0][2:]
            package, separator, target_name = label.partition(":")
            relative = f"{package}/{target_name}" if package and separator else target_name if separator else package
            target = (module_dir / relative).resolve()
            if not target.is_relative_to(module_dir.resolve()):
                raise ValueError(f"{path.relative_to(root)}: include escapes module root")
            pending.append(target)
        yield path, text


def check(root=ROOT, modules=CI_ROOTS):
    if not modules:
        raise ValueError("CI module list is empty")
    root = Path(root).resolve()
    failures = []
    for module in modules:
        module_dir = (root / module).resolve()
        if not module_dir.is_relative_to(root.resolve()):
            raise ValueError(f"module escapes repository: {module}")
        for path, text in _module_files(root, module_dir):
            for body in _calls(text, r"(?:\w+_)?maven\.install", path.relative_to(root)):
                name = re.search(r"\bname\s*=\s*\"([^\"]+)\"", body)
                if not name:
                    raise ValueError(f"{path.relative_to(root)}: Maven install has no literal name")
                if not re.search(r"\block_file\s*=", body):
                    identity = (str(path.relative_to(root)), name.group(1))
                    if identity not in UNLOCKED_EXEMPTIONS:
                        failures.append(f"{identity[0]}: {identity[1]} has no lock_file")
    return failures


def _selftest():
    from tempfile import TemporaryDirectory

    with TemporaryDirectory() as temp:
        root = Path(temp)
        module = root / "fixture"
        module.mkdir()
        source = module / "MODULE.bazel"
        source.write_text('hand_wired_maven.install(name = "pinned", lock_file = "//:lock.json")\n')
        assert check(root, ("fixture",)) == []
        source.write_text('hand_wired_maven.install(name = "unlocked")\n')
        assert check(root, ("fixture",)) == ["fixture/MODULE.bazel: unlocked has no lock_file"]
        source.write_text('hand_wired_maven.install(name = "broken"\n')
        try:
            check(root, ("fixture",))
        except ValueError:
            pass
        else:
            raise AssertionError("unterminated call was accepted")
        try:
            check(root, ())
        except ValueError:
            pass
        else:
            raise AssertionError("empty module list was accepted")
    print("OK: Maven lock guard rejects unlocked installs, malformed calls, and empty module lists")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args(argv)
    if args.selftest:
        _selftest()
        return 0
    try:
        failures = check()
    except (OSError, ValueError) as error:
        print(f"Maven lock guard: {error}", file=sys.stderr)
        return 1
    if failures:
        print("Maven lock guard: unlocked Maven installs:", file=sys.stderr)
        for failure in failures:
            print(f"  {failure}", file=sys.stderr)
        return 1
    print("OK: CI root Maven installs have lock_file")
    return 0


if __name__ == "__main__":
    sys.exit(main())
