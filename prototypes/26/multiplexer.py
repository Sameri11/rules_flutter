#!/usr/bin/env python3
"""Disposable PTY and controlling-terminal stdin experiment."""
import os
import pty
import select
import signal
import subprocess
import sys
import termios
import tty

terminal = os.open('/dev/tty', os.O_RDWR | os.O_NOCTTY)
original = termios.tcgetattr(terminal)
signal.signal(signal.SIGTTOU, signal.SIG_IGN)
previous_group = os.tcgetpgrp(terminal)
os.tcsetpgrp(terminal, os.getpgrp())
tty.setraw(terminal)
master, slave = pty.openpty()
child = subprocess.Popen(sys.argv[1:], stdin=slave, stdout=slave, stderr=slave, close_fds=True)
os.close(slave)
print(f'MUX stdin_tty={os.isatty(0)} terminal={os.ttyname(terminal)} flutter_pty=true', flush=True)
pending = bytearray()
try:
    while child.poll() is None:
        ready, _, _ = select.select([0, terminal, master], [], [], .2)
        if master in ready:
            try:
                data = os.read(master, 65536)
            except OSError:
                break
            if not data:
                break
            os.write(1, data)
        if terminal in ready:
            data = os.read(terminal, 65536)
            if data == b'\x03':
                child.send_signal(signal.SIGINT)
                print('MUX key=Ctrl-C signal=SIGINT', flush=True)
            elif data:
                os.write(master, data)
                print(f'MUX key={data!r}', flush=True)
        if 0 in ready:
            data = os.read(0, 65536)
            if not data:
                break
            pending.extend(data)
            while b'\n' in pending:
                line, _, remainder = pending.partition(b'\n')
                pending[:] = remainder
                print(f'MUX protocol={line.decode(errors="replace")}', flush=True)
                if line == b'IBAZEL_BUILD_COMPLETED SUCCESS' and os.environ.get('WATCH_PROBE_AUTO', '1') != '0':
                    os.write(master, b'r')
                    print('MUX automatic=r', flush=True)
finally:
    os.close(master)
    if child.poll() is None:
        child.terminate()
    child.wait()
    termios.tcsetattr(terminal, termios.TCSADRAIN, original)
    os.tcsetpgrp(terminal, previous_group)
    os.close(terminal)
print('MUX child_exit', child.returncode, flush=True)
