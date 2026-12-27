#!/usr/bin/env python3
"""Require checksums on repository-rule downloads in rules modules."""

import argparse
import io
import sys
import ast
import tokenize
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MODULES = ("rules_flutter_core", "rules_flutter_android")
EXEMPTIONS = {
    "rules_flutter_core/flutter/private/sdk_pins.bzl": "module-extension TOFU pin downloads",
}
RECORDED_SHA_DOWNLOAD = "rules_flutter_core/flutter/private/test_driver_archive_pin.bzl"
DOWNLOAD_METHODS = {"download", "download_and_extract"}


def _scan_source(source, filename):
    tokens = list(tokenize.generate_tokens(io.StringIO(source).readline))
    calls = []
    index = 0
    while index + 3 < len(tokens):
        if not (
            tokens[index].type == tokenize.NAME
            and tokens[index + 1].string == "."
            and tokens[index + 2].type == tokenize.NAME
            and tokens[index + 2].string in DOWNLOAD_METHODS
            and tokens[index + 3].string == "("
        ):
            index += 1
            continue
        depth = 1
        cursor = index + 4
        keywords = set()
        while cursor < len(tokens) and depth:
            token = tokens[cursor]
            if token.string in "([{":
                depth += 1
            elif token.string in ")]}" :
                depth -= 1
            elif (
                depth == 1
                and token.type == tokenize.NAME
                and cursor + 1 < len(tokens)
                and tokens[cursor + 1].string == "="
            ):
                keywords.add(token.string)
            cursor += 1
        if depth:
            raise SyntaxError("unclosed download call")
        calls.append((tokens[index].start[0], tokens[index + 2].string, keywords))
        index = cursor
    return calls

def check_sources(sources):
    """Check a mapping of repository-relative names to text; fail closed."""
    calls_found = 0
    violations = []
    for filename, source in sources.items():
        try:
            ast.parse(source, filename=filename)
            calls = _scan_source(source, filename)
        except (tokenize.TokenError, IndentationError, SyntaxError) as error:
            violations.append(f"{filename}: parse error: {error}")
            continue
        calls_found += len(calls)
        if filename == RECORDED_SHA_DOWNLOAD:
            if (
                len(calls) != 1
                or calls[0][1] != "download"
                or "result.sha256" not in source
            ):
                violations.append(
                    f"{filename}: expected exactly one download whose sha256 is recorded"
                )
            continue
        if filename in EXEMPTIONS:
            continue
        for line, method, keywords in calls:
            if not ({"sha256", "integrity"} & keywords):
                violations.append(
                    f"{filename}:{line}: {method}() must specify sha256= or integrity="
                )
    if not sources:
        violations.append("no .bzl files found; refusing an empty scan")
    elif not calls_found and not violations:
        violations.append("no download calls found; refusing an empty scan")
    return violations


def _read_sources(root):
    sources = {}
    for module in MODULES:
        module_root = root / module
        if not module_root.is_dir():
            raise OSError(f"missing rules module: {module_root}")
        for path in sorted(module_root.rglob("*.bzl")):
            if any(part.startswith("bazel-") for part in path.parts):
                continue
            relative = path.relative_to(root).as_posix()
            try:
                sources[relative] = path.read_text(encoding="utf-8")
            except (OSError, UnicodeError) as error:
                raise OSError(f"cannot read {relative}: {error}") from error
    return sources


def _selftest():
    valid = {"rules_flutter_core/private/repo.bzl": 'ctx.download(url = url, sha256 = "abc")'}
    assert not check_sources(valid)
    assert "sha256" in check_sources(
        {"rules_flutter_android/private/repo.bzl": "ctx.download(url = url)"}
    )[0]
    assert not check_sources(
        {"rules_flutter_core/flutter/private/sdk_pins.bzl": "ctx.download(url = url)"}
    )
    archive = "rules_flutter_core/flutter/private/test_driver_archive_pin.bzl"
    assert not check_sources({archive: "result = ctx.download(url = url); digest = result.sha256"})
    assert "exactly one" in check_sources({archive: "result = ctx.download(url = url); digest = result.sha256; ctx.download(url = other)"})[0]
    assert "parse error" in check_sources(
        {"rules_flutter_android/private/bad.bzl": "ctx.download(url = ["}
    )[0]
    assert "no .bzl files" in check_sources({})[0]
    assert "no download calls" in check_sources({"rules_flutter_core/empty.bzl": "x = 1"})[0]
    print("OK: checksum guard detects missing hashes, rejects parse errors and empty scans")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--selftest", action="store_true")
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args(argv)
    if args.selftest:
        _selftest()
        return 0
    try:
        violations = check_sources(_read_sources(args.root.resolve()))
    except (OSError, UnicodeError) as error:
        print(f"download checksum guard: {error}", file=sys.stderr)
        return 1
    if violations:
        print("download checksum guard failed:", file=sys.stderr)
        for violation in violations:
            print(f"  {violation}", file=sys.stderr)
        return 1
    print("OK: all repository-rule downloads specify a checksum")
    return 0


if __name__ == "__main__":
    sys.exit(main())
