#!/usr/bin/env python3
import fcntl
import os
import pty
import select
import signal
import subprocess
import sys
import termios
import time
from pathlib import Path

workspace = Path(__file__).resolve().parents[2] / 'examples/no_plugins'
source = workspace / 'lib/main.dart'
manifest = workspace / 'android/app/src/main/AndroidManifest.xml'
a, b = source.read_bytes(), manifest.read_bytes()
master, slave = pty.openpty()
initial = termios.tcgetattr(slave)
cmd = [str(Path.home()/'.cache/platform-composition/bin/ibazel_darwin_arm64'), '-bazel_path', '/tmp/bazelw', 'run', '//:run_android', '--', '-d', 'emulator-5554']
p = subprocess.Popen(cmd, cwd=workspace, stdin=slave, stdout=slave, stderr=slave, start_new_session=True, preexec_fn=lambda: fcntl.ioctl(0, termios.TIOCSCTTY, 0))
seen = bytearray()
def event(message):
    print('\nPROBE ' + message, flush=True)
def until(needle, timeout=600):
    start = len(seen)
    sample_at = time.monotonic() + 5
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if time.monotonic() >= sample_at:
            rows = subprocess.check_output(['ps', '-A', '-o', 'pid=,ppid=,pgid=,tpgid=,stat=,comm='], text=True)
            event('\n'.join(row for row in rows.splitlines() if 'ibazel' in row or 'dart' in row or 'run_android' in row or 'bazel_script_path' in row))
            sample_at = time.monotonic() + 10
        ready, _, _ = select.select([master], [], [], 1)
        if ready:
            chunk = os.read(master, 65536)
            if not chunk: break
            sys.stdout.buffer.write(chunk); sys.stdout.buffer.flush()
            seen.extend(chunk)
            if needle in seen[start:]: return bytes(seen[start:])
        if p.poll() is not None: break
    raise RuntimeError('missing ' + repr(needle))
def key(value):
    os.write(master, value); event('key ' + repr(value))
try:
    until(b'Flutter run key commands.', 30)
    time.sleep(3)
    key(b'r'); until(b'Performing hot reload')
    time.sleep(5)
    key(b'R'); until(b'Performing hot restart')
    time.sleep(8)
    key(b'q'); until(b'Application finished.')
    source.write_bytes(a + b'\n// restart after quit\n')
    until(b'Flutter run key commands.', 900)
    event('q exited Flutter and a rebuild relaunched it')
    time.sleep(5)
    source.write_bytes(a + b'\n// watch edit\n')
    result = until(b'Build completed successfully')
    time.sleep(3)
    event('Dart edit status absent=' + str(b'native change built:' not in result and b'configuration changed:' not in result))
    manifest.write_bytes(b.replace(b'android:label="watch_native_change"', b'android:label="watch_native_change_2"', 1))
    until(b'native change built:', 600)
    event('foreground pgid=' + str(os.tcgetpgrp(slave)))
    event(subprocess.check_output(['ps', '-A', '-o', 'pid=,ppid=,pgid=,tpgid=,comm='], text=True))
    key(b'\x03')
    until(b'SIGINT', 90)
    event('first Ctrl-C received by watcher')
    key(b'\x03')
    p.wait(timeout=90)
    event('second Ctrl-C exit=' + str(p.returncode))
finally:
    source.write_bytes(a); manifest.write_bytes(b)
    if p.poll() is None:
        os.killpg(p.pid, signal.SIGTERM)
        try:
            p.wait(timeout=10)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()
    event('initial flags=' + repr(initial))
    try:
        event('final flags=' + repr(termios.tcgetattr(slave)))
    except termios.error as exc:
        event('final flags unavailable: ' + str(exc))
    os.close(master); os.close(slave)
