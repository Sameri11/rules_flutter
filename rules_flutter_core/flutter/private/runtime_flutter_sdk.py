#!/usr/bin/env python3
"""Construct a reusable runtime SDK with a tools package configuration."""

import hashlib
import json
import os
import pathlib
import shutil
import sys
import tempfile

sdk = pathlib.Path(sys.argv[1]).resolve()
layout_path = pathlib.Path(sys.argv[2]).resolve()
config_path = pathlib.Path(sys.argv[3]).resolve()
identity = hashlib.sha256((str(sdk) + (sdk / 'bin/cache/flutter.version.json').read_text() + config_path.read_text()).encode()).hexdigest()
parent = sdk.parent.parent / 'runtime-flutter-sdk'
root = parent / identity
if not root.exists():
    parent.mkdir(parents=True, exist_ok=True)
    temp = pathlib.Path(tempfile.mkdtemp(dir=parent, prefix='.assembling-'))
    try:
        for entry in json.loads(layout_path.read_text()):
            dst = temp / entry['destination']
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.symlink_to(sdk / 'pieces' / entry['source'])
        version = temp / 'bin/cache/flutter.version.json'
        version.symlink_to(sdk / 'bin/cache/flutter.version.json')
        config = json.loads(config_path.read_text())
        for package in config['packages']:
            package['rootUri'] = (config_path.parent / package['rootUri']).resolve().as_uri()
        target = temp / 'packages/flutter_tools/.dart_tool/package_config.json'
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(config, separators=(',', ':')))
        try:
            temp.rename(root)
        except FileExistsError:
            pass
    finally:
        if temp.exists():
            shutil.rmtree(temp)
print(root)
