#!/usr/bin/env python3
"""Check the checked-in API reference pages in docs/api and the README index that links them.

The page names come from the write_source_files map in docs/api/BUILD.bazel. Each pair
in the map must read as "page.md": ":stardoc_<name>"; a pair that does not is an error.
The check fails when:
- a page file in docs/api is neither in the map nor README.md or labels.md, or a
  mapped page is missing;
- a page has no headings, or a ## or ### line inside a docstring is not a template
  heading (a template heading follows an <a id> anchor, or a constant's load fence);
- a description is empty: a table row whose description cell is blank, "-" or
  <p align="center"> - </p>, or a section with no prose before its first section
  marker (**ATTRIBUTES**, **PARAMETERS** and the others the templates print);
- a table row anchor or a heading appears twice on a page;
- a label under /private, or a page contains "sentinel =" or "__rules_flutter_";
- an alphabetical index row cannot be read, links to a page without that heading or
  to an anchor the page lacks, names the wrong ruleset, or is listed twice; a heading
  has no alphabetical index row;
- a link in README.md to a docs/api file or anchor does not exist.

usage: api_docs_check.py [--api-dir DIR]
       api_docs_check.py --selftest
"""

from __future__ import annotations

import argparse
import re
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_API_DIR = ROOT / "docs" / "api"
HAND_WRITTEN = ("README.md", "labels.md")
RULESETS = {"core_": "Core", "android_": "Android"}
FORBIDDEN = (
    ("sentinel =", "a sentinel default"),
    ("__rules_flutter_", "a sentinel default"),
)
# A label under a private package: //flutter/private:x, @repo//flutter/private/x, //private:x.
# A path such as /private/tmp has no "//" before it and is prose.
PRIVATE_LABEL = re.compile(r"(?<![\w/:])(?:@[\w.~+-]*)?//(?:[\w.+-]+/)*private(?![\w.+-])(?:[:/][\w./+-]*)?")
MAP_PAIR = re.compile(r'"([^"]+)"\s*:\s*"([^"]+)"')
PAGE_NAME = re.compile(r"^(core|android)_[a-z0-9_]+\.md$")
STARDOC_LABEL = re.compile(r"^:stardoc_[a-z0-9_]+$")
INDEX_ROW = re.compile(r"^\| \[`([^`]+)`\]\(([^)#\s]+)#([^)\s]+)\) \| (Core|Android) \| ([^|]+?) \|$")
LINK = re.compile(r"\]\(([^)\s]+)\)")
ROW_ANCHOR = re.compile(r'^\| <a id="([^"]+)"></a>')
ANCHOR_TAG = re.compile(r'<a id="([^"]+)"></a>')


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


def page_map(api_dir):
    """Returns the page names in the api_reference map. A pair that cannot be read is an error."""
    build = api_dir / "BUILD.bazel"
    if not build.is_file():
        raise CheckError("{}: missing".format(build))
    text = build.read_text()
    found = re.search(r'write_source_files\(\s*name = "api_reference",\s*files = \{', text)
    if not found:
        raise CheckError("{}: no api_reference page map".format(build))
    end = text.find("}", found.end())
    if end < 0:
        raise CheckError("{}: the api_reference page map is not closed".format(build))
    block = re.sub(r"#[^\n]*", "", text[found.end():end])
    leftover = MAP_PAIR.sub("", block).strip(" \t\r\n,")
    if leftover:
        raise CheckError("{}: cannot read page map entry {!r}".format(build, leftover))
    names = []
    for name, label in MAP_PAIR.findall(block):
        if not PAGE_NAME.match(name) or not STARDOC_LABEL.match(label):
            raise CheckError("{}: cannot read page map entry {!r}: {!r}".format(build, name, label))
        if name in names:
            raise CheckError("{}: {} is mapped twice".format(build, name))
        names.append(name)
    if not names:
        raise CheckError("{}: the api_reference page map is empty".format(build))
    return names


def section_markers(api_dir):
    """The bold section markers the templates print, such as **ATTRIBUTES** and **PARAMETERS**."""
    templates = api_dir / "templates"
    if not templates.is_dir():
        raise CheckError("{}: missing".format(templates))
    markers = set()
    for template in templates.glob("*.vm"):
        markers.update(re.findall(r"\*\*[A-Za-z][A-Za-z ]*\*\*", template.read_text()))
    if not markers:
        raise CheckError("{}: no section markers".format(templates))
    return markers


def ruleset_of(name):
    for prefix, ruleset in RULESETS.items():
        if name.startswith(prefix):
            return ruleset
    raise CheckError("{}: page name has no core_ or android_ prefix".format(name))


def slug(heading):
    """The GitHub anchor of a heading, for headings without an explicit <a id>."""
    return re.sub(r"[^\w\- ]", "", heading.strip().lower()).replace(" ", "-")


def page_anchors(rows):
    anchors = set()
    for _, line, fenced in rows:
        if fenced:
            continue
        anchors.update(ANCHOR_TAG.findall(line))
        if line.startswith("#"):
            anchors.add(slug(line.lstrip("#")))
    return anchors


def load_fence_follows(lines, index):
    """True when a ```starlark fence holding a load() statement comes before the next heading or anchor.
    A constant's signature is that fence; its prose may come before or after it."""
    for position, line in enumerate(lines[index + 1:], index + 1):
        if line.startswith(("## ", "### ", "<a id=")):
            return False
        if line.startswith("```starlark") and position + 1 < len(lines) and lines[position + 1].startswith("load("):
            return True
    return False


def template_sections(rows):
    """Returns (sections, stray). A section is [number, level, title, body] for a template heading:
    `##` after an <a id> anchor or before a constant's load fence, `###` after an <a id> anchor.
    Any other ## or ### line is a stray heading inside a docstring."""
    lines = [line for _, line, _ in rows]
    sections = []
    stray = []
    current = None
    previous = ""
    for index, (number, line, fenced) in enumerate(rows):
        if not fenced and line.startswith(("## ", "### ")):
            level = 2 if line.startswith("## ") else 3
            if previous.startswith("<a id=") or (level == 2 and load_fence_follows(lines, index)):
                current = [number, level, line.lstrip("#").strip(), []]
                sections.append(current)
                previous = line
                continue
            stray.append((number, line))
        if current is not None:
            current[3].append((number, line, fenced))
        if line.strip() and not fenced:
            previous = line
    return sections, stray


def description(body, markers):
    """The prose of a section: lines before its first marker, skipping the <pre> signature
    block and a constant's load fence. Prose may come before or after the fence."""
    prose = []
    index = 0
    while index < len(body):
        _, line, fenced = body[index]
        if not fenced and line.startswith("<pre>"):
            while index < len(body) and not body[index][1].startswith("</pre>"):
                index += 1
            index += 1
            continue
        if line.startswith("```starlark") and index + 1 < len(body) and body[index + 1][1].startswith("load("):
            index += 1
            while index < len(body) and not body[index][1].startswith("```"):
                index += 1
            index += 1
            continue
        if not fenced and line.strip() in markers:
            break
        if not fenced and line.startswith("<a id="):
            index += 1
            continue
        if line.strip():
            prose.append(line)
        index += 1
    return prose


def heading_keys(name, rows, markers):
    """Returns (keys, errors) for one page: keys are (page, symbol) for each template heading."""
    errors = []
    sections, stray = template_sections(rows)
    for number, line in stray:
        errors.append("{}:{}: heading inside a docstring: {}".format(name, number, line.strip()))
    if not sections:
        errors.append("{}: no headings".format(name))
    keys = []
    parent = None
    for number, level, title, body in sections:
        if level == 2:
            parent = title
            symbol = title
        else:
            symbol = "{}.{}".format(parent, title) if parent else title
        if (name, symbol) in keys:
            errors.append("{}:{}: {} is a heading twice".format(name, number, symbol))
        keys.append((name, symbol))
        if not description(body, markers):
            errors.append("{}:{}: {} has no description (missing docstring)".format(name, number, symbol))
    return keys, errors


def table_errors(name, rows):
    errors = []
    seen = set()
    for number, line, fenced in rows:
        if fenced:
            continue
        match = ROW_ANCHOR.match(line)
        if not match:
            continue
        anchor = match.group(1)
        if anchor in seen:
            errors.append("{}:{}: duplicate row {}".format(name, number, anchor))
        seen.add(anchor)
        cells = line.split("|")
        text = re.sub(r"</?p[^>]*>", "", cells[2]).strip() if len(cells) > 2 else ""
        if text in ("", "-"):
            errors.append("{}:{}: empty description in a table row".format(name, number))
    return errors


def text_errors(name, rows):
    errors = []
    for number, line, _ in rows:
        for needle, label in FORBIDDEN:
            if needle in line:
                errors.append("{}:{}: {}".format(name, number, label))
        if PRIVATE_LABEL.search(line):
            errors.append("{}:{}: a label under /private".format(name, number))
    return errors


def index_errors(rows, names, keys, anchors):
    """Checks the alphabetical index rows against the page headings and anchors."""
    starts = [number for number, line, fenced in rows if not fenced and line == "## Alphabetical index"]
    if not starts:
        raise CheckError("README.md: no '## Alphabetical index' section")
    errors = []
    listed = set()
    for number, line, fenced in rows[starts[0]:]:
        if fenced:
            continue
        if line.startswith("## ") and number != starts[0]:
            break
        if not line.startswith("| ["):
            continue
        match = INDEX_ROW.match(line)
        if not match:
            errors.append("README.md:{}: cannot read index row".format(number))
            continue
        symbol, page, anchor, ruleset, _kind = match.groups()
        if page not in names:
            errors.append("README.md:{}: {} links to {}, which is not a page in the map".format(number, symbol, page))
        elif (page, symbol) not in keys:
            errors.append("README.md:{}: {} links to {}, which has no such heading".format(number, symbol, page))
        elif anchor not in anchors.get(page, set()):
            errors.append("README.md:{}: {}#{} does not exist".format(number, page, anchor))
        elif ruleset != ruleset_of(page):
            errors.append("README.md:{}: {} is listed as {}, but {} is {}".format(
                number, symbol, ruleset, page, ruleset_of(page)))
        if (page, symbol) in listed:
            errors.append("README.md:{}: {} on {} is listed twice".format(number, symbol, page))
        listed.add((page, symbol))
    if not listed:
        raise CheckError("README.md: the alphabetical index has no entries")
    for page, symbol in sorted(keys - listed):
        errors.append("README.md: {} {} has a heading but no index entry".format(page, symbol))
    return errors


def link_errors(rows, api_dir, anchors):
    """Checks every link in README.md outside the alphabetical index, which index_errors checks."""
    errors = []
    in_index = False
    for number, line, fenced in rows:
        if fenced:
            continue
        if line.startswith("## "):
            in_index = line == "## Alphabetical index"
        if in_index and line.startswith("| ["):
            continue
        for target in LINK.findall(line):
            if target.startswith(("http://", "https://", "mailto:", "../")):
                continue
            file, _, anchor = target.partition("#")
            file = file or "README.md"
            if not (api_dir / file).is_file():
                errors.append("README.md:{}: {} does not exist".format(number, file))
            elif anchor and anchor not in anchors.get(file, {anchor}):
                errors.append("README.md:{}: {}#{} does not exist".format(number, file, anchor))
    return errors


def check(api_dir):
    """Returns the list of errors; an empty list passes."""
    errors = []
    names = page_map(api_dir)
    markers = section_markers(api_dir)
    keys = set()
    anchors = {}
    for md in sorted(api_dir.glob("*.md")):
        if md.name not in names and md.name not in HAND_WRITTEN:
            errors.append("{}: not in the write_source_files map".format(md.name))
    for name in names:
        path = api_dir / name
        if not path.is_file():
            errors.append("{}: page is missing".format(name))
            continue
        rows = scan(path.read_text())
        page_keys, page_errors = heading_keys(name, rows, markers)
        keys.update(page_keys)
        errors += page_errors
        errors += table_errors(name, rows)
    for md in sorted(api_dir.glob("*.md")):
        rows = scan(md.read_text())
        anchors[md.name] = page_anchors(rows)
        errors += text_errors(md.name, rows)
    readme = api_dir / "README.md"
    if not readme.is_file():
        return errors + ["README.md: missing"]
    rows = scan(readme.read_text())
    errors += index_errors(rows, names, keys, anchors)
    errors += link_errors(rows, api_dir, anchors)
    return errors


SELFTEST_BUILD = """write_source_files(
    name = "api_reference",
    files = {
        "core_defs.md": ":stardoc_core_defs",
        "core_composition.md": ":stardoc_core_composition",
        "core_extensions.md": ":stardoc_core_extensions",
        "android_defs.md": ":stardoc_android_defs",
    },
)
"""

SELFTEST_PAGES = {
    "core_defs.md": """<!-- Generated with Stardoc -->

<a id="flutter_core"></a>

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
    "core_composition.md": """<!-- Generated with Stardoc -->

<a id="flutter_core"></a>

## flutter_core

<pre>
load("@rules_flutter_core//flutter:composition.bzl", "flutter_core")
</pre>

Composes the core app from its parts.
""",
    "core_extensions.md": """<!-- Generated with Stardoc -->

<a id="flutter"></a>

## flutter

<pre>
load("@rules_flutter_core//flutter:extensions.bzl", "flutter")
</pre>

Declares the SDK for the module.

**TAG CLASSES**

<a id="flutter.sdk"></a>

### sdk

<pre>
flutter.sdk(<a href="#flutter.sdk-name">name</a>)
</pre>

Provisions the Flutter SDK.

**Attributes**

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

Start with [`flutter_core`](core_defs.md#flutter_core) or [`flutter`](core_extensions.md#flutter).

## Index by task

- [`flutter_core`](core_defs.md#flutter_core): the app.

## Alphabetical index

| Symbol | Ruleset | Kind |
| --- | --- | --- |
| [`ABIS`](android_defs.md#abis) | Android | Constant |
| [`flutter`](core_extensions.md#flutter) | Core | Module extension |
| [`flutter.sdk`](core_extensions.md#flutter.sdk) | Core | Tag |
| [`flutter_core`](core_composition.md#flutter_core) | Core | Macro |
| [`flutter_core`](core_defs.md#flutter_core) | Core | Macro |
"""


def selftest_fixture(root, pages=None, readme=None, build=None):
    files = dict(SELFTEST_PAGES, **(pages or {}))
    files["README.md"] = SELFTEST_README if readme is None else readme
    files["BUILD.bazel"] = SELFTEST_BUILD if build is None else build
    for name, text in files.items():
        (root / name).write_text(text)
    shutil.copytree(DEFAULT_API_DIR / "templates", root / "templates")
    return root


def replaced(text, old, new):
    if old not in text:
        raise AssertionError("selftest fixture has no {!r}".format(old))
    return text.replace(old, new)


def selftest():
    cases = []

    def case(label, expect, **changes):
        cases.append((label, expect, changes))

    def core_defs(old, new):
        return {"core_defs.md": replaced(SELFTEST_PAGES["core_defs.md"], old, new)}

    def readme(old, new):
        return replaced(SELFTEST_README, old, new)

    # Forms that must pass.
    case("passing pages", None)
    case(
        "two map pairs on one line",
        None,
        build=replaced(SELFTEST_BUILD, '":stardoc_core_defs",\n        "core_composition.md"',
                       '":stardoc_core_defs", "core_composition.md"'),
    )
    case(
        "description starts with bold text",
        None,
        pages=core_defs("Builds the core app with its arguments.", "**Bold start.** Builds the core app."),
    )
    case(
        "description starts with a code fence",
        None,
        pages=core_defs("Builds the core app with its arguments.",
                        '```python\nflutter_core(name = "app")\n```\n\nBuilds the core app.'),
    )
    case(
        "description starts with a table",
        None,
        pages=core_defs("Builds the core app with its arguments.",
                        "| Option | Meaning |\n| --- | --- |\n| `args` | Extra flags. |"),
    )
    case(
        "constant with prose before its fence",
        None,
        pages={"android_defs.md": replaced(SELFTEST_PAGES["android_defs.md"], "## ABIS\n\n```starlark",
                                           "## ABIS\n\nThe ABIs in use.\n\n```starlark")},
    )
    case(
        "prose containing /private/tmp",
        None,
        pages=core_defs("Builds the core app with its arguments.", "Builds the core app from /private/tmp."),
    )

    # Rejections.
    case(
        "map value is not a stardoc label",
        "cannot read page map entry",
        build=replaced(SELFTEST_BUILD, '":stardoc_core_composition"', '"//flutter:composition"'),
    )
    case(
        "map entry without a colon",
        "cannot read page map entry",
        build=replaced(SELFTEST_BUILD, '    },\n)', '        "bad entry",\n    },\n)'),
    )
    case(
        "page file not in the map",
        "core_v2.md: not in the write_source_files map",
        pages={"core_v2.md": SELFTEST_PAGES["core_defs.md"]},
    )
    case(
        "mapped page missing",
        "android_abis.md: page is missing",
        build=replaced(SELFTEST_BUILD, '"android_defs.md"', '"android_abis.md": ":stardoc_android_abis",\n        "android_defs.md"'),
    )
    case(
        "index row links to the wrong page",
        "flutter_core links to android_defs.md, which has no such heading",
        readme=readme("| [`flutter_core`](core_defs.md#flutter_core) | Core | Macro |",
                      "| [`flutter_core`](android_defs.md#flutter_core) | Core | Macro |"),
    )
    case(
        "index row has a missing anchor",
        "core_defs.md#flutter_corex does not exist",
        readme=readme("| [`flutter_core`](core_defs.md#flutter_core) | Core | Macro |",
                      "| [`flutter_core`](core_defs.md#flutter_corex) | Core | Macro |"),
    )
    case(
        "task link to a removed symbol",
        "core_defs.md#gone does not exist",
        readme=readme("- [`flutter_core`](core_defs.md#flutter_core): the app.",
                      "- [`flutter_core`](core_defs.md#flutter_core): the app.\n- [`gone`](core_defs.md#gone): removed."),
    )
    case(
        "heading missing from the index",
        "flutter_core has a heading but no index entry",
        readme=readme("| [`flutter_core`](core_defs.md#flutter_core) | Core | Macro |\n", ""),
    )
    case(
        "index entry without a heading",
        "flutter.ghost links to core_extensions.md, which has no such heading",
        readme=readme("| [`flutter_core`]", "| [`flutter.ghost`](core_extensions.md#flutter.ghost) | Core | Tag |\n| [`flutter_core`]"),
    )
    case(
        "duplicate index row",
        "flutter_core on core_defs.md is listed twice",
        readme=readme("| [`flutter_core`](core_defs.md#flutter_core) | Core | Macro |",
                      "| [`flutter_core`](core_defs.md#flutter_core) | Core | Macro |\n| [`flutter_core`](core_defs.md#flutter_core) | Core | Macro |"),
    )
    case(
        "index row with the wrong ruleset",
        "ABIS is listed as Core, but android_defs.md is Android",
        readme=readme("| [`ABIS`](android_defs.md#abis) | Android | Constant |",
                      "| [`ABIS`](android_defs.md#abis) | Core | Constant |"),
    )
    case(
        "index row that cannot be read",
        "cannot read index row",
        readme=readme("| [`flutter`](core_extensions.md#flutter) | Core | Module extension |",
                      "| [`flutter`](core_extensions.md) | Core | Module extension |"),
    )
    case(
        "blank description cell",
        "empty description in a table row",
        pages=core_defs("|  A unique name for this target.   |", "|     |"),
    )
    case(
        "empty dash description",
        "empty description in a table row",
        pages=core_defs("|  Extra flags, one per entry.   |", "|  -   |"),
    )
    case(
        "empty p-dash description",
        "empty description in a table row",
        pages=core_defs("|  Extra flags, one per entry.   |", '| <p align="center"> - </p> |'),
    )
    case(
        "missing docstring",
        "flutter_core has no description",
        pages=core_defs("Builds the core app with its arguments.\n\n", ""),
    )
    case(
        "/private label",
        "a label under /private",
        pages=core_defs("Builds the core app", "Builds the core app from //flutter/private:tools"),
    )
    case(
        "/private label with a repository",
        "a label under /private",
        pages=core_defs("Builds the core app", "Builds the core app from @rules_flutter_core//flutter/private:tools"),
    )
    case(
        "sentinel assignment",
        "a sentinel default",
        pages=core_defs("Builds the core app", "Builds the core app, default struct(sentinel = True)"),
    )
    case(
        "sentinel string in a list default",
        "a sentinel default",
        pages=core_defs(
            '| <a href="x">List of strings</a> | optional | `[]` |',
            '| <a href="x">List of strings</a> | optional | `["__rules_flutter_artifacts_missing__"]` |'),
    )
    case(
        "heading inside a docstring",
        "heading inside a docstring",
        pages=core_defs("Builds the core app with its arguments.", "Builds the core app with its arguments.\n\n## Example"),
    )
    case(
        "duplicate table row",
        "duplicate row flutter_core-name",
        pages=core_defs('| <a id="flutter_core-args"></a>args',
                        '| <a id="flutter_core-name"></a>name |  Dup.   | <a href="x">Name</a> | required |  |\n'
                        '| <a id="flutter_core-args"></a>args'),
    )
    case(
        "empty heading set",
        "core_defs.md: no headings",
        pages={"core_defs.md": "<!-- Generated with Stardoc -->\n\nNo symbols here.\n"},
    )

    failures = []
    passing = rejecting = 0
    with tempfile.TemporaryDirectory() as tmp:
        for index, (label, expect, changes) in enumerate(cases):
            root = Path(tmp) / str(index)
            root.mkdir()
            selftest_fixture(root, **changes)
            try:
                errors = check(root)
            except CheckError as error:
                errors = [str(error)]
            if expect is None:
                passing += 1
                if errors:
                    failures.append("{}: expected no errors, got {}".format(label, errors))
            else:
                rejecting += 1
                if not any(expect in error for error in errors):
                    failures.append("{}: expected {!r}, got {}".format(label, expect, errors))
    if failures:
        for failure in failures:
            print("selftest FAIL: " + failure, file=sys.stderr)
        return 1
    print("api_docs_check selftest: {} rejection cases and {} passing cases passed".format(rejecting, passing))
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
        names = page_map(args.api_dir)
    except CheckError as error:
        print("api_docs_check: {}".format(error), file=sys.stderr)
        return 1
    if errors:
        for error in errors:
            print("api_docs_check: " + error, file=sys.stderr)
        print("api_docs_check: {} error(s)".format(len(errors)), file=sys.stderr)
        return 1
    print("api_docs_check: {} pages checked, no errors".format(len(names)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
