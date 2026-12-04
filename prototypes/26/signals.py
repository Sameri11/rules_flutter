#!/usr/bin/env python3
"""Disposable watcher pipe plus direct Flutter controlling-terminal variant."""
import os
import select
import signal
import subprocess
import sys
import tempfile
import termios

try:
    terminal_path = os.ttyname(1) if os.environ.get('WATCH_TTY_PATH') else '/dev/tty'
    terminal = os.open(terminal_path, os.O_RDWR | os.O_NOCTTY)
except OSError as error:
    print(f'SIGNAL no controlling terminal: {error}', file=sys.stderr, flush=True)
    sys.exit(2)
original = termios.tcgetattr(terminal)
signal.signal(signal.SIGTTOU, signal.SIG_IGN)
previous_group = os.tcgetpgrp(terminal)
os.tcsetpgrp(terminal, os.getpgrp())
fd, pid_path = tempfile.mkstemp(prefix='watch-pid-', dir=os.path.join(os.environ['BUILD_WORKSPACE_DIRECTORY'], 'build'))
os.close(fd)
os.unlink(pid_path)
child = subprocess.Popen([*sys.argv[1:], '--pid-file', pid_path], stdin=terminal)
print(f'SIGNAL stdin_tty={os.isatty(0)} terminal={os.ttyname(terminal)} child={child.pid}', flush=True)
def forward(signum, frame):
    if child.poll() is None:
        child.send_signal(signum)
signal.signal(signal.SIGINT, forward)
signal.signal(signal.SIGTERM, forward)
pending = bytearray()
queued = False
announced_ready = False
try:
    while child.poll() is None:
        ready, _, _ = select.select([0], [], [], .2)
        is_ready = os.path.exists(pid_path)
        if is_ready and not announced_ready:
            print('SIGNAL pid-file ready', flush=True)
            announced_ready = True
        if is_ready and queued:
            child.send_signal(signal.SIGUSR1)
            print('SIGNAL automatic=SIGUSR1', flush=True)
            queued = False
        if ready:
            data = os.read(0, 65536)
            if not data:
                break
            pending.extend(data)
            while b'\n' in pending:
                line, _, rest = pending.partition(b'\n')
                pending[:] = rest
                print(f'SIGNAL protocol={line.decode(errors="replace")}', flush=True)
                if line == b'IBAZEL_BUILD_COMPLETED SUCCESS':
                    queued = True
finally:
    if child.poll() is None:
        child.terminate()
    child.wait()
    termios.tcsetattr(terminal, termios.TCSADRAIN, original)
    os.tcsetpgrp(terminal, previous_group)
    if os.path.exists(pid_path):
        os.unlink(pid_path)
    os.close(terminal)
print('SIGNAL child_exit', child.returncode, flush=True)
