#!/usr/bin/env python3
"""Build a tar and a standalone Flutter asset tree and require identical files.

Run from a Bazel module: `standalone_assets_parity.py TAR STANDALONE [-- BAZEL_FLAGS...]`.
Both trees must hold the same relative paths with the same SHA-256.
"""

import argparse
import gzip
import hashlib
import pathlib
import subprocess


def inventory(root):
    return {
        path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def differences(tar, standalone):
    return [
        f"{path}: tar={tar.get(path)} standalone={standalone.get(path)}"
        for path in sorted(tar.keys() | standalone.keys())
        if tar.get(path) != standalone.get(path)
    ]


def output_tree(bazel, flags, execution_root, target):
    files = subprocess.run(
        [bazel, "cquery", *flags, "--output=files", target],
        check=True,
        text=True,
        stdout=subprocess.PIPE,
    ).stdout.split()
    if len(files) != 1:
        raise SystemExit(f"{target}: expected one asset tree, got {files}")
    tree = execution_root / files[0]
    if not tree.is_dir():
        raise SystemExit(f"{target}: {tree} is not a directory")
    return tree


def selftest():
    import tempfile

    with tempfile.TemporaryDirectory() as scratch:
        tar, standalone = pathlib.Path(scratch, "tar"), pathlib.Path(scratch, "standalone")
        for root in (tar, standalone):
            (root / "assets").mkdir(parents=True)
            (root / "assets" / "my%20file.png").write_bytes(b"x")
        assert differences(inventory(tar), inventory(standalone)) == []
        (standalone / "assets" / "my%20file.png").rename(standalone / "assets" / "my file.png")
        assert differences(inventory(tar), inventory(standalone)) == [
            "assets/my file.png: tar=None standalone=" + hashlib.sha256(b"x").hexdigest(),
            "assets/my%20file.png: tar=" + hashlib.sha256(b"x").hexdigest() + " standalone=None",
        ]
    print("OK: standalone_assets_parity selftest")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bazel", default="bazel")
    parser.add_argument("--absent-from", metavar="TARGET", help="require paths and license text to be absent from this target's asset tree")
    parser.add_argument("--absent", action="append", default=[], metavar="PATH", help="asset-tree path to require absent (repeatable)")
    parser.add_argument("--absent-license", action="append", default=[], metavar="TEXT", help="license text to require absent from NOTICES.Z (repeatable)")
    parser.add_argument("--require-in", metavar="TARGET", help="require paths and license text to be present in this target's asset tree")
    parser.add_argument("--require", action="append", default=[], metavar="PATH", help="asset-tree path to require present (repeatable)")
    parser.add_argument("--require-license", action="append", default=[], metavar="TEXT", help="license text to require in NOTICES.Z (repeatable)")
    parser.add_argument("--selftest", action="store_true")
    parser.add_argument("tar", nargs="?")
    parser.add_argument("standalone", nargs="?")
    parser.add_argument("flags", nargs="*", help="Bazel flags, after --")
    args = parser.parse_intermixed_args()
    if args.selftest:
        selftest()
        return
    if not args.tar or not args.standalone:
        parser.error("TAR and STANDALONE targets are required")
    if (args.absent or args.absent_license) and not args.absent_from:
        parser.error("--absent and --absent-license require --absent-from")
    if (args.require or args.require_license) and not args.require_in:
        parser.error("--require and --require-license require --require-in")
    targets = [args.tar, args.standalone]
    if args.absent_from:
        targets.append(args.absent_from)
    if args.require_in and args.require_in not in targets:
        targets.append(args.require_in)
    subprocess.run([args.bazel, "build", *args.flags, *targets], check=True)
    execution_root = pathlib.Path(
        subprocess.run(
            [args.bazel, "info", *args.flags, "execution_root"],
            check=True,
            text=True,
            stdout=subprocess.PIPE,
        ).stdout.strip()
    )
    tar, standalone = (
        inventory(output_tree(args.bazel, args.flags, execution_root, target))
        for target in (args.tar, args.standalone)
    )
    if not tar or not standalone:
        raise SystemExit(f"{args.tar} and {args.standalone}: asset trees must not be empty")
    mismatches = differences(tar, standalone)
    if mismatches:
        print("\n".join(mismatches))
        raise SystemExit(f"{args.standalone} differs from {args.tar}")
    print(f"{args.tar} and {args.standalone}: {len(tar)} asset files match by path and SHA-256")
    if args.absent_from:
        absent_tree = output_tree(args.bazel, args.flags, execution_root, args.absent_from)
        present = sorted(path for path in args.absent if (absent_tree / path).exists())
        if present:
            raise SystemExit(f"{args.absent_from}: forbidden assets are present: {present}")
        notices = absent_tree / "NOTICES.Z"
        if args.absent_license and not notices.is_file():
            raise SystemExit(f"{args.absent_from}: NOTICES.Z is missing")
        notice_text = gzip.decompress(notices.read_bytes()).decode("utf-8") if notices.is_file() else ""
        present_licenses = [text for text in args.absent_license if text in notice_text]
        if present_licenses:
            raise SystemExit(f"{args.absent_from}: forbidden license text is present: {present_licenses}")
        print(f"{args.absent_from}: forbidden assets and license text are absent")
    if args.require_in:
        required_tree = output_tree(args.bazel, args.flags, execution_root, args.require_in)
        missing = sorted(path for path in args.require if not (required_tree / path).is_file())
        if missing:
            raise SystemExit(f"{args.require_in}: required assets are missing: {missing}")
        notices = required_tree / "NOTICES.Z"
        notice_text = gzip.decompress(notices.read_bytes()).decode("utf-8") if notices.is_file() else ""
        missing_licenses = [text for text in args.require_license if text not in notice_text]
        if missing_licenses:
            raise SystemExit(f"{args.require_in}: required license text is missing: {missing_licenses}")
        print(f"{args.require_in}: required assets and license text are present")


if __name__ == "__main__":
    main()
