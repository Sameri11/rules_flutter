#!/usr/bin/env python3
import fcntl
import os
import pty
import select
import signal
import subprocess
import termios
import time
from pathlib import Path

root = Path(__file__).resolve().parents[2]
workspace = root / 'examples/no_plugins'
source = workspace / 'lib/main.dart'
manifest = workspace / 'pubspec.yaml'
asset = workspace / 'assets/watch.txt'
added = workspace / 'assets/added.txt'
paths = (source, manifest, asset)
original = {p: p.read_bytes() for p in paths}
master, slave = pty.openpty()
def setup():
    fcntl.ioctl(0, termios.TIOCSCTTY, 0)
p = subprocess.Popen(['/tmp/bazelw', 'run', '//:run_android', '--', '-d', 'emulator-5554', '-v'], cwd=workspace, stdin=slave, stdout=slave, stderr=slave, start_new_session=True, preexec_fn=setup)
start = time.monotonic()
seen = b''
step = 0
last = start
def event(msg):
    print(f'\nPROBE t={time.monotonic()-start:.3f} {msg}', flush=True)
def key(value):
    os.write(master, value.encode())
    event('key='+repr(value))
try:
    while time.monotonic() - start < 360:
        ready, _, _ = select.select([master], [], [], .2)
        if ready:
            try: data = os.read(master, 65536)
            except OSError: break
            if not data: break
            print(f'\nPROBE output t={time.monotonic()-start:.3f}', flush=True)
            os.write(1, data)
            seen += data
        now = time.monotonic()
        if step == 0 and b'Flutter run key commands.' in seen:
            asset.write_text('watch asset edited during run\n')
            event('saved existing asset'); key('r'); step=1; last=now
        elif step == 1 and now-last > 8:
            key('R'); step=2; last=now
        elif step == 2 and now-last > 12:
            added.write_text('newly declared asset\n')
            manifest.write_bytes(original[manifest] + b'    - assets/added.txt\n')
            source.write_bytes(original[source].replace(b'  runApp(const MyApp());', b"  rootBundle.loadString('assets/added.txt').then((value) => debugPrint('WATCH_ADDED=$value')).catchError((error) { debugPrint('WATCH_ADDED_ERROR=$error'); return ''; });\n  runApp(const MyApp());"))
            event('saved added asset, pubspec and Dart probe'); key('r'); step=3; last=now
        elif step == 3 and now-last > 8:
            key('R'); step=4; last=now
        elif step == 4 and now-last > 12:
            key('q'); step=5; last=now
        elif step == 5 and now-last > 8:
            break
        if p.poll() is not None: break
finally:
    for path, data in original.items(): path.write_bytes(data)
    added.unlink(missing_ok=True)
    if p.poll() is None:
        try: os.killpg(p.pid, signal.SIGTERM)
        except (ProcessLookupError, PermissionError): pass
        try: p.wait(timeout=3)
        except subprocess.TimeoutExpired: print('PROBE child did not exit after SIGTERM', flush=True)
    print('PROBE exit', p.poll(), flush=True)
    os.close(master); os.close(slave)
