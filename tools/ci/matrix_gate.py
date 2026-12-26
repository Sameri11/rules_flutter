#!/usr/bin/env python3
"""Gate checks that read the example matrix of .github/workflows/ci.yml.

`rows` checks that every example recorded in the APK hash tables has a matrix
job and that both OS tables record the same APK shapes. `kernel-digests` checks that every matrix job that always runs uploaded its
test-kernel digests and that each example's digests agree across OS.
"""

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

WORKFLOW = ".github/workflows/ci.yml"

GOLDENS = (
    "tools/ci/example_hashes_macos.txt",
    "tools/ci/example_hashes_linux.txt",
)

DIGEST_ARTIFACT_PREFIX = "kernel-digests-"


class GateError(Exception):
    pass


def matrix(workflow):
    """Returns (jobs, examples) of the example job's matrix.

    `jobs` holds the (os, example) pairs that run on every event; pairs excluded
    by default run on demand only.
    """
    examples_block = re.search(r"\n        example:\n(.*?)\n    steps:", workflow, re.S)
    os_block = re.search(r"\n        os:\n((?:          - \S+\n)+)", workflow)
    if not examples_block or not os_block:
        raise GateError("no example matrix in {}".format(WORKFLOW))

    examples = set(re.findall(r"^\s+- name: (\S+)$", examples_block.group(1), re.M))
    oses = set(re.findall(r"- (\S+)", os_block.group(1)))
    if not examples or not oses:
        raise GateError("the example matrix in {} lists no examples or no OS".format(WORKFLOW))

    # Digest artifacts are named kernel-digests-<os>-<example> and split on the
    # last hyphen, so a hyphen in an example name would misattribute them.
    hyphenated = sorted(example for example in examples if "-" in example)
    if hyphenated:
        raise GateError("example names must not contain '-': {}".format(hyphenated))

    exclude_block = re.search(r"\n        exclude:.*?\|\| '(\[.*?\])'\)", examples_block.group(1), re.S)
    excluded = {
        (entry["os"], entry["example"]["name"])
        for entry in (json.loads(exclude_block.group(1)) if exclude_block else [])
    }
    jobs = {(o, e) for o in oses for e in examples}
    if excluded - jobs:
        raise GateError("the example matrix excludes unknown jobs {}".format(sorted(excluded - jobs)))
    jobs -= excluded
    uncovered = sorted(examples - {e for _, e in jobs})
    if uncovered:
        raise GateError("no job runs {} on every event".format(uncovered))
    return jobs, examples


def recorded_examples(golden_text):
    return {
        line.split(" ", 1)[0]
        for line in golden_text.splitlines()
        if line and not line.startswith("#")
    }


def recorded_shapes(golden_text):
    """Returns the row keys: every field before the recorded hashes."""
    return sorted(
        line.split(" apk=", 1)[0]
        for line in golden_text.splitlines()
        if line and not line.startswith("#")
    )


def check_rows(examples, golden_texts):
    """Returns failures for hash-table rows that no matrix job builds."""
    by_golden = {golden: recorded_examples(text) for golden, text in golden_texts.items()}

    failures = [
        "{} records {} but no matrix job builds it, so its bytes are unchecked.".format(
            golden, sorted(recorded - examples),
        )
        for golden, recorded in by_golden.items()
        if recorded - examples
    ]

    # Both OS tables must record the same APK shapes: most macOS rows are built on
    # demand only, so a row missing there would otherwise go unnoticed.
    shapes = {golden: recorded_shapes(text) for golden, text in golden_texts.items()}
    first, *others = shapes
    for golden in others:
        if shapes[golden] != shapes[first]:
            differing = sorted(set(shapes[first]) ^ set(shapes[golden])) or "duplicate rows"
            failures.append(
                "{} and {} must record the same APK shapes; they differ in {}.".format(first, golden, differing),
            )
    return failures


def artifact_key(artifact_name):
    """Returns (os, example) for a kernel-digests-<os>-<example> artifact."""
    os_name, example = artifact_name.removeprefix(DIGEST_ARTIFACT_PREFIX).rsplit("-", 1)
    return os_name, example


def read_digests(directory):
    """Returns {(os, example): digest lines} from downloaded digest artifacts."""
    found = {}
    for path in Path(directory).glob("*/{}*.txt".format(DIGEST_ARTIFACT_PREFIX)):
        found[artifact_key(path.parent.name)] = set(path.read_text().splitlines()) - {""}
    return found


def check_kernel_digests(jobs, found):
    """Returns failures for missing digests and digests that differ by OS."""
    missing = sorted(jobs - set(found))
    if missing:
        return ["no kernel digests for {}".format(missing)]

    # Kernels are byte-identical across hosts; only driver.dill differs by host.
    failures = []
    for example in sorted({e for _, e in found}):
        by_os = {o: sorted(digests) for (o, e), digests in sorted(found.items()) if e == example}
        if len({tuple(digests) for digests in by_os.values()}) > 1:
            failures.append("{} kernel digests differ across OS: {}".format(example, by_os))
    return failures


def _expect_error(label, fn, *args):
    try:
        fn(*args)
    except GateError:
        return
    raise SystemExit("FAIL: selftest accepted {}".format(label))


def _selftest():
    workflow = (
        "jobs:\n"
        "  example:\n"
        "    strategy:\n"
        "      matrix:\n"
        "        os:\n"
        "          - macos-15\n"
        "          - ubuntu-latest\n"
        "        example:\n"
        "          - name: demo_app\n"
        "            directory: examples/demo_app\n"
        "          - name: no_plugins\n"
        "            directory: examples/no_plugins\n"
        "        exclude: >-\n"
        "          ${{ fromJSON(inputs.all-macos && '[]' || '[\n"
        "          {\"os\": \"macos-15\", \"example\": {\"name\": \"demo_app\"}}\n"
        "          ]') }}\n"
        "    steps:\n"
    )
    jobs, examples = matrix(workflow)
    if (jobs, examples) != (
        {("macos-15", "no_plugins"), ("ubuntu-latest", "demo_app"), ("ubuntu-latest", "no_plugins")},
        {"demo_app", "no_plugins"},
    ):
        raise SystemExit("FAIL: selftest read the matrix as {} {}".format(jobs, examples))

    _expect_error("a workflow without a matrix", matrix, "jobs:\n  lint:\n    steps:\n")
    _expect_error(
        "a hyphenated example name",
        matrix,
        workflow.replace("name: no_plugins", "name: no-plugins"),
    )
    _expect_error(
        "an exclusion of an unknown job",
        matrix,
        workflow.replace('{"name": "demo_app"}', '{"name": "renamed"}'),
    )
    _expect_error(
        "an example that no job always runs",
        matrix,
        workflow.replace("          - ubuntu-latest\n", ""),
    )

    fat, arm64, plain = "demo_app abi=fat apk=1\n", "demo_app abi=arm64-v8a apk=2\n", "no_plugins abi=x86_64 apk=3\n"
    rows = "# header\n" + fat + arm64 + plain
    if check_rows(examples, {"macos": rows, "linux": rows.replace("apk=1", "apk=9")}):
        raise SystemExit("FAIL: selftest rejected hash tables that match the matrix")
    orphan = rows + "orphan abi=fat apk=4\n"
    if len(check_rows(examples, {"macos": orphan, "linux": orphan})) != 2:
        raise SystemExit("FAIL: selftest accepted a recorded example with no matrix job")
    for label, table in (("a missing shape", rows.replace(arm64, "")), ("a duplicate row", rows + plain)):
        if len(check_rows(examples, {"macos": table, "linux": rows})) != 1:
            raise SystemExit("FAIL: selftest accepted {} in one OS table".format(label))

    if artifact_key("kernel-digests-macos-15-demo_app") != ("macos-15", "demo_app"):
        raise SystemExit("FAIL: selftest split an artifact name on the wrong hyphen")

    digests = {(o, e): {"{} kernel".format(e)} for o, e in jobs}
    if check_kernel_digests(jobs, digests):
        raise SystemExit("FAIL: selftest rejected digests that agree across OS")

    incomplete = dict(digests)
    del incomplete[("ubuntu-latest", "no_plugins")]
    if not check_kernel_digests(jobs, incomplete):
        raise SystemExit("FAIL: selftest accepted a matrix job with no digests")

    differing = dict(digests)
    differing[("macos-15", "demo_app")] = {"other kernel"}
    failures = check_kernel_digests(jobs, differing)
    if len(failures) != 1 or "demo_app" not in failures[0]:
        raise SystemExit("FAIL: selftest missed a mismatch in an on-demand job, got {}".format(failures))

    print("OK: matrix gate reads the matrix and detects unclaimed rows and digest drift")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=str(ROOT), help="repository root")
    parser.add_argument(
        "--selftest",
        action="store_true",
        help="check the gate logic without reading the workflow",
    )
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("rows", help="every hash-table row has a matrix job, and both OS tables the same APK shapes")
    digests = commands.add_parser("kernel-digests", help="kernel digests agree across OS")
    digests.add_argument("directory", help="directory the digest artifacts were downloaded to")
    args = parser.parse_args(argv)

    if args.selftest:
        _selftest()
        return 0
    if not args.command:
        parser.error("a command is required unless --selftest is used")

    root = Path(args.root).resolve()
    try:
        jobs, examples = matrix((root / WORKFLOW).read_text())
    except GateError as error:
        print("FAIL: {}".format(error))
        return 1

    if args.command == "rows":
        golden_texts = {golden: (root / golden).read_text() for golden in GOLDENS}
        failures = check_rows(examples, golden_texts)
        ok = "OK: every recorded example has a matrix job: {}".format(
            sorted(recorded_examples(golden_texts[GOLDENS[0]])),
        )
    else:
        found = read_digests(args.directory)
        failures = check_kernel_digests(jobs, found)
        ok = "OK: kernel digests agree for {}".format(sorted(found))

    if failures:
        for failure in failures:
            print("FAIL: {}".format(failure))
        return 1
    print(ok)
    return 0


if __name__ == "__main__":
    sys.exit(main())
