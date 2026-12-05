#!/usr/bin/env python3
"""Exercise direct and generated-source Flutter runs on an emulator."""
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
build = root / 'BUILD.bazel'
new_file = root / 'lib/overlay_new.dart'
original_source = source.read_text()
original_build = build.read_text()
flags = ['-c', 'fastbuild', '--@rules_flutter_core//flutter:mode=debug',
         '--android_platforms=@rules_android//:x86_64', '--lockfile_mode=error']


def run_session(direct):
    master, slave = pty.openpty()
    env = os.environ.copy()
    if direct:
        env['RULES_FLUTTER_RUN_DIRECT'] = '1'
    else:
        env.pop('RULES_FLUTTER_RUN_DIRECT', None)
    command = ['bazel', 'run', *flags, '//:run_android', '--', '-d', 'emulator-5554']
    print('COMMAND', command, 'direct=', direct, flush=True)
    process = subprocess.Popen(command, cwd=root, env=env, stdin=slave, stdout=slave,
                               stderr=slave, start_new_session=True,
                               preexec_fn=lambda: fcntl.ioctl(0, termios.TIOCSCTTY, 0))
    data = bytearray()

    def receive(needle, start=0, timeout=900):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if needle in data[start:]:
                return
            if select.select([master], [], [], 0.2)[0]:
                try:
                    chunk = os.read(master, 65536)
                except OSError:
                    break
                if not chunk:
                    break
                data.extend(chunk)
                sys.stdout.buffer.write(chunk)
                sys.stdout.buffer.flush()
            elif process.poll() is not None:
                break
        raise RuntimeError(f'missing {needle!r}, exit={process.poll()}')

    def change_and_reload(text, marker):
        source.write_text(text)
        time.sleep(1.5)
        start = len(data)
        os.write(master, b'r')
        receive(marker.encode(), start, 120)
        receive(b'Reloaded ', start, 120)
        print('\nPASS', marker, flush=True)

    try:
        receive(b'Flutter run key commands.', timeout=1200)
        receive(b'OVERLAY_VALUE source-before ' + (b'direct' if direct else b'generated-before'))
        print('\nPASS launch', 'direct' if direct else 'overlay', flush=True)
        text = source.read_text().replace('source-before', 'source-after')
        change_and_reload(text, 'OVERLAY_VALUE source-after ' + ('direct' if direct else 'generated-before'))
        if not direct:
            new_file.write_text("const String addedValue = 'new-file';\n")
            text = text.replace("import 'gen_info.dart';", "import 'gen_info.dart';\nimport 'overlay_new.dart';")
            text = text.replace('$generatedGreeting', '$generatedGreeting $addedValue')
            change_and_reload(text, 'OVERLAY_VALUE source-after generated-before new-file')
            build.write_text(original_build.replace('generated-before', 'generated-after'))
            print('COMMAND bazel build', *flags, '//:gen_lib', flush=True)
            subprocess.run(['bazel', 'build', *flags, '//:gen_lib'], cwd=root, check=True, timeout=600)
            start = len(data)
            os.write(master, b'r')
            receive(b'OVERLAY_VALUE source-after generated-after new-file', start, 120)
            receive(b'Reloaded ', start, 120)
            print('\nPASS generated rebuild', flush=True)
            start = len(data)
            os.write(master, b'R')
            receive(b'OVERLAY_VALUE source-after generated-after new-file', start, 120)
            receive(b'Restarted application', start, 120)
            print('\nPASS restart', flush=True)
        start = len(data)
        os.write(master, b'q')
        receive(b'Application finished.', start, 120)
        result = process.wait(timeout=60)
        if result:
            raise RuntimeError(f'run exited {result}')
        print('\nPASS quit', 'direct' if direct else 'overlay', flush=True)
    finally:
        if process.poll() is None:
            os.killpg(process.pid, signal.SIGTERM)
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait()
        os.close(master)
        os.close(slave)


try:
    subprocess.run(['uname', '-a'], check=True)
    subprocess.run(['bazel', 'run', '--lockfile_mode=error', '@rules_flutter_core//flutter', '--', 'pub', 'get'], cwd=root, check=True, timeout=900)
    source.write_text(original_source.replace("import 'gen_info.dart';", "const String generatedGreeting = 'direct';"))
    run_session(True)
    source.write_text(original_source)
    run_session(False)
finally:
    source.write_text(original_source)
    build.write_text(original_build)
    new_file.unlink(missing_ok=True)
