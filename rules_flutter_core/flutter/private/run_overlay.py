import json
import os
from pathlib import Path
import shutil
import sys
import time
from urllib.parse import urljoin

start = time.monotonic()
source = Path.cwd()
workspace = Path(os.environ['BUILD_WORKSPACE_DIRECTORY'])
name, generated = json.loads(sys.argv[1])
overlay = source / '.dart_tool/rules_flutter/run' / name
config = next((p / '.dart_tool/package_config.json' for p in (source, *source.parents) if (p / '.dart_tool/package_config.json').is_file()), None)
if config is None:
    sys.exit('Missing package configuration; run pub get')
app = next(line.split(':', 1)[1].strip().strip('"\'') for line in (source / 'pubspec.yaml').read_text().splitlines() if line.startswith('name:'))
outputs = {}
for rel, path in generated:
    rel = Path(rel)
    if rel.is_absolute() or '..' in rel.parts:
        sys.exit('Invalid generated path: ' + str(rel))
    if (source / rel).exists():
        sys.exit('Generated file collides with source: ' + str(rel))
    outputs[rel] = workspace / path
if len(sys.argv) > 2 and sys.argv[2] == '--watch':
    parent = int(sys.argv[3])
    split = {Path()}
    for rel in outputs:
        split.update(rel.parents)
    while os.getppid() == parent:
        for rel in sorted(split):
            src, dst = source / rel, overlay / rel
            if not dst.is_dir():
                continue
            names = set()
            if src.is_dir():
                for item in src.iterdir():
                    if rel == Path() and item.name == '.dart_tool':
                        continue
                    names.add(item.name)
                    child = rel / item.name
                    dest = dst / item.name
                    if child in split or child in outputs or dest.exists() or dest.is_symlink():
                        continue
                    dest.symlink_to(item, target_is_directory=item.is_dir())
            for item in dst.iterdir():
                if item.name not in names and item.is_symlink() and item.readlink() == src / item.name:
                    item.unlink()
        time.sleep(0.5)
    sys.exit(0)
if overlay.exists():
    shutil.rmtree(overlay)
overlay.mkdir(parents=True)

def populate(src, dst, prefix):
    for item in src.iterdir():
        rel = prefix / item.name
        if not prefix.parts and item.name == '.dart_tool':
            continue
        if any(p == rel or rel in p.parents for p in outputs):
            if item.is_dir():
                (dst / item.name).mkdir()
                populate(item, dst / item.name, rel)
        else:
            (dst / item.name).symlink_to(item, target_is_directory=item.is_dir())

populate(source, overlay, Path())
for rel, target in outputs.items():
    dest = overlay / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.symlink_to(target)
tool = overlay / '.dart_tool'
tool.mkdir()
data = json.loads(config.read_text())
for package in data['packages']:
    package['rootUri'] = overlay.as_uri() + '/' if package['name'] == app else urljoin(config.as_uri(), package['rootUri'])
    if package['name'] == 'sky_engine':
        package['rootUri'] = (Path(os.environ['FLUTTER_ROOT']) / 'bin/cache/pkg/sky_engine').as_uri() + '/'
(tool / 'package_config.json').write_text(json.dumps(data, indent=2))
graph = config.parent / 'package_graph.json'
shutil.copyfile(graph, tool / 'package_graph.json')
print('Overlay construction: %.6fs' % (time.monotonic() - start), file=sys.stderr)
