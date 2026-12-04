#!/usr/bin/env python3
import os, pty, select, signal, subprocess, sys, termios, time
from pathlib import Path
root = Path(__file__).resolve().parents[2]
dart = root / 'examples/no_plugins/bazel-bin/run_android.sh.runfiles/_main/flutter_run/dart'
helper = root / 'prototypes/26/ffi_tty.dart'
pid, master = pty.fork()
if pid == 0:
    path = os.ttyname(1)
    old = os.tcgetpgrp(1)
    child = os.fork()
    if child == 0:
        os.setpgid(0, 0)
        def sigint(sig, frame):
            print('FFI child SIGINT', flush=True)
            raise KeyboardInterrupt
        signal.signal(signal.SIGINT, sigint)
        captured = subprocess.check_output([str(dart), str(helper), 'handoff', path], text=True).strip()
        print(f'FFI handoff old={captured} pgid={os.getpgrp()} foreground={os.tcgetpgrp(1)}', flush=True)
        attrs = termios.tcgetattr(0)
        changed = termios.tcgetattr(0); changed[3] &= ~termios.ICANON; termios.tcsetattr(0, termios.TCSANOW, changed)
        try:
            print('FFI key='+repr(os.read(0, 1)), flush=True)
            os.read(0, 1)
        except KeyboardInterrupt: pass
        finally:
            termios.tcsetattr(0, termios.TCSANOW, attrs)
            subprocess.check_call([str(dart), str(helper), 'restore', path, captured])
            print('FFI child restored', flush=True)
        os._exit(0)
    os.waitpid(child, 0)
    print(f'FFI parent foreground={os.tcgetpgrp(1)} expected={old}', flush=True)
    os._exit(0)
buffer = b''
step = 0
end = time.monotonic() + 30
while time.monotonic() < end:
    ready, _, _ = select.select([master], [], [], 1)
    if not ready: continue
    try: chunk = os.read(master, 4096)
    except OSError: break
    if not chunk: break
    sys.stdout.buffer.write(chunk); sys.stdout.buffer.flush(); buffer += chunk
    if step == 0 and b'FFI handoff' in buffer:
        os.write(master, b'x'); step = 1
    if step == 1 and b'FFI key=' in buffer:
        os.write(master, b'\x03'); step = 2
_, status = os.waitpid(pid, 0)
print('FFI driver exit', os.waitstatus_to_exitcode(status))
if step != 2 or b'FFI parent foreground=' not in buffer: sys.exit(1)
