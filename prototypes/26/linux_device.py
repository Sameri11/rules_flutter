#!/usr/bin/env python3
import os
import select
import subprocess
import sys
import time
from pathlib import Path

root = Path(__file__).resolve().parents[2] / 'examples/pub_plugins'
os.chdir(root)
source = root / 'lib/main.dart'
manifest = root / 'android/app/src/main/AndroidManifest.xml'
original_source = source.read_bytes()
original_manifest = manifest.read_bytes()
cmd = 'ibazel -bazel_path "$(command -v bazel)" run -c fastbuild --@rules_flutter_core//flutter:mode=debug //:run_android -- -d emulator-5554'
p = subprocess.Popen(['script', '-qec', cmd, '/dev/null'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
buffer = bytearray()
def until(needle, timeout=600):
    start = len(buffer)
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        ready, _, _ = select.select([p.stdout], [], [], 1)
        if ready:
            chunk = os.read(p.stdout.fileno(), 65536)
            if not chunk:
                break
            sys.stdout.buffer.write(chunk)
            sys.stdout.buffer.flush()
            buffer.extend(chunk)
            if needle in buffer[start:]:
                return bytes(buffer[start:])
        if p.poll() is not None:
            break
    raise RuntimeError('missing ' + repr(needle))
try:
    until(b'Flutter run key commands.', 900)
    time.sleep(5)
    source.write_bytes(original_source + b'\n// watch cycle\n')
    dart_log = until(b'Build completed successfully')
    time.sleep(3)
    if b'native change built:' in dart_log or b'configuration changed:' in dart_log:
        raise RuntimeError('Dart edit printed a status line')
    print('\nCYCLE Dart edit: no status', flush=True)
    manifest.write_bytes(original_manifest.replace(b'android:label="pub_plugins"', b'android:label="pub_plugins_watch"', 1))
    until(b'native change built:', 600)
    print('\nCYCLE manifest edit: native status', flush=True)
    p.stdin.write(b'\x03')
    p.stdin.flush()
    until(b'SIGINT', 90)
    p.stdin.write(b'\x03')
    p.stdin.flush()
    p.wait(timeout=90)
    print('\nCYCLE Ctrl-C stopped watcher', flush=True)
finally:
    source.write_bytes(original_source)
    manifest.write_bytes(original_manifest)
    if p.poll() is None:
        p.kill()
        p.wait()
