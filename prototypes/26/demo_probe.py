#!/usr/bin/env python3
"""Exercise a real demo run and the watcher after its child exits."""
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
workspace = Path(__file__).resolve().parents[2] / 'examples/demo_app'
build_file = workspace / 'BUILD.bazel'
original_build = build_file.read_bytes()
source = workspace / 'lib/main.dart'
original = source.read_bytes()
args = ['//:run_android', '--', '-d', 'emulator-5554', '-v']
command = (['/tmp/bazelw', 'run'] if mode not in ('watch', 'watch-sigint') else [str(Path.home()/'.cache/platform-composition/bin/ibazel_darwin_arm64'), '-bazel_path', '/tmp/bazelw', 'run']) + args
env = dict(os.environ, WATCH_PROBE='mux' if mode in ('watch', 'watch-sigint') else '')
master, slave = pty.openpty()
p = subprocess.Popen(command, cwd=workspace, env=env, stdin=slave, stdout=slave, stderr=slave, start_new_session=True, preexec_fn=lambda: fcntl.ioctl(0, termios.TIOCSCTTY, 0))
start = time.monotonic(); seen = b''; stage = 0; last = start; launches = 0
children = set()
print('PROBE command=', command, 'pid=', p.pid, flush=True)
def event(s): print(f'\nPROBE t={time.monotonic()-start:.3f} {s}', flush=True)
def key(k): os.write(master, k.encode()); event('key='+repr(k))
try:
    while time.monotonic()-start < 360:
        ready, _, _ = select.select([master], [], [], .2)
        if ready:
            try: data = os.read(master, 65536)
            except OSError: break
            if not data: break
            print(f'\nPROBE output t={time.monotonic()-start:.3f}', flush=True); os.write(1, data); seen += data
        now = time.monotonic()
        if stage == 0 and b'Flutter run key commands.' in seen:
            event('Flutter ready'); seen = b''; last = now
            if mode == 'generated':
                build_file.write_bytes(original_build.replace(b"'generated';", b"'generated-r3';"))
                event('changed genrule output; rebuilding')
                result = subprocess.run(['/tmp/bazelw', 'build'] + args[:-4], cwd=workspace, env=env)
                event('generated rebuild exit='+str(result.returncode))
                key('r'); stage = 1
            elif mode == 'control': key('r'); stage = 1
            elif mode == 'watch-sigint': stage = 4
            else: key('q'); stage = 3
        elif stage == 1 and b'Reloaded ' in seen:
            event('reload completed'); seen=b''; key('R'); stage=2; last=now
        elif stage == 2 and b'Restarted application' in seen:
            event('restart completed'); key('q'); stage=6; last=now
        elif stage == 3 and b'MUX child_exit' in seen:
            event('first child exited'); source.write_bytes(original+b'\n// watcher after child exit\n'); event('saved watched source'); seen=b''; stage=4; last=now
        elif stage == 4 and (mode == 'watch-sigint' or b'Flutter run key commands.' in seen):
            event('second child ready after edit'); rows=subprocess.run(['ps','-A','-o','pid=,ppid=,pgid=,stat=,command='],capture_output=True,text=True).stdout
            processes = [r.split(None, 4) for r in rows.splitlines()]
            children = {p.pid}
            while True:
                expanded = children | {int(row[0]) for row in processes if len(row) == 5 and int(row[1]) in children}
                if expanded == children: break
                children = expanded
            for row in processes:
                if len(row) == 5 and int(row[0]) in children: event('process '+' '.join(row))
            os.kill(p.pid, signal.SIGINT); event('sent SIGINT to ibazel'); stage=5; last=now
        elif stage == 4 and now-last > 60:
            event('no second Flutter launch within 60s'); os.kill(p.pid,signal.SIGINT); stage=5; last=now
        elif stage == 1 and now-last > 45:
            event('reload did not complete; attempting restart'); seen=b''; key('R'); stage=2; last=now
        elif stage == 2 and now-last > 45:
            event('restart did not complete; quitting'); key('q'); stage=6; last=now
        elif stage in (5,6) and now-last > 12: break
        if p.poll() is not None: event('process exited='+str(p.returncode)); break
finally:
    source.write_bytes(original)
    build_file.write_bytes(original_build)
    if p.poll() is None:
        try: os.killpg(p.pid, signal.SIGTERM)
        except (ProcessLookupError, PermissionError): pass
        try: p.wait(timeout=3)
        except subprocess.TimeoutExpired: event('parent still alive after SIGTERM')
    event('final parent status='+str(p.poll()))
    if children:
        rows = subprocess.run(['ps','-A','-o','pid=,ppid=,pgid=,stat=,command='],capture_output=True,text=True).stdout
        for row in rows.splitlines():
            fields = row.split(None, 1)
            if fields and int(fields[0]) in children: event('surviving process '+row)
    os.close(master); os.close(slave)
