#!/usr/bin/env bash
# One line per archive method: <method> <sha256> <bytes>.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
t="$(mktemp -d)"; p=rules_flutter-0.0.0; paths=(LICENSE rules_flutter_android rules_flutter_core); rev="${1:-HEAD}"
sum() { python3 -c 'import hashlib,sys;d=open(sys.argv[2],"rb").read();print(sys.argv[1],hashlib.sha256(d).hexdigest(),len(d))' "$1" "$2"; }
git archive --format=tar.gz --prefix=$p/ "$rev" "${paths[@]}" > "$t/a"; sum git-targz "$t/a"
git archive --format=tar --prefix=$p/ "$rev" "${paths[@]}" > "$t/b"; sum git-tar "$t/b"
gzip -n < "$t/b" > "$t/c"; sum git-tar+gzip-n "$t/c"
python3 tools/release/archive.py --rev "$rev" --prefix $p "$t/d.tar" >/dev/null; sum py-tar "$t/d.tar"
python3 tools/release/archive.py --rev "$rev" --prefix $p --level 9 "$t/e.tar.gz" >/dev/null; sum py-gz9 "$t/e.tar.gz"
python3 tools/release/archive.py --rev "$rev" --prefix $p "$t/f.tar.gz" >/dev/null; sum py-gz-stored "$t/f.tar.gz"
rm -rf "$t"
{ git --version; gzip --version 2>&1 | head -1; python3 -c 'import sys,zlib;print("python",sys.version.split()[0],"zlib",zlib.ZLIB_RUNTIME_VERSION)'; uname -sm; } | tr '\n' ';' | sed 's/^/# /'; echo
