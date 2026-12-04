#!/usr/bin/env python3
import hashlib
import os
import subprocess
import time
from pathlib import Path

root = Path(__file__).resolve().parents[2] / 'examples/no_plugins'
os.chdir(root)
paths = [root / 'lib/main.dart', root / 'assets/watch.txt', root / 'android/app/src/main/AndroidManifest.xml', root / 'android/app/src/main/kotlin/com/example/no_plugins/MainActivity.kt']
originals = [p.read_bytes() for p in paths]
base = ['/tmp/bazelw', 'build', '-c', 'fastbuild', '--@rules_flutter_core//flutter:mode=debug', '--disk_cache=', '--remote_cache=', '//:run_android']
def build(label):
    start = time.monotonic()
    subprocess.run(base, check=True)
    digest = hashlib.sha256(Path('bazel-bin/android_deployable.fingerprint').read_bytes()).hexdigest()
    print(f'FINGERPRINT {label} {digest} build_seconds={time.monotonic()-start:.3f}', flush=True)
    return digest
try:
    baseline = build('baseline')
    changes = [originals[0] + b'\n// fingerprint experiment\n', originals[1] + b'\nfingerprint experiment\n', originals[2].replace(b'android:label="watch_native_change"', b'android:label="watch_native_change_2"'), originals[3].replace(b'class MainActivity : FlutterActivity()', b'class MainActivity : FlutterActivity() { fun watchMarker() = 42 }')]
    for i, (label, contents) in enumerate(zip(['dart', 'asset', 'manifest', 'kotlin'], changes)):
        paths[i].write_bytes(contents)
        got = build(label)
        print(f'CHECK {label} changed={got != baseline}', flush=True)
        paths[i].write_bytes(originals[i])
        if i >= 2:
            build('restored')
finally:
    for path, original in zip(paths, originals): path.write_bytes(original)
