#!/usr/bin/env python3
"""Write the release archive: both module roots and the license, from a commit.

The bytes depend only on the archived paths, modes and contents. Commit ids,
times, owners, umask, git configuration and compressor versions do not enter.
"""

import argparse
import hashlib
import io
import subprocess
import tarfile
import zlib
from pathlib import Path

PATHS = ("LICENSE", "rules_flutter_android", "rules_flutter_core")
MODES = {"100644": 0o644, "100755": 0o755}


def git(*args, data=None):
    return subprocess.run(["git", *args], input=data, check=True, stdout=subprocess.PIPE).stdout


def entries(rev):
    """(path, mode, bytes) in path order, read from git objects, not the checkout."""
    listing = []
    for line in git("ls-tree", "-r", "-z", "--full-tree", rev, "--", *PATHS).split(b"\0"):
        if not line:
            continue
        meta, path = line.split(b"\t", 1)
        mode, _, oid = meta.decode().split()
        if mode not in MODES:
            raise SystemExit(f"unsupported mode {mode}: {path!r}")
        listing.append((path.decode(), MODES[mode], oid))
    found = {path.split("/")[0] for path, _, _ in listing}
    if found != set(PATHS):
        raise SystemExit(f"{rev} lacks {sorted(set(PATHS) - found)}")
    stream = io.BytesIO(git("cat-file", "--batch", data="".join(f"{oid}\n" for _, _, oid in listing).encode()))
    contents = {}
    for path, mode, oid in listing:
        size = int(stream.readline().split()[2])
        contents[path] = (mode, stream.read(size))
        stream.read(1)
    return [(path, *contents[path]) for path in sorted(contents)]


def tar_bytes(files, prefix):
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w", format=tarfile.PAX_FORMAT) as tar:
        for path, mode, data in files:
            info = tarfile.TarInfo(f"{prefix}/{path}")
            info.mode, info.size = mode, len(data)
            tar.addfile(info, io.BytesIO(data))
    return out.getvalue()


def gzip_bytes(data, level):
    """gzip with no name or time. Level 0 writes stored blocks without zlib."""
    if level:
        deflate = zlib.compressobj(level, zlib.DEFLATED, -15)
        body = deflate.compress(data) + deflate.flush()
    else:
        parts = []
        for start in range(0, len(data), 65535):
            chunk = data[start : start + 65535]
            last = start + 65535 >= len(data)
            parts += [bytes([last]), len(chunk).to_bytes(2, "little"), (len(chunk) ^ 0xFFFF).to_bytes(2, "little"), chunk]
        body = b"".join(parts)
    trailer = zlib.crc32(data).to_bytes(4, "little") + (len(data) & 0xFFFFFFFF).to_bytes(4, "little")
    return b"\x1f\x8b\x08\0\0\0\0\0\0\xff" + body + trailer


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--rev", default="HEAD")
    parser.add_argument("--prefix", required=True)
    parser.add_argument("--level", type=int, default=0)
    parser.add_argument("out", type=Path, help="NAME.tar or NAME.tar.gz")
    args = parser.parse_args()
    data = tar_bytes(entries(args.rev), args.prefix)
    if args.out.name.endswith(".gz"):
        data = gzip_bytes(data, args.level)
    args.out.write_bytes(data)
    print(hashlib.sha256(data).hexdigest(), args.out.name, len(data))


if __name__ == "__main__":
    main()
