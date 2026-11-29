#!/usr/bin/env python3
"""Write the pub lock input signature consumed by the pub hub extension."""

import argparse
import hashlib
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sdk-version-file", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("inputs", nargs="+", type=Path)
    args = parser.parse_args()

    inputs = args.inputs + [args.sdk_version_file]
    lines = ["{} {}".format(hashlib.sha256(path.read_bytes()).hexdigest(), path.name) for path in inputs]
    args.output.write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
