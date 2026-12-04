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

mode = sys.argv[1]
root = Path(__file__).resolve().parents[2]
workspace = root / 'examples/no_plugins'
source = workspace / 'lib/main.dart'
original = source.read_bytes()
master, slave = pty.openpty()
env = dict(os.environ, WATCH_PROBE='mux' if mode == 'busy' else '')
command = (['/tmp/bazelw', 'run', '//:run_android'] if mode == 'idle' else
           [str(Path.home()/'.cache/platform-composition/bin/ibazel_darwin_arm64'), '-bazel_path', '/tmp/bazelw', 'run', '//:run_android']) + ['--', '-d', 'emulator-5554', '-v']
p = subprocess.Popen(command, cwd=workspace, env=env, stdin=slave, stdout=slave, stderr=slave, start_new_session=True, preexec_fn=lambda: fcntl.ioctl(0, termios.TIOCSCTTY, 0))
start = time.monotonic(); seen = b''; step = 'launch'; count = 0; last = start; cpu = start

def event(text): print(f'\nPROBE t={time.monotonic()-start:.3f} {text}', flush=True)
def key(k): os.write(master, k.encode()); event('key='+repr(k))
try:
    while time.monotonic()-start < 420:
        ready, _, _ = select.select([master], [], [], .2)
        if ready:
            try: data = os.read(master, 65536)
            except OSError: break
            if not data: break
            print(f'\nPROBE output t={time.monotonic()-start:.3f}', flush=True); os.write(1,data); seen += data
        now = time.monotonic()
        if now-cpu > 1:
            rows = subprocess.run(['ps','-A','-o','pid=,%cpu=,comm='],capture_output=True,text=True).stdout
            event('cpu '+ ' | '.join(r for r in rows.splitlines() if any(s in r.lower() for s in ('bazel','dart','ibazel')))); cpu=now
        if step == 'launch' and b'Flutter run key commands.' in seen:
            step='save'; last=now; seen=b''
        elif step == 'save' and now-last > 3:
            count += 1
            source.write_bytes(original.replace(b'Flutter watch experiment', f'Flutter watch experiment sample {count}'.encode()))
            event(f'saved changed library sample={count}'); seen=b''; last=now
            if mode == 'idle': key('r'); step='reload'
            else: step='build-start'
        elif step == 'build-start' and b'IBAZEL_BUILD_STARTED' in seen:
            event('build started, requesting concurrent manual reload'); seen=b''; key('r'); step='build-end'; last=now
        elif step == 'build-end' and b'IBAZEL_BUILD_COMPLETED' in seen:
            event('build completed'); seen=b''; step='settle'; last=now
        elif step == 'reload' and b'Reloaded ' in seen:
            event('idle reload completed'); seen=b''; step='settle'; last=now
        elif step == 'settle' and now-last > (8 if mode == 'busy' else 2):
            if count == 3: key('q'); step='quit'; last=now
            else: step='save'; last=now
        elif step == 'quit' and now-last > 8: break
        if p.poll() is not None: break
finally:
    source.write_bytes(original)
    if p.poll() is None:
        try: os.killpg(p.pid, signal.SIGTERM)
        except (ProcessLookupError, PermissionError): pass
        try: p.wait(timeout=3)
        except subprocess.TimeoutExpired: event('child did not exit after SIGTERM')
    event(f'exit={p.poll()}'); os.close(master); os.close(slave)
