#!/usr/bin/env python3
"""Check the checked-in API reference pages in docs/api. Reads Markdown only.

The page names come from the write_source_files map in docs/api/BUILD.bazel.
The check fails when a page is missing or has no headings, and when:
- a description is empty: a table row whose description is "-" or
  <p align="center"> - </p>, or a section with no prose (a missing docstring);
- a label contains /private;
- a page contains "sentinel =" or the "__rules_flutter_" prefix, also inside
  list defaults;
- a page heading is missing from the alphabetical index of README.md, or an
  index entry has no heading.

usage: api_docs_check.py [--api-dir DIR]
       api_docs_check.py --selftest
"""

from __future__ import annotations

import argparse
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_API_DIR = ROOT / "docs" / "api"

RULESETS = {"core_": "Core", "android_": "Android"}
DASH_CELLS = ("-", '<p align="center"> - </p>')
# Lines that end a description: the next signature, table, attribute list or anchor.
PROSE_END = ("**", "| ", "<a id", "<pre>", "```")
FORBIDDEN = (
    ("/private", "a label under /private"),
    ("sentinel =", "a sentinel default"),
    ("__rules_flutter_", "a sentinel default"),
)
INDEX_ROW = re.compile(r"^\| \[`([^`]+)`\]\([^)]*\) \| (Core|Android) \|")
PAGES = re.compile(r'"([a-z_]+\.md)":\s*":stardoc_')


class CheckError(Exception):
    pass


def scan(text):
    """Returns (number, line, fenced) for each line; fenced marks code fences and their contents."""
    rows = []
    fenced = False
    for number, line in enumerate(text.splitlines(), 1):
        if line.startswith("```"):
            rows.append((number, line, True))
            fenced = not fenced
        else:
            rows.append((number, line, fenced))
    return rows


def page_names(api_dir):
    build = api_dir / "BUILD.bazel"
    if not build.is_file():
        raise CheckError("{}: missing".format(build))
    found = re.search(r'write_source_files\(\s*name = "api_reference",\s*files = \{(.*?)\}', build.read_text(), re.S)
    names = PAGES.findall(found.group(1)) if found else []
    if not names:
        raise CheckError("{}: no api_reference page map".format(build))
    return names


def ruleset_of(name):
    for prefix, ruleset in RULESETS.items():
        if name.startswith(prefix):
            return ruleset
    raise CheckError("{}: page name has no core_ or android_ prefix".format(name))


def headings(name, rows):
    """Returns the (ruleset, symbol) keys of the page: `## name`, and `### tag` as parent.tag."""
    ruleset = ruleset_of(name)
    keys = []
    parent = None
    for _, line, fenced in rows:
        if fenced:
            continue
        if line.startswith("## "):
            parent = line[3:].strip()
            keys.append((ruleset, parent))
        elif line.startswith("### ") and parent is not None:
            keys.append((ruleset, "{}.{}".format(parent, line[4:].strip())))
    return keys


def sections(rows):
    """Returns (number, title, body) for each ## and ### heading; body runs to the next heading."""
    found = []
    current = None
    for number, line, fenced in rows:
        if not fenced and line.startswith(("## ", "### ")):
            current = (number, line.lstrip("#").strip(), [])
            found.append(current)
        elif current is not None and not fenced and line.startswith("# "):
            current = None
        elif current is not None:
            current[2].append(line)
    return found


def prose_start(body):
    """Index where the description begins: after </pre>, after a constant's code fence, or 0."""
    for index, line in enumerate(body):
        if line.startswith("</pre>"):
            return index + 1
    for index, line in enumerate(body):
        if line.startswith("```"):
            for close in range(index + 1, len(body)):
                if body[close].startswith("```"):
                    return close + 1
            return len(body)
    return 0


def empty_descriptions(name, rows):
    errors = []
    for number, line, fenced in rows:
        if fenced or not line.startswith("| "):
            continue
        cells = line.split("|")
        if len(cells) > 2 and cells[2].strip() in DASH_CELLS:
            errors.append("{}:{}: empty description in a table row".format(name, number))
    for number, title, body in sections(rows):
        prose = []
        for line in body[prose_start(body):]:
            if line.startswith(PROSE_END) or line.startswith("<a id"):
                break
            if line.strip():
                prose.append(line)
        if not prose:
            errors.append("{}:{}: {} has no description (missing docstring)".format(name, number, title))
    return errors


def forbidden_text(name, rows):
    errors = []
    for number, line, _ in rows:
        for needle, label in FORBIDDEN:
            if needle in line:
                errors.append("{}:{}: {}".format(name, number, label))
    return errors


def index_keys(readme):
    """Returns the (ruleset, symbol) keys of the alphabetical index table in README.md."""
    rows = scan(readme.read_text())
    start = [number for number, line, fenced in rows if not fenced and line == "## Alphabetical index"]
    if not start:
        raise CheckError("{}: no '## Alphabetical index' section".format(readme))
    keys = []
    for number, line, fenced in rows[start[0]:]:
        if fenced:
            continue
        if line.startswith("## "):
            break
        match = INDEX_ROW.match(line)
        if match:
            keys.append((match.group(2), match.group(1)))
    if not keys:
        raise CheckError("{}: the alphabetical index has no entries".format(readme))
    return keys


def check(api_dir):
    """Returns the list of errors; an empty list passes."""
    errors = []
    names = page_names(api_dir)
    heading_keys = set()
    for name in names:
        path = api_dir / name
        if not path.is_file():
            errors.append("{}: page is missing".format(name))
            continue
        rows = scan(path.read_text())
        keys = headings(name, rows)
        if not keys:
            errors.append("{}: no headings".format(name))
        heading_keys.update(keys)
        errors += empty_descriptions(name, rows)
    for md in sorted(api_dir.glob("*.md")):
        errors += forbidden_text(md.name, scan(md.read_text()))
    readme = api_dir / "README.md"
    if not readme.is_file():
        errors.append("README.md: missing")
        return errors
    listed = index_keys(readme)
    for ruleset, symbol in sorted(heading_keys - set(listed)):
        errors.append("README.md: {} {} has a heading but no index entry".format(ruleset, symbol))
    for ruleset, symbol in sorted(set(listed) - heading_keys):
        errors.append("README.md: {} {} has an index entry but no heading".format(ruleset, symbol))
    return errors


SELFTEST_BUILD = """write_source_files(
    name = "api_reference",
    files = {
        "core_defs.md": ":stardoc_core_defs",
        "core_extensions.md": ":stardoc_core_extensions",
        "android_defs.md": ":stardoc_android_defs",
    },
)
"""

SELFTEST_PAGES = {
    "core_defs.md": """<!-- Generated with Stardoc -->

## flutter_core

<pre>
load("@rules_flutter_core//flutter:defs.bzl", "flutter_core")

flutter_core(<a href="#flutter_core-name">name</a>, <a href="#flutter_core-args">args</a>)
</pre>

Builds the core app with its arguments.

**ATTRIBUTES**

| Name  | Description | Type | Mandatory | Default |
| :------------- | :------------- | :------------- | :------------- | :------------- |
| <a id="flutter_core-name"></a>name |  A unique name for this target.   | <a href="x">Name</a> | required |  |
| <a id="flutter_core-args"></a>args |  Extra flags, one per entry.   | <a href="x">List of strings</a> | optional | `[]` |
""",
    "core_extensions.md": """<!-- Generated with Stardoc -->

## flutter

<pre>
load("@rules_flutter_core//flutter:extensions.bzl", "flutter")
</pre>

Declares the SDK for the module.

### sdk

<pre>
flutter.sdk(<a href="#flutter.sdk-name">name</a>)
</pre>

Provisions the Flutter SDK.

**ATTRIBUTES**

| Name  | Description | Type | Mandatory | Default |
| :------------- | :------------- | :------------- | :------------- | :------------- |
| <a id="flutter.sdk-name"></a>name |  The repository name.   | <a href="x">Name</a> | required |  |
""",
    "android_defs.md": """<!-- Generated with Stardoc -->

## ABIS

```starlark
load("@rules_flutter_android//flutter:abis.bzl", "ABIS")
```

The supported packaging ABIs, keyed by ABI name.
""",
}

SELFTEST_README = """# API reference

## Alphabetical index

| Symbol | Ruleset | Kind |
| --- | --- | --- |
| [`ABIS`](android_defs.md#abis) | Android | Constant |
| [`flutter`](core_extensions.md#flutter) | Core | Module extension |
| [`flutter.sdk`](core_extensions.md#flutter.sdk) | Core | Tag |
| [`flutter_core`](core_defs.md#flutter_core) | Core | Macro |
"""


def selftest_fixture(root, pages=None, readme=None, build=None):
    files = dict(SELFTEST_PAGES, **(pages or {}))
    files["README.md"] = SELFTEST_README if readme is None else readme
    files["BUILD.bazel"] = SELFTEST_BUILD if build is None else build
    for name, text in files.items():
        if text is not None:
            (root / name).write_text(text)
    return root


def selftest():
    cases = []

    def case(label, expect, **changes):
        cases.append((label, expect, changes))

    case("passing pages", None)
    case(
        "empty dash description",
        "empty description in a table row",
        pages={"core_defs.md": SELFTEST_PAGES["core_defs.md"].replace("|  Extra flags, one per entry.   |", "|  -   |")},
    )
    case(
        "empty p-dash description",
        "empty description in a table row",
        pages={"core_defs.md": SELFTEST_PAGES["core_defs.md"].replace(
            "|  Extra flags, one per entry.   |", '| <p align="center"> - </p> |')},
    )
    case(
        "missing docstring",
        "flutter_core has no description",
        pages={"core_defs.md": SELFTEST_PAGES["core_defs.md"].replace("Builds the core app with its arguments.\n\n", "")},
    )
    case(
        "/private label",
        "a label under /private",
        pages={"core_defs.md": SELFTEST_PAGES["core_defs.md"].replace(
            "Builds the core app", "Builds the core app from //flutter/private:tools")},
    )
    case(
        "sentinel assignment",
        "a sentinel default",
        pages={"core_defs.md": SELFTEST_PAGES["core_defs.md"].replace(
            "Builds the core app", "Builds the core app, default struct(sentinel = True)")},
    )
    case(
        "sentinel string in a list default",
        "a sentinel default",
        pages={"core_defs.md": SELFTEST_PAGES["core_defs.md"].replace(
            "|  Extra flags, one per entry.   | <a href=\"x\">List of strings</a> | optional | `[]` |",
            "|  Extra flags, one per entry.   | <a href=\"x\">List of strings</a> | optional | `[\"__rules_flutter_artifacts_missing__\"]` |")},
    )
    case(
        "heading missing from the index",
        "flutter_core has a heading but no index entry",
        readme=SELFTEST_README.replace("| [`flutter_core`](core_defs.md#flutter_core) | Core | Macro |\n", ""),
    )
    case(
        "index entry without a heading",
        "flutter.ghost has an index entry but no heading",
        readme=SELFTEST_README.replace(
            "| [`flutter_core`]", "| [`flutter.ghost`](core_extensions.md#flutter.ghost) | Core | Tag |\n| [`flutter_core`]"),
    )
    case(
        "missing page",
        "android_abis.md: page is missing",
        build=SELFTEST_BUILD.replace(
            '"android_defs.md"', '"android_abis.md": ":stardoc_android_abis",\n        "android_defs.md"'),
    )
    case(
        "empty heading set",
        "core_defs.md: no headings",
        pages={"core_defs.md": "<!-- Generated with Stardoc -->\n\nNo symbols here.\n"},
    )

    failures = []
    with tempfile.TemporaryDirectory() as tmp:
        for index, (label, expect, changes) in enumerate(cases):
            root = Path(tmp) / str(index)
            root.mkdir()
            selftest_fixture(root, **changes)
            errors = check(root)
            if expect is None and errors:
                failures.append("{}: expected no errors, got {}".format(label, errors))
            elif expect is not None and not any(expect in error for error in errors):
                failures.append("{}: expected {!r}, got {}".format(label, expect, errors))
    if failures:
        for failure in failures:
            print("selftest FAIL: " + failure, file=sys.stderr)
        return 1
    print("api_docs_check selftest: {} cases passed".format(len(cases)))
    return 0


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--api-dir", type=Path, default=DEFAULT_API_DIR)
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args(argv)
    if args.selftest:
        return selftest()
    try:
        errors = check(args.api_dir)
    except CheckError as error:
        print("api_docs_check: {}".format(error), file=sys.stderr)
        return 1
    if errors:
        for error in errors:
            print("api_docs_check: " + error, file=sys.stderr)
        print("api_docs_check: {} error(s)".format(len(errors)), file=sys.stderr)
        return 1
    print("api_docs_check: {} pages checked, no errors".format(len(page_names(args.api_dir))))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
