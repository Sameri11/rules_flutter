#!/usr/bin/env python3
"""Check that each debug test APK packages its declared kernel and assets."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path


def run(bazel: str, module: Path, args: list[str], bazel_args: list[str]) -> str:
    result = subprocess.run(
        [bazel, *args[:1], *bazel_args, *args[1:]], cwd=module, text=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
    )
    if result.returncode:
        raise RuntimeError("{} failed:\n{}".format(" ".join(args), result.stderr))
    return result.stdout


def outputs(bazel: str, module: Path, root: Path, label: str, bazel_args: list[str]) -> list[Path]:
    paths = [root / path for path in run(
        bazel, module, ["cquery", "--lockfile_mode=error", "--output=files", label], bazel_args
    ).splitlines() if path]
    if not paths:
        raise RuntimeError("{} has no outputs".format(label))
    unique = {}
    for path in paths:
        unique.setdefault(path.resolve(), path)
    return list(unique.values())


def apk_path(bazel: str, module: Path, root: Path, label: str, bazel_args: list[str]) -> Path:
    package, _, name = label.removeprefix("//").partition(":")
    output_label = "//{}:{}.apk".format(package, name)
    files = [path for path in outputs(bazel, module, root, output_label, bazel_args) if path.name == name + ".apk"]
    if len(files) != 1:
        raise RuntimeError("{} resolves to {} APK outputs: {}".format(output_label, len(files), files))
    if not files[0].is_file():
        raise RuntimeError("{} is not built: {}".format(output_label, files[0]))
    return files[0]


def kernel_path(bazel: str, module: Path, root: Path, label: str, apk_label: str, bazel_args: list[str]) -> Path:
    expression = 'filter("^{}$", deps({}))'.format(re.escape(label), apk_label)
    files = [path for path in outputs(bazel, module, root, expression, bazel_args) if path.suffix == ".dill"]
    if not files:
        raise RuntimeError("{} has no .dill output".format(label))
    missing = [path for path in files if not path.is_file()]
    if missing:
        raise RuntimeError("{} is not built: {}".format(label, missing))
    unique = {}
    for path in files:
        unique.setdefault(hashlib.sha256(path.read_bytes()).digest(), path)
    if len(unique) != 1:
        raise RuntimeError("{} has {} different kernels: {}".format(label, len(unique), files))
    return next(iter(unique.values()))


def input_paths(data: dict) -> set[str]:
    fragments = {item["id"]: item for item in data.get("pathFragments", [])}

    def fragment_path(identifier):
        item = fragments[identifier]
        parent = item.get("parentId")
        return (fragment_path(parent) + "/" if parent else "") + item["label"]

    artifact_by_id = {
        item["id"]: fragment_path(item["pathFragmentId"])
        for item in data.get("artifacts", [])
    }
    depsets = {item["id"]: item for item in data.get("depSetOfFiles", [])}
    cache: dict[int, set[str]] = {}

    def visit(identifier: int) -> set[str]:
        if identifier in cache:
            return cache[identifier]
        entry = depsets[identifier]
        paths = {artifact_by_id[item] for item in entry.get("directArtifactIds", [])}
        for child in entry.get("transitiveDepSetIds", []):
            paths |= visit(child)
        cache[identifier] = paths
        return paths

    paths = set()
    for action in data.get("actions", []):
        for identifier in action.get("inputDepSetIds", []):
            paths |= visit(identifier)
    return paths


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--bazel", default="bazel")
    parser.add_argument("--module", type=Path, default=Path.cwd())
    parser.add_argument("--bazel-arg", action="append", default=[])
    parser.add_argument("--app-core", required=True)
    parser.add_argument("--app-apk", required=True)
    parser.add_argument("--test", action="append", required=True, metavar="APK=KERNEL")
    parser.add_argument("--hand-wired", action="store_true", help="Check kernel contents without test-APK asset provenance assertions.")
    args = parser.parse_args()
    try:
        module = args.module.resolve()
        root = Path(run(args.bazel, module, ["info", "execution_root"], []).strip())
        apk_path(args.bazel, module, root, args.app_apk, args.bazel_arg)
        if not args.hand_wired:
            app_assets = [path for path in outputs(args.bazel, module, root, args.app_core, args.bazel_arg) if path.name == "flutter_assets"]
            if not app_assets:
                raise RuntimeError("{} has no Flutter asset tree".format(args.app_core))
            app_bundles = {path.relative_to(root).as_posix() for path in app_assets}
        for item in args.test:
            apk_label, kernel_label = item.split("=", 1)
            apk = apk_path(args.bazel, module, root, apk_label, args.bazel_arg)
            kernel = kernel_path(args.bazel, module, root, kernel_label, apk_label, args.bazel_arg)
            with zipfile.ZipFile(apk) as archive:
                embedded = archive.read("assets/flutter_assets/kernel_blob.bin")
            if embedded != kernel.read_bytes():
                raise RuntimeError("{} kernel_blob.bin differs from {}".format(apk_label, kernel_label))
            if not args.hand_wired:
                graph = json.loads(run(args.bazel, module, [
                    "aquery", "--lockfile_mode=error", "--output=jsonproto",
                    "deps({})".format(apk_label),
                ], args.bazel_arg))
                all_inputs = input_paths(graph)
                app_assets_in_inputs = sorted(app_bundle for app_bundle in app_bundles if app_bundle in all_inputs)
                if app_assets_in_inputs:
                    raise RuntimeError("{} packages the app core's Flutter assets {}".format(apk_label, app_assets_in_inputs))
                asset_copy = "{}_assets/flutter_assets".format(apk_label.rsplit(":", 1)[-1])
                if not any(path.endswith(asset_copy) for path in all_inputs):
                    raise RuntimeError("{} does not consume its test-core FlutterAssetCopy output {}".format(apk_label, asset_copy))
                print("{}: kernel matches {}; app asset tree absent from APK inputs; test asset copy present".format(apk_label, kernel_label))
            else:
                print("{}: kernel matches {}".format(apk_label, kernel_label))
        return 0
    except (RuntimeError, OSError, KeyError, ValueError, zipfile.BadZipFile) as error:
        print("FAIL: {}".format(error), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
