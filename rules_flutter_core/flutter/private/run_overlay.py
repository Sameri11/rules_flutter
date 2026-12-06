import json
import os
from pathlib import Path
import re
import shutil
import sys
import time
from urllib.parse import urljoin

source = Path(sys.argv[1])
overlay = Path(sys.argv[2])
tools = Path(sys.argv[3])
reported_collisions = set()
generated = {Path(rel): tools / path for rel, path in json.loads(sys.argv[4])}
split = {Path()}
for rel in generated:
    if rel.is_absolute() or '..' in rel.parts:
        sys.exit('Invalid generated path: ' + str(rel))
    split.update(rel.parents)


def refresh():
    reported_collisions.intersection_update(rel for rel in generated if (source / rel).exists())
    for rel in sorted(split):
        src, dst = source / rel, overlay / rel
        if not dst.is_dir():
            continue
        names = set()
        if src.is_dir():
            for item in src.iterdir():
                if not rel.parts and item.name in ('.dart_tool', 'build'):
                    continue
                names.add(item.name)
                child = rel / item.name
                dest = dst / item.name
                if child in generated:
                    if child not in reported_collisions:
                        print('Generated file collides with source: ' + str(child), file=sys.stderr, flush=True)
                        reported_collisions.add(child)
                elif child not in split and not dest.exists() and not dest.is_symlink():
                    dest.symlink_to(item, target_is_directory=item.is_dir())
        for item in dst.iterdir():
            if item.name not in names and item.is_symlink() and item.readlink() == src / item.name:
                item.unlink()


if len(sys.argv) > 5:
    parent = int(sys.argv[5])
    while os.getppid() == parent:
        refresh()
        time.sleep(0.5)
    sys.exit(0)

for rel in generated:
    if (source / rel).exists() or (source / rel).is_symlink():
        sys.exit('Generated file collides with source: ' + str(rel))

overlay.mkdir(parents=True, exist_ok=True)
for item in overlay.iterdir():
    if item.name in ('.dart_tool', 'build') and item.is_dir() and not item.is_symlink():
        continue
    if item.is_dir() and not item.is_symlink():
        shutil.rmtree(item)
    else:
        item.unlink()


def populate(src, dst, prefix):
    for item in src.iterdir():
        rel = prefix / item.name
        if not prefix.parts and item.name in ('.dart_tool', 'build'):
            continue
        if rel in split:
            if item.is_dir():
                (dst / item.name).mkdir()
                populate(item, dst / item.name, rel)
        elif rel not in generated:
            (dst / item.name).symlink_to(item, target_is_directory=item.is_dir())


populate(source, overlay, Path())
for rel, target in generated.items():
    dest = overlay / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.symlink_to(target)

workspace = Path(os.environ['BUILD_WORKSPACE_DIRECTORY']).resolve()
config = None
for directory in (source, *source.parents):
    candidate = directory / '.dart_tool/package_config.json'
    if candidate.is_file():
        config = candidate
        break
    if directory == workspace:
        break
if config is None:
    sys.exit('Missing package configuration; run pub get')
name = re.search(r'(?m)^name:\s*[\'\"]?([^\s\'\"#]+)', (source / 'pubspec.yaml').read_text()).group(1)
data = json.loads(config.read_text())
for package in data['packages']:
    if package['name'] == name:
        package['rootUri'] = overlay.as_uri() + '/'
    elif package['name'] == 'sky_engine':
        package['rootUri'] = (Path(os.environ['FLUTTER_ROOT']) / 'bin/cache/pkg/sky_engine').as_uri() + '/'
    else:
        package['rootUri'] = urljoin(config.as_uri(), package['rootUri'])
tool = overlay / '.dart_tool'
tool.mkdir(exist_ok=True)
(tool / 'package_config.json').write_text(json.dumps(data, indent=2))
shutil.copyfile(config.parent / 'package_graph.json', tool / 'package_graph.json')
