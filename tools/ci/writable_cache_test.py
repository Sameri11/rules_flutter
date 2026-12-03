#!/usr/bin/env python3
"""Check both explicit writable-cache opt-outs against a provisioned SDK."""
import json
import os
from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parents[2]
core = root / 'rules_flutter_core'
with tempfile.TemporaryDirectory() as directory:
    work = Path(directory)
    (work / '.bazelversion').write_text((core / '.bazelversion').read_text())
    (work / 'BUILD.bazel').write_text('')
    module = '''module(name = "cache_bypass_check")
bazel_dep(name = "sameri11_rules_flutter_core", version = "0.1.0", repo_name = "rules_flutter_core")
local_path_override(module_name = "sameri11_rules_flutter_core", path = %s)
flutter = use_extension("@rules_flutter_core//flutter:extensions.bzl", "flutter")
flutter.sdk(version = "3.50.1"%s)
'''
    bazel = os.environ.get('BAZEL', 'bazel')
    try:
        for attribute, repo_env in [(False, True), (True, False)]:
            (work / 'MODULE.bazel').write_text(module % (json.dumps(str(core)), ', unsafe_writable_cache = True' if attribute else ''))
            command = [bazel, 'run', '--lockfile_mode=update']
            if repo_env:
                command.append('--repo_env=RULES_FLUTTER_UNSAFE_WRITABLE_CACHE=1')
            command += ['@rules_flutter_core//flutter', '--', '--version', '--machine']
            for _ in range(2):
                result = subprocess.run(command, cwd=work, text=True, capture_output=True, check=True)
                if 'WARNING: Flutter SDK cache is writable' not in result.stderr:
                    raise RuntimeError('missing writable cache warning: ' + result.stderr)
                sdk = Path(json.loads(result.stdout[result.stdout.find('{'):])['flutterRoot'])
                print('attribute=%s repo_env=%s sdk=%s' % (attribute, repo_env, sdk), flush=True)
                if not os.access(sdk / 'bin/cache', os.W_OK):
                    raise RuntimeError('cache is not writable: ' + str(sdk))
    finally:
        subprocess.run([bazel, 'shutdown'], cwd=work, check=True)
