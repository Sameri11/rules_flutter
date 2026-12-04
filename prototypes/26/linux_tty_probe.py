#!/usr/bin/env python3
import os, signal, sys, termios, tty

def report(text): print(text, flush=True)
fd = os.open('/dev/tty', os.O_RDWR)
original_flags = termios.tcgetattr(fd)
parent_group = os.tcgetpgrp(fd)
report(f'parent pid={os.getpid()} pgid={os.getpgrp()} foreground={parent_group} stdout_tty={os.isatty(1)}')
for handoff in (False, True):
    child = os.fork()
    if child == 0:
        os.setpgid(0, 0)
        signal.signal(signal.SIGTTOU, signal.SIG_IGN)
        def interrupt(_sig, _frame):
            report('child received SIGINT')
            raise KeyboardInterrupt
        signal.signal(signal.SIGINT, interrupt)
        if handoff:
            os.tcsetpgrp(fd, os.getpgrp())
            tty.setcbreak(fd)
        report(f'child handoff={handoff} pid={os.getpid()} pgid={os.getpgrp()} foreground={os.tcgetpgrp(fd)}')
        try:
            while True:
                key = os.read(fd, 1)
                if not key: break
                report('child key=' + repr(key))
        except KeyboardInterrupt:
            pass
        finally:
            if handoff:
                termios.tcsetattr(fd, termios.TCSANOW, original_flags)
                os.tcsetpgrp(fd, parent_group)
                report('child restored foreground and flags')
        os._exit(0)
    os.setpgid(child, child)
    if not handoff:
        _, status = os.waitpid(child, os.WUNTRACED)
        report(f'background stopped={os.WIFSTOPPED(status)} signal={os.WSTOPSIG(status) if os.WIFSTOPPED(status) else None} SIGTTIN={signal.SIGTTIN}')
        os.kill(child, signal.SIGKILL)
        os.waitpid(child, 0)
    else:
        _, status = os.waitpid(child, 0)
        report(f'parent survived child exit={os.waitstatus_to_exitcode(status)} foreground={os.tcgetpgrp(fd)} flags_restored={termios.tcgetattr(fd) == original_flags}')
os.close(fd)
