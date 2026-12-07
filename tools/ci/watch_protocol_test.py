#!/usr/bin/env python3
"""Exercise the run launcher's ibazel protocol without a device."""

import os
import select
import shutil
import signal
import subprocess
import tempfile
import time
from pathlib import Path

NATIVE = 'native change built: stop the watcher (Ctrl-C) and run it again to reinstall'
RESTART = 'configuration changed: stop the watcher (Ctrl-C) and run it again to restart'
GENERATED = 'generated Dart rebuilt: press r to reload'


def run_case(target, missing=False):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        launcher = root / 'execroot/_main/launcher.sh'
        launcher.parent.mkdir(parents=True)
        shutil.copyfile(Path('bazel-bin/mixed_platform') / (target + '.sh'), launcher)
        launcher.chmod(0o755)
        tools = root / 'runfiles/_main/flutter_run'
        tools.mkdir(parents=True)
        (root / 'sdk-one').write_text('{}')
        (root / 'sdk-two').write_text('{}')
        (tools / 'sdk_version.json').symlink_to(root / 'sdk-one')
        (tools / 'reinstall_fingerprint').write_text('initial')
        (tools / 'generated').mkdir()
        (tools / 'generated/0').write_text('generated')
        shutil.copyfile('../../rules_flutter_core/flutter/private/run_overlay.py', tools / 'run_overlay.py')
        (tools / 'pubspec.yaml').symlink_to(Path.cwd() / 'mixed_platform/pubspec.yaml')
        dart = tools / 'dart'
        dart.write_text('#!/bin/sh\nif [ /dev/null -ef /dev/stdin ]; then echo STDIN_NULL; else echo STDIN_WRONG; fi\nif [ -e /dev/fd/3 ]; then echo FD3_OPEN; fi\nwhile :; do sleep 1; done\n')
        dart.chmod(0o755)
        env = dict(os.environ, IBAZEL_NOTIFY_CHANGES='y', RUNFILES_DIR=str(root / 'runfiles'), BUILD_WORKSPACE_DIRECTORY=os.getcwd())
        process = subprocess.Popen([str(launcher)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env, start_new_session=True)
        output = bytearray()

        def read_for(seconds):
            end = time.monotonic() + seconds
            while time.monotonic() < end:
                ready, _, _ = select.select([process.stdout], [], [], max(0, end - time.monotonic()))
                if not ready:
                    break
                chunk = os.read(process.stdout.fileno(), 65536)
                if not chunk:
                    break
                output.extend(chunk)

        def event(status, expected):
            output.clear()
            process.stdin.write(('IBAZEL_BUILD_COMPLETED ' + status + '\n').encode())
            process.stdin.flush()
            read_for(2)
            actual = output.decode().strip().splitlines()
            if actual != expected:
                raise AssertionError(f'{status}: expected {expected!r}, got {actual!r}')

        try:
            read_for(1)
            lines = [line for line in output.decode().strip().splitlines() if not line.startswith('Flutter run overlay:')]
            if lines != ['STDIN_NULL']:
                raise AssertionError(f'Unexpected Flutter startup output: {output!r}')
            event('SUCCESS', [RESTART] if missing else [])
            (tools / 'reinstall_fingerprint').write_text('changed')
            event('FAILURE', [])
            event('SUCCESS', [RESTART] if missing else [NATIVE])
            event('SUCCESS', [RESTART] if missing else [])
            (tools / 'generated/0').write_text('generated changed')
            event('SUCCESS', [RESTART] if missing else [GENERATED])
            (root / 'sdk-one').write_text('{"version": "changed"}')
            event('SUCCESS', [RESTART])
            (tools / 'sdk_version.json').unlink()
            (tools / 'sdk_version.json').symlink_to(root / 'sdk-two')
            event('SUCCESS', [RESTART])
            with launcher.open('a') as f:
                f.write('\n# changed session\n')
            event('SUCCESS', [RESTART])
        finally:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait()


def main():
    run_case('fake_run')
    run_case('fake_unknown_run', missing=True)
    print('watch protocol: PASS')


if __name__ == '__main__':
    main()
