#!/usr/bin/env python3
"""Run disposable watcher sessions in a PTY and record timed observations."""
import fcntl
import os
import pty
import re
import select
import signal
import subprocess
import sys
import time
import termios
import tty
from pathlib import Path

mode = sys.argv[1]
workspace = Path(__file__).resolve().parents[2] / 'examples/no_plugins'
source = workspace / 'lib/main.dart'
original = source.read_bytes()
master, slave = pty.openpty()
initial_termios = termios.tcgetattr(slave)
env = dict(os.environ, WATCH_PROBE=mode.split('-')[0])
if '-path' in mode:
    env['WATCH_TTY_PATH'] = '1'
command = [str(Path.home()/'.cache/platform-composition/bin/ibazel_darwin_arm64'), '-bazel_path', '/tmp/bazelw', 'run', '//:run_android', '--', '-d', 'emulator-5554', '-v']
print('DRIVER command:', command, 'mode:', mode, flush=True)
p = subprocess.Popen(command, cwd=workspace, env=env, stdin=slave, stdout=slave, stderr=slave, start_new_session=True, preexec_fn=lambda: fcntl.ioctl(0, termios.TIOCSCTTY, 0))
print('DRIVER initial_tty_lflag', initial_termios[3], flush=True)
start = time.monotonic()
seen = bytearray()
step = 0
last = start
last_cpu = start
sent_usr2 = False
sent_baseline = False
try:
    while time.monotonic() - start < 600:
        ready, _, _ = select.select([master], [], [], .25)
        if ready:
            try:
                data = os.read(master, 65536)
            except OSError:
                break
            if not data:
                break
            print(f'\nDRIVER output t={time.monotonic()-start:.3f}', flush=True)
            sys.stdout.buffer.write(data)
            sys.stdout.buffer.flush()
            seen.extend(data)
        text = seen.decode(errors='replace')
        now = time.monotonic()
        def event(s):
            print(f'\nDRIVER t={now-start:.3f} {s}', flush=True)
        def key(k):
            os.write(master, k.encode())
            event('key='+repr(k))
        if now-last_cpu >= 2:
            sample = subprocess.run(['ps', '-A', '-o', 'pid=,%cpu=,comm='], capture_output=True, text=True).stdout
            relevant = [line for line in sample.splitlines() if any(word in line.lower() for word in ('bazel', 'dart', 'ibazel'))]
            event('cpu '+ ' | '.join(relevant))
            last_cpu = now
        if mode.startswith('signal') and step == 2 and now-last > 5 and not sent_usr2:
            match = re.search(r'SIGNAL stdin_tty=.* child=(\d+)', text)
            if match:
                os.kill(int(match.group(1)), signal.SIGUSR2)
                event('sent SIGUSR2 to Flutter')
                sent_usr2 = True
        if mode == 'mux-ctrl' and step == 2 and now-last > 5 and not sent_baseline:
            key('r')
            event('idle manual reload baseline')
            sent_baseline = True
        if step == 0 and ('Flutter run key commands.' in text or 'An Observatory debugger and profiler' in text or 'Dart VM Service' in text):
            key('r'); step = 1; last = now
        elif step == 1 and now-last > 8:
            key('R'); step = 2; last = now
        elif step == 2 and mode.endswith('-ctrl') and now-last > 12:
            key('\x03'); step = 8; last = now
        elif step in (2, 3, 4) and now-last > (12 if step == 2 else 25):
            source.write_bytes(original.replace(b'Flutter watch experiment', f'Flutter watch experiment {step}'.encode()))
            event(f'saved valid Dart change {step-1}')
            key('r')
            step += 1
            last = now
        elif step == 5 and now-last > 25:
            source.write_bytes(original + b'\nthis is invalid dart !!!\n'); event('saved invalid Dart'); step = 6; last = now
        elif step == 6 and now-last > 25:
            source.write_bytes(original + b'\n// watcher observation recovered\n'); event('restored valid Dart'); step = 7; last = now
        elif step == 7 and now-last > 25:
            key('\x03' if mode.endswith('-ctrl') else 'q'); step = 8; last = now
        elif step == 8 and now-last > 15:
            event(f'after exit tty_lflag={termios.tcgetattr(slave)[3]}')
            event('q observation finished'); break
        if p.poll() is not None:
            event('watcher exit='+str(p.returncode)); break
    else:
        print('DRIVER timed out', flush=True)
finally:
    source.write_bytes(original)
    if p.poll() is None:
        rows = subprocess.check_output(['ps', '-A', '-o', 'pid=,ppid=,pgid='], text=True).splitlines()
        procs = [tuple(map(int, row.split())) for row in rows if len(row.split()) == 3]
        descendants = {p.pid}
        while True:
            expanded = descendants | {pid for pid, parent, group in procs if parent in descendants}
            if expanded == descendants:
                break
            descendants = expanded
        groups = {group for pid, parent, group in procs if pid in descendants and group != os.getpgrp()}
        for group in groups:
            try:
                os.killpg(group, signal.SIGTERM)
            except (ProcessLookupError, PermissionError):
                pass
        try:
            p.wait(timeout=5)
        except subprocess.TimeoutExpired:
            for group in groups:
                try:
                    os.killpg(group, signal.SIGKILL)
                except (ProcessLookupError, PermissionError):
                    pass
            p.wait(timeout=5)
    print('DRIVER final_tty_lflag', termios.tcgetattr(slave)[3], flush=True)
    os.close(slave)
    os.close(master)
    print('DRIVER final exit', p.returncode, flush=True)
