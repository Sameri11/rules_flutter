import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile

manifest_path, marker, dart, snapshot, packages, artifact, *args = sys.argv[1:]
manifest = json.loads(Path(manifest_path).read_text())
sdk_marker = Path(marker).resolve()
sdk = sdk_marker.parent.parent.parent
stat = sdk_marker.stat()
identity = hashlib.sha256((str(sdk) + str(stat.st_ino) + str(stat.st_mtime_ns) + sdk_marker.read_text() + json.dumps(manifest, sort_keys=True)).encode()).hexdigest()
base = Path(os.environ.get('XDG_CACHE_HOME', Path.home() / '.cache')) / 'flutter-bazel-run'
base.mkdir(parents=True, exist_ok=True)
farm = base / identity

def link_children(src, dst, real):
    dst.mkdir(parents=True, exist_ok=True)
    for entry in src.iterdir():
        if entry.name in real:
            continue
        (dst / entry.name).symlink_to(entry, target_is_directory=entry.is_dir())

with (base / (identity + '.lock')).open('w') as lock:
    fcntl.flock(lock, fcntl.LOCK_EX)
    if not farm.exists():
        temp = Path(tempfile.mkdtemp(prefix=identity + '.', dir=base))
        try:
            link_children(sdk, temp, {'bin', 'packages'})
            link_children(sdk / 'bin', temp / 'bin', {'cache'})
            link_children(sdk / 'bin/cache', temp / 'bin/cache', {'artifacts'} | set(manifest['cache_stamps']))
            link_children(sdk / 'bin/cache/artifacts', temp / 'bin/cache/artifacts', {'engine'})
            link_children(sdk / 'bin/cache/artifacts/engine', temp / 'bin/cache/artifacts/engine', set())
            link_children(sdk / 'packages', temp / 'packages', {'flutter_tools'})
            source = sdk / 'packages/flutter_tools'
            dest = temp / 'packages/flutter_tools'
            for current, dirs, files in os.walk(source, followlinks=True):
                dirs[:] = [d for d in dirs if d != '.dart_tool']
                out = dest / Path(current).relative_to(source)
                out.mkdir(parents=True, exist_ok=True)
                for name in files:
                    if name != 'pubspec.lock':
                        (out / name).symlink_to(Path(current) / name)
            for path in manifest['cache_dirs']:
                (temp / 'bin/cache' / path).mkdir(parents=True, exist_ok=True)
            for path, source_path in manifest['cache_stamps'].items():
                target = temp / 'bin/cache' / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes((temp / 'bin/cache' / source_path).read_bytes())
            temp.rename(farm)
        finally:
            if temp.exists():
                shutil.rmtree(temp)
env = os.environ.copy()
env['FLUTTER_ROOT'] = str(farm)
env['FLUTTER_ALREADY_LOCKED'] = 'true'
os.chdir(Path(env['BUILD_WORKSPACE_DIRECTORY']) / manifest['source_dir'])
os.execve(dart, [dart, '--packages=' + packages, snapshot, '--no-version-check', 'run', '--no-pub', '--use-application-binary=' + str(Path(artifact) / manifest['artifact']), *args], env)
