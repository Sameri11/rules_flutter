#!/usr/bin/env python3
"""Exercise interactive watch mode on the active emulator."""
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

root = Path(__file__).resolve().parents[2] / 'examples/pub_plugins'
source = root / 'lib/main.dart'
manifest = root / 'android/app/src/main/AndroidManifest.xml'
bazelrc = root / '.bazelrc'
originals = {path: path.read_bytes() for path in (source, manifest, bazelrc)}
master, slave = pty.openpty()
process = None
output = bytearray()


def receive(needle, timeout=600):
    start = len(output)
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        ready, _, _ = select.select([master], [], [], 0.2)
        if ready:
            try:
                data = os.read(master, 65536)
            except OSError:
                break
            output.extend(data)
            sys.stdout.buffer.write(data)
            sys.stdout.buffer.flush()
            if needle in output[start:]:
                return
        if process.poll() is not None:
            break
    raise RuntimeError(f'missing {needle!r}')


def drain(seconds):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        ready, _, _ = select.select([master], [], [], 0.2)
        if ready:
            try:
                data = os.read(master, 65536)
            except OSError:
                break
            output.extend(data)
            sys.stdout.buffer.write(data)
            sys.stdout.buffer.flush()


try:
    bazelrc.write_bytes(originals[bazelrc] + b'\nbuild:watch_debug --@rules_flutter_core//flutter:mode=debug\n')
    bazel = os.environ.get('BAZEL', 'bazel')
    command = ['ibazel', '-bazel_path', subprocess.check_output(['which', bazel], text=True).strip(), 'run', '--config=watch_debug', '--compilation_mode=fastbuild', '//:run_android', '--', '-d', 'emulator-5554']
    process = subprocess.Popen(command, cwd=root, stdin=slave, stdout=slave, stderr=slave, start_new_session=True, preexec_fn=lambda: fcntl.ioctl(0, termios.TIOCSCTTY, 0))
    receive(b'Flutter run key commands.', 900)
    drain(5)
    start = len(output)
    source.write_bytes(originals[source] + b'\n// watch reload\n')
    receive(b'IBAZEL BUILD SUCCESS')
    drain(3)
    if b'native change built:' in output[start:] or b'configuration changed:' in output[start:]:
        raise RuntimeError('Dart-only edit printed a watch status')
    os.write(master, b'r')
    receive(b'Reloaded ')
    old = b'android:label="pub_plugins"'
    if old not in originals[manifest]:
        raise RuntimeError('manifest label not found')
    manifest.write_bytes(originals[manifest].replace(old, b'android:label="pub_plugins_watch"', 1))
    receive(b'native change built: stop the watcher (Ctrl-C) and run it again to reinstall')
    os.write(master, b'q')
    receive(b'Application finished.')
    drain(2)
    for _ in range(2):
        os.write(master, b'\x03')
        drain(3)
    if process.poll() is None:
        raise RuntimeError('watcher did not exit')
    print('\nWatch cycle passed', flush=True)
finally:
    if process is not None and process.poll() is None:
        try:
            process.terminate()
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
        except ProcessLookupError:
            process.wait()
    for path, contents in originals.items():
        path.write_bytes(contents)
    os.close(master)
    os.close(slave)
