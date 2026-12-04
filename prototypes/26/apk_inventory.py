#!/usr/bin/env python3
import hashlib
import sys
import zipfile
from pathlib import Path

path = Path(sys.argv[1])
print('APK', path, hashlib.file_digest(path.open('rb'), 'sha256').hexdigest())
with zipfile.ZipFile(path) as archive:
    for info in sorted(archive.infolist(), key=lambda i: i.filename):
        if not info.is_dir():
            with archive.open(info) as entry:
                digest = hashlib.file_digest(entry, 'sha256').hexdigest()
            print(digest, info.file_size, info.filename)
