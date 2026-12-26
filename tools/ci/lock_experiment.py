"""Strips or compares the consumer lockfile (measurement only)."""
import json
import subprocess
import sys

LOCK = "tests/consumer/MODULE.bazel.lock"
if sys.argv[1] == "strip":
    lock = json.load(open(LOCK))
    lock["moduleExtensions"] = {}
    lock["facts"] = {}
    json.dump(lock, open(LOCK, "w"), indent=2)
else:
    old = json.loads(subprocess.check_output(["git", "show", "HEAD:" + LOCK]))
    new = json.load(open(LOCK))
    for key in sorted(set(old) | set(new)):
        a, b = old.get(key), new.get(key)
        if isinstance(a, dict) and isinstance(b, dict):
            print("LOCK", key, len(a), "->", len(b), "missing", sorted(set(a) - set(b)), "extra", sorted(set(b) - set(a)), "changed", sorted(k for k in set(a) & set(b) if a[k] != b[k]))
        else:
            print("LOCK", key, "same" if a == b else "DIFFERENT")
    print("LOCK EQUAL", old == new)
