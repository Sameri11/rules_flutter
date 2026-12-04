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

root = Path(__file__).resolve().parent / 'smooth_copy'
source = root / 'packages/smooth_app/lib/l10n/app_localizations.dart'
original = source.read_bytes()
master, slave = pty.openpty()
command = ['/tmp/bazelw', 'run', '-c', 'fastbuild', '--@rules_flutter_core//flutter:mode=debug', '//packages/smooth_app:run_android', '--', '-d', 'emulator-5554', '-v']
p = subprocess.Popen(command, cwd=root, stdin=slave, stdout=slave, stderr=slave, start_new_session=True, preexec_fn=lambda: fcntl.ioctl(0, termios.TIOCSCTTY, 0))
start = time.monotonic(); seen = b''; step = 0; last = start
try:
    while time.monotonic()-start < 600:
        ready, _, _ = select.select([master], [], [], .25)
        if ready:
            try: data = os.read(master, 65536)
            except OSError: break
            if not data: break
            print(f'\nPROBE t={time.monotonic()-start:.3f}', flush=True); os.write(1, data); seen += data
        now = time.monotonic()
        if step == 0 and b'Flutter run key commands.' in seen:
            source.write_bytes(original + b'\n// watch generated localization change\n')
            print('PROBE saved generated localization source; key=r', flush=True); os.write(master,b'r'); step=1; last=now
        elif step == 1 and now-last > 12:
            print('PROBE key=R', flush=True); os.write(master,b'R'); step=2; last=now
        elif step == 2 and now-last > 20:
            print('PROBE key=q', flush=True); os.write(master,b'q'); step=3; last=now
        elif step == 3 and now-last > 10: break
        if p.poll() is not None: break
finally:
    source.write_bytes(original)
    if p.poll() is None:
        try: os.killpg(p.pid, signal.SIGTERM)
        except (ProcessLookupError, PermissionError): pass
        try: p.wait(timeout=3)
        except subprocess.TimeoutExpired: print('PROBE child did not exit', flush=True)
    print('PROBE exit=',p.poll(),flush=True)
    os.close(master); os.close(slave)
