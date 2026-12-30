"""Give a docs-only copy of the resolved Starlark graph source-file targets."""
import collections
import json
from pathlib import Path
import shutil
import sys

root = Path(__file__).parent
meta = Path(sys.argv[1])
external = Path((meta / 'base.txt').read_text().strip()) / 'external'
out = root / '.native-loads'
out.mkdir(exist_ok=False)
labels = (meta / 'canonical.txt').read_text().splitlines()
packages = collections.defaultdict(list)
entries = {}
for label in labels:
    repo, path = label.removeprefix('@@').split('//')
    pkg, name = path.split(':')
    if repo == 'bazel_tools':
        continue
    dst = out / repo / pkg / name
    dst.parent.mkdir(exist_ok=True, parents=True)
    shutil.copyfile(external / repo / pkg / name, dst)
    packages[repo, pkg].append(name)
    if pkg == 'flutter' and repo.startswith('sameri11_rules_flutter_'):
        entries[repo.removeprefix('sameri11_rules_flutter_').rstrip('+') + '_' + name[:-4]] = label
    if pkg == 'flutter/private' and name == 'android_app.bzl':
        entries['app_delegate'] = label
flags = []
for (repo, pkg), names in packages.items():
    (out / repo / pkg / 'BUILD.bazel').write_text('exports_files(' + json.dumps(names) + ')\n')
for repo in sorted({r for r, _ in packages}):
    original = external / repo
    shadow = out / repo
    (shadow / 'REPO.bazel').touch()
    for path in original.rglob('*'):
        if path.name in ('BUILD', 'BUILD.bazel'):
            (shadow / path.relative_to(original).parent).mkdir(exist_ok=True, parents=True)
            (shadow / path.relative_to(original).parent / 'BUILD.bazel').touch()
        elif path.suffix in ('.bzl', '.scl') or path.name == 'MODULE.bazel':
            target = shadow / path.relative_to(original)
            if not target.exists() and path.is_file():
                target.parent.mkdir(exist_ok=True, parents=True)
                shutil.copyfile(path, target)
    flags.append(f'--override_repository={repo}={shadow}')
fixture = root / 'tests/consumer/api_extract'
fixture.mkdir(exist_ok=True)
body = 'filegroup(name = "closure", srcs = ' + json.dumps(labels, indent=2) + ')\n'
entries['values'] = ':values.bzl'
for name, label in sorted(entries.items()):
    body += f'starlark_doc_extract(name = "{name}", src = "{label}", deps = [":closure"])\n'
(fixture / 'BUILD.bazel').write_text(body)
(out / 'args').write_text('\n'.join(flags + ['//api_extract:' + n + '.textproto' for n in sorted(entries)]) + '\n')
print(len(labels), 'loads;', len(flags), 'repositories;', len(packages), 'packages;', len(entries), 'extractions')
