#!/usr/bin/env python3
"""Disposable Smooth watcher contention and feedback-loop measurement."""
import fcntl
import os
import pty
import re
import select
import signal
import subprocess
import sys
import termios
import time
from pathlib import Path

root = Path('/Users/samer/projects/watch-r4-smooth')
evidence = Path('/Users/samer/projects/flutter_bazel/.pi-flow/platform-evolution/prototypes/26')
source = root / 'packages/smooth_app/lib/entrypoints/android/main_google_play.dart'
manifest = root / 'packages/smooth_app/android/app/src/main/AndroidManifest.xml'
original_source, original_manifest = source.read_bytes(), manifest.read_bytes()
mode = sys.argv[1]
env = dict(os.environ, WATCH_PROBE='mux', WATCH_PROBE_AUTO='0', WATCH_PROBE_MUX=str(Path(__file__).with_name('multiplexer.py')))
cmd = [str(Path.home()/'.cache/platform-composition/bin/ibazel_darwin_arm64'), '-bazel_path', '/tmp/bazelw', 'run', '//packages/smooth_app:run_android', '--', '-d', 'emulator-5554', '-t', 'lib/entrypoints/android/main_google_play.dart', '-v']
master, slave = pty.openpty()
p = subprocess.Popen(cmd, cwd=root, env=env, stdin=slave, stdout=slave, stderr=slave, start_new_session=True, preexec_fn=lambda: fcntl.ioctl(0, termios.TIOCSCTTY, 0))
topfile = open(evidence / f'E4-r4-{mode}-top.log', 'w')
top = subprocess.Popen(['top', '-l', '0', '-s', '1', '-n', '0'], stdout=topfile, stderr=subprocess.STDOUT)
start = time.monotonic()
buf = bytearray()
starts = 0
ends = 0
last_protocol = start

def event(text):
    print(f'\nPROBE t={time.monotonic()-start:.3f} {text}', flush=True)

def pump(duration=.2):
    global starts, ends, last_protocol
    ready, _, _ = select.select([master], [], [], duration)
    if ready:
        try: data = os.read(master, 65536)
        except OSError: data = b''
        if data:
            os.write(1, data)
            buf.extend(data)
            current = bytes(buf)
            nstarts = current.count(b'MUX protocol=IBAZEL_BUILD_STARTED')
            nends = current.count(b'MUX protocol=IBAZEL_BUILD_COMPLETED')
            if (nstarts, nends) != (starts, ends):
                starts, ends = nstarts, nends
                last_protocol = time.monotonic()
                event(f'protocol-count started={starts} completed={ends}')
    if p.poll() is not None:
        raise RuntimeError(f'ibazel exited {p.returncode}')

def until(predicate, timeout, label):
    deadline = time.monotonic() + timeout
    while not predicate():
        if time.monotonic() > deadline: raise TimeoutError(label)
        pump()

def pause(seconds):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline: pump(min(.2, deadline-time.monotonic()))

def quiet(seconds=7, timeout=300):
    last = time.monotonic()
    def done():
        nonlocal last
        last = max(last, last_protocol)
        return starts == ends and time.monotonic()-last >= seconds
    until(done, timeout, 'watcher quiet')

def key(k):
    event(f'key={k}')
    os.write(master, k.encode())

def reload_sample(label, n):
    pos = len(buf)
    key('r')
    until(lambda: b'Reloaded ' in buf[pos:], 180, f'{label} {n} reload')
    section = bytes(buf[pos:])
    matches = re.findall(rb'Reloaded [^\r\n]*', section)
    event(f'{label} sample={n} reload={matches[-1].decode(errors="replace") if matches else "missing"}')

def edit_dart(n):
    replacement = f"  print('watch contention sample {n}');\n  launchSmoothApp(".encode()
    source.write_bytes(original_source.replace(b'  launchSmoothApp(', replacement))
    event(f'saved dart sample={n}')

def build_after(before):
    until(lambda: starts > before, 120, 'build did not start')
    until(lambda: ends >= starts, 300, 'build did not finish')
    quiet()

try:
    event('command='+repr(cmd)+' pid='+str(p.pid))
    until(lambda: b'Flutter run key commands.' in buf, 900, 'Flutter readiness')
    event('Flutter ready')
    quiet(30)
    event(f'initial 30s idle builds started={starts}')
    if mode == 'loop':
        for k in ('r', 'R'):
            before=starts; pos=len(buf); key(k)
            needle = b'Reloaded ' if k == 'r' else b'Restarted application'
            until(lambda: needle in buf[pos:], 180, f'{k} completion')
            event(f'{k} complete; starting 30s idle')
            pause(30)
            event(f'{k} interval builds={starts-before}')
        before=starts
        event('starting provisioned pub get')
        with open(evidence/'E5-r4-pub.log', 'w') as publog:
            pub = subprocess.Popen(['/tmp/bazelw', 'run', '@rules_flutter_core//flutter', '--', 'pub', 'get'], cwd=root/'packages/smooth_app', env=env, stdout=publog, stderr=subprocess.STDOUT)
            until(lambda: pub.poll() is not None, 600, 'pub get')
        event(f'pub get exit={pub.returncode}; starting 30s idle')
        pause(30)
        event(f'pub interval builds={starts-before}')
    else:
        for condition in ('idle', 'dart', 'native'):
            for n in range(1, 4):
                quiet()
                before=starts
                if condition == 'idle':
                    os.kill(p.pid, signal.SIGSTOP)
                    event('suspended ibazel while measuring idle reload')
                    edit_dart(f'{condition}-{n}')
                    reload_sample(condition, n)
                    os.kill(p.pid, signal.SIGCONT)
                    event('resumed ibazel')
                    build_after(before)
                elif condition == 'dart':
                    edit_dart(f'{condition}-{n}')
                    pause(1)
                    reload_sample(condition, n)
                    build_after(before)
                else:
                    manifest.write_bytes(original_manifest.replace(b'android:label="OpenFoodFacts"', f'android:label="OpenFoodFacts watch {n}"'.encode()))
                    event(f'saved Android manifest sample={n}')
                    until(lambda: starts > before, 120, 'native build start')
                    pause(1)
                    edit_dart(f'{condition}-{n}')
                    reload_sample(condition, n)
                    until(lambda: ends >= starts, 300, 'native build finish')
                    quiet(12)
                event(f'{condition} sample={n} completed; starts={starts} ends={ends}')
    key('q'); pause(3)
finally:
    try: os.kill(p.pid, signal.SIGCONT)
    except ProcessLookupError: pass
    source.write_bytes(original_source); manifest.write_bytes(original_manifest)
    if p.poll() is None:
        os.killpg(p.pid, signal.SIGTERM)
        try: p.wait(timeout=12)
        except subprocess.TimeoutExpired:
            try: os.killpg(p.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError): pass
            try: p.wait(timeout=3)
            except subprocess.TimeoutExpired: event('ibazel did not exit after teardown')
    top.terminate(); top.wait(); topfile.close()
    event(f'final ibazel={p.returncode} started={starts} completed={ends}')
    os.close(master); os.close(slave)
