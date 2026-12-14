import hashlib
import pathlib
import sys


def inventory(root):
    root = pathlib.Path(root)
    return {
        path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in root.rglob("*")
        if path.is_file()
    }


tar, standalone = map(inventory, sys.argv[1:3])
if tar != standalone:
    for path in sorted(tar.keys() | standalone.keys()):
        if tar.get(path) != standalone.get(path):
            print(f"{path}: tar={tar.get(path)} standalone={standalone.get(path)}")
    raise SystemExit("standalone and tar Flutter asset trees differ")
print(f"{len(tar)} asset files match by path and SHA-256")
