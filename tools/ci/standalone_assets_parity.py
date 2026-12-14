#!/usr/bin/env python3
"""Build a tar and a standalone Flutter asset tree and require identical files.

Run from a Bazel module: `standalone_assets_parity.py TAR STANDALONE [-- BAZEL_FLAGS...]`.
Both trees must hold the same relative paths with the same SHA-256.
"""

import argparse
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
    parser.add_argument("--selftest", action="store_true")
    parser.add_argument("tar", nargs="?")
    parser.add_argument("standalone", nargs="?")
    parser.add_argument("flags", nargs="*", help="Bazel flags, after --")
    args = parser.parse_args()
    if args.selftest:
        selftest()
        return
    if not args.tar or not args.standalone:
        parser.error("TAR and STANDALONE targets are required")
    subprocess.run([args.bazel, "build", *args.flags, args.tar, args.standalone], check=True)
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
    mismatches = differences(tar, standalone)
    if mismatches:
        print("\n".join(mismatches))
        raise SystemExit(f"{args.standalone} differs from {args.tar}")
    print(f"{args.tar} and {args.standalone}: {len(tar)} asset files match by path and SHA-256")


if __name__ == "__main__":
    main()
