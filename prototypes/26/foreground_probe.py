#!/usr/bin/env python3
import fcntl, os, pty, select, signal, subprocess, sys, termios, time
from pathlib import Path
root = Path(__file__).resolve().parents[2] / 'examples/no_plugins'
cmd = [str(Path.home()/'.cache/platform-composition/bin/ibazel_darwin_arm64'), '-bazel_path', '/tmp/bazelw', 'run', '//:run_android', '--', '-d', 'emulator-5554']
for trial in (os.environ.get('WATCH_TRIAL'),) if os.environ.get('WATCH_TRIAL') else ('quit', 'interrupt'):
    master, slave = pty.openpty()
    initial = termios.tcgetattr(slave)
    p = subprocess.Popen(cmd, cwd=root, stdin=slave, stdout=slave, stderr=slave, env=dict(os.environ, WATCH_FOREGROUND='1'), start_new_session=True, preexec_fn=lambda: fcntl.ioctl(0, termios.TIOCSCTTY, 0))
    buf = bytearray()
    def event(s): print(f'PROBE {trial}: {s}', flush=True)
    def sample():
        lines = subprocess.check_output(['ps', '-A', '-o', 'pid=,ppid=,pgid=,tpgid=,stat=,comm='], text=True)
        rows = [x for x in lines.splitlines() if x.split() and (int(x.split()[0]) == p.pid or int(x.split()[1]) == p.pid)]
        event('\n'.join(rows))
    def until(needle, timeout=180):
        start = len(buf); end = time.monotonic() + timeout
        while time.monotonic() < end:
            ready, _, _ = select.select([master], [], [], .25)
            if ready:
                try: chunk = os.read(master, 65536)
                except OSError: break
                if not chunk: break
                buf.extend(chunk)
                if needle in buf[start:]: event('saw '+repr(needle)); return
            if p.poll() is not None: break
        raise RuntimeError('missing '+repr(needle))
    def key(k): os.write(master,k); event('sent '+repr(k))
    def drain(seconds):
        end = time.monotonic() + seconds
        start = len(buf)
        while time.monotonic() < end and p.poll() is None:
            ready, _, _ = select.select([master], [], [], .25)
            if ready:
                try: buf.extend(os.read(master, 65536))
                except OSError: break
        event('output='+bytes(buf[start:])[-1200:].decode(errors='replace'))
        event('watcher status='+str(p.poll()))
    try:
        until(b'Flutter run key commands.', 180); time.sleep(4); sample()
        if trial == 'quit':
            key(b'r'); until(b'Performing hot reload', 45); time.sleep(5)
            key(b'R'); until(b'Performing hot restart', 45); time.sleep(5)
            key(b'q'); until(b'Application finished.', 45); time.sleep(3); sample()
            event('watcher alive after q='+str(p.poll() is None))
            for i in range(3):
                if p.poll() is not None: break
                key(b'\x03'); drain(5); sample()
            event('exit after q='+str(p.poll()))
        else:
            key(b'\x03'); drain(10); sample()
            event('watcher alive after foreground Ctrl-C='+str(p.poll() is None))
            key(b'\x03'); drain(5); sample()
            event('exit after subsequent Ctrl-C='+str(p.poll()))
    finally:
        if p.poll() is None:
            rows = subprocess.check_output(['ps', '-A', '-o', 'pid=,ppid=,pgid='], text=True)
            groups = {int(r.split()[2]) for r in rows.splitlines() if len(r.split()) == 3 and int(r.split()[1]) == p.pid and int(r.split()[2]) > 1}
            for group in groups:
                try: os.killpg(group, signal.SIGKILL)
                except (ProcessLookupError, PermissionError): pass
            p.kill(); p.wait(timeout=10)
        try: event('terminal restored='+str(termios.tcgetattr(slave)==initial))
        except termios.error as e: event('terminal flags unavailable='+str(e))
        os.close(master); os.close(slave)
