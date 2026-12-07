#!/usr/bin/env python3
"""Exercise the run target and attach on the active emulator."""
import hashlib
import json
import os
from pathlib import Path
import pty
import re
import select
import signal
import sys
import subprocess
import time

class Lines:
    def __init__(self, stream):
        self.stream = stream
        self.buffer = bytearray()
        self.history = []

    def read(self, timeout):
        end = time.monotonic() + timeout
        while True:
            index = self.buffer.find(b'\n')
            if index >= 0:
                line = bytes(self.buffer[:index + 1])
                del self.buffer[:index + 1]
                return line
            remaining = end - time.monotonic()
            if remaining <= 0 or not select.select([self.stream], [], [], remaining)[0]:
                return None
            data = os.read(self.stream.fileno(), 65536)
            if not data:
                line = bytes(self.buffer)
                self.buffer.clear()
                return line
            self.buffer.extend(data)


def events(line):
    try:
        items = json.loads(line)
    except (ValueError, TypeError):
        return []
    return [item for item in items if isinstance(item, dict)] if isinstance(items, list) else []


def record(lines, timeout):
    line = lines.read(timeout)
    if line:
        text = line.decode(errors='replace')
        lines.history.append(text)
        print(text, end='', flush=True)
    return line


def receive(lines, predicate, timeout=180):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        line = record(lines, min(1, end - time.monotonic()))
        if line is None:
            continue
        if not line:
            break
        for item in events(line):
            if predicate(item):
                return item
    raise RuntimeError('Flutter machine event missing')


def logged(line, text):
    return text in line or any(
        item.get('event') == 'app.log' and text in item.get('params', {}).get('log', '') for item in events(line)
    )


def wait_log(lines, text, start, timeout=180):
    """Returns the history index of the first line since start that contains text.

    Device output arrives either as raw lines or as app.log events, and either
    side of the request's result.
    """
    end = time.monotonic() + timeout
    index = start
    while True:
        while index < len(lines.history):
            if logged(lines.history[index], text):
                return index
            index += 1
        remaining = end - time.monotonic()
        if remaining <= 0 or record(lines, min(1, remaining)) == b'':
            raise RuntimeError('Flutter log missing: ' + text)


def stop_app(process, lines, app):
    process.stdin.write((json.dumps([{'id': 'stop', 'method': 'app.stop', 'params': {'appId': app}}]) + '\n').encode())
    process.stdin.flush()
    receive(lines, lambda item: item.get('id') == 'stop' or (
        item.get('event') == 'app.stop' and item.get('params', {}).get('appId') == app
    ))
    if process.wait(timeout=30):
        raise RuntimeError('run failed')


def attach_args(bazel, lock, url):
    return [bazel, 'run', '-c', 'fastbuild', '--@rules_flutter_core//flutter:mode=debug',
            lock, '//:run_android', '--', 'attach', '--debug-url=' + url, '-d', 'emulator-5554']


if sys.argv[1:] == ['--selftest']:
    assert attach_args('bazel', '--lockfile_mode=error', 'http://device/') == [
        'bazel', 'run', '-c', 'fastbuild', '--@rules_flutter_core//flutter:mode=debug',
        '--lockfile_mode=error', '//:run_android', '--', 'attach',
        '--debug-url=http://device/', '-d', 'emulator-5554']
    child = subprocess.Popen(
        [sys.executable, '-c', 'import sys,time; sys.stdout.write("first\\nsecond\\n"); sys.stdout.flush(); time.sleep(5)'],
        stdout=subprocess.PIPE,
    )
    try:
        lines = Lines(child.stdout)
        assert lines.read(2) == b'first\n'
        assert lines.read(0.5) == b'second\n'
        assert events(b'"verbose string"') == []
        assert events(b'{"verbose": true}') == []
        assert events(b'[{"event":"app.started"}]')[0]['event'] == 'app.started'
    finally:
        child.kill()
        child.wait()
    for message in (
        '[{"event":"app.stop","params":{"appId":"test-app"}}]',
        '[{"id":"stop","result":true}]\n[{"event":"app.stop","params":{"appId":"test-app"}}]',
    ):
        child = subprocess.Popen(
            [sys.executable, '-c', 'import sys; sys.stdin.readline(); print(sys.argv[1])', message],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        )
        try:
            stop_app(child, Lines(child.stdout), 'test-app')
        finally:
            if child.poll() is None:
                child.kill()
                child.wait()
    child = subprocess.Popen(
        [sys.executable, '-c', 'import sys, time\n'
         'for line in sys.argv[1:]:\n'
         '    print(line, flush=True)\n'
         '    time.sleep(0.3)\n'
         'time.sleep(5)\n',
         'I/flutter ( 1): RUN_PROOF early',
         '[{"id":"4","result":{"code":0}}]',
         'I/flutter ( 1): RUN_PROOF late',
         '[{"event":"app.log","params":{"appId":"a","log":"RUN_PROOF event"}}]'],
        stdout=subprocess.PIPE,
    )
    try:
        lines = Lines(child.stdout)
        receive(lines, lambda item: item.get('id') == '4', 5)
        start = 0
        for text in ('RUN_PROOF early', 'RUN_PROOF late', 'RUN_PROOF event'):
            start = wait_log(lines, text, start, 5) + 1
        late = lines.history.index('I/flutter ( 1): RUN_PROOF late\n')
        for text, start in (('RUN_PROOF missing', 0), ('RUN_PROOF early', late + 1)):
            try:
                wait_log(lines, text, start, 0.5)
            except RuntimeError:
                continue
            raise AssertionError(f'{text} was reported present from line {start}')
    finally:
        child.kill()
        child.wait()
    print('PASS buffered line reader')
    sys.exit(0)


ROOT = Path(__file__).resolve().parents[2] / 'examples/pub_plugins'
BAZEL = os.environ.get('BAZEL', 'bazel')
os.chdir(ROOT)
lock = '--lockfile_mode=' + os.environ.get('BAZEL_LOCKFILE_MODE', 'error')
subprocess.run([BAZEL, 'run', lock, '@rules_flutter_core//flutter', '--', 'pub', 'get'], check=True)
base = subprocess.check_output([BAZEL, 'info', 'output_base', lock], text=True).strip()
sdk = Path(base) / 'external/sameri11_rules_flutter_core++flutter+flutter_sdk'

def inventory():
    rows = []
    for parent, dirs, files in os.walk(sdk, followlinks=True):
        for name in sorted(dirs + files):
            p = Path(parent) / name
            s = p.lstat()
            if p.is_symlink():
                value = os.readlink(p)
            elif p.is_file():
                h = hashlib.sha256()
                with p.open('rb') as f:
                    for block in iter(lambda: f.read(1048576), b''):
                        h.update(block)
                value = h.hexdigest()
            else:
                value = ''
            rows.append((str(p.relative_to(sdk)), s.st_mode, s.st_size, value))
    return sorted(rows)

before = inventory()
new_source = ROOT / 'lib/run_new.dart'
if new_source.exists():
    raise RuntimeError(f'refusing to overwrite {new_source}')
args = [BAZEL, 'run', '-c', 'fastbuild', '--@rules_flutter_core//flutter:mode=debug', lock, '//:run_android', '--', '--machine', '-d', 'emulator-5554']
p = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
run_lines = Lines(p.stdout)

def receive_run(predicate, timeout=180):
    return receive(run_lines, predicate, timeout)

def request(i, method, params):
    p.stdin.write((json.dumps([{'id': str(i), 'method': method, 'params': params}]) + '\n').encode())
    p.stdin.flush()
    return receive_run(lambda item: item.get('id') == str(i))

source = ROOT / 'run/run_entry.dart'
generated_input = ROOT / 'run_generated.txt'
original_source = source.read_text()
original_generated = generated_input.read_text()

def restart(i, app, full, expected):
    start = len(run_lines.history)
    result = request(i, 'app.restart', {'appId': app, 'fullRestart': full})
    if result.get('result', {}).get('code') != 0:
        raise RuntimeError(result)
    for text in expected:
        start = wait_log(run_lines, text, start) + 1

try:
    app = receive_run(lambda item: item.get('event') == 'app.started', timeout=900)['params']['appId']
    start = wait_log(run_lines, 'RUN_PROOF entry define=define-value', 0) + 1
    wait_log(run_lines, 'RUN_PROOF source-initial generated', start)
    source.write_text(original_source.replace('source-initial', 'source-edited'))
    restart(1, app, False, ['RUN_PROOF source-edited generated'])
    new_source.write_text("const String runNew = 'new-file';\n")
    changed = ("import 'package:pub_plugins/run_new.dart';\n" + original_source).replace(
        'source-initial $runGenerated', 'source-new $runGenerated $runNew')
    source.write_text(changed)
    time.sleep(1)
    restart(2, app, False, ['RUN_PROOF source-new generated new-file'])
    generated_input.write_text("const String runGenerated = 'generated-rebuilt';\n")
    subprocess.run([BAZEL, 'build', '-c', 'fastbuild', '--@rules_flutter_core//flutter:mode=debug', lock, '//:run_android'], check=True)
    restart(3, app, False, ['RUN_PROOF source-new generated-rebuilt new-file'])
    restart(4, app, True, [
        'RUN_PROOF entry define=define-value',
        'RUN_PROOF source-new generated-rebuilt new-file',
    ])
    stop_app(p, run_lines, app)
finally:
    source.write_text(original_source)
    generated_input.write_text(original_generated)
    new_source.unlink(missing_ok=True)
    if p.poll() is None:
        p.kill()
        p.wait()

adb = ['adb', '-s', 'emulator-5554']
subprocess.run(adb + ['shell', 'am', 'force-stop', 'com.example.pub_plugins'], check=True)
reader = subprocess.Popen(adb + ['logcat', '-T', '1', '-v', 'brief'], stdout=subprocess.PIPE)
log_lines = Lines(reader.stdout)
try:
    subprocess.run(adb + ['shell', 'am', 'start', '-n', 'com.example.pub_plugins/.MainActivity'], check=True)
    end = time.monotonic() + 60
    url = None
    while time.monotonic() < end:
        line = log_lines.read(min(1, end - time.monotonic()))
        if line is None:
            continue
        if not line:
            break
        match = re.search(rb'(http://127\.0\.0\.1:\d+/[A-Za-z0-9_=-]+/)', line)
        if match and b'Dart VM service' in line:
            url = match.group(1).decode()
            break
    if not url:
        raise RuntimeError('device VM service URL missing')
    pid, fd = pty.fork()
    if pid == 0:
        os.execvp(BAZEL, attach_args(BAZEL, lock, url))
    output = b''
    end = time.monotonic() + 120
    phase = 0
    proofs = (b'q Quit', b'RUN_PROOF source-attach-reload generated define=define-value',
              b'RUN_PROOF source-attach-restart generated define=define-value')
    while time.monotonic() < end:
        if select.select([fd], [], [], 1)[0]:
            try:
                data = os.read(fd, 65536)
            except OSError:
                break
            if not data:
                break
            print(data.decode(errors='replace'), end='', flush=True)
            output += data
            if proofs[phase] in output:
                if phase < 2:
                    source.write_text(original_source.replace(
                        'source-initial', ('source-attach-reload', 'source-attach-restart')[phase]))
                    time.sleep(1)
                    os.write(fd, (b'r', b'R')[phase])
                    phase += 1
                    output = b''
                else:
                    os.write(fd, b'q')
                    break
    end = time.monotonic() + 30
    status = None
    while phase == 2 and time.monotonic() < end:
        finished, status = os.waitpid(pid, os.WNOHANG)
        if finished:
            break
        if select.select([fd], [], [], 1)[0]:
            try:
                print(os.read(fd, 65536).decode(errors='replace'), end='', flush=True)
            except OSError:
                pass
    else:
        os.kill(pid, signal.SIGTERM)
        _, status = os.waitpid(pid, 0)
        raise RuntimeError('attach did not exit')
    if phase != 2 or status:
        raise RuntimeError('attach failed')
finally:
    source.write_text(original_source)
    reader.terminate()
    reader.wait()
if inventory() != before:
    raise RuntimeError('Flutter SDK changed during run or attach')
