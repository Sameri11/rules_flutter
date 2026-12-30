"""Render from the raw Bazel ModuleInfo decoded by native_compare.py."""
import json
from pathlib import Path
import sys

modules = json.loads(Path(sys.argv[1]).read_text())


def lookup(rows, key, value):
    result, = [row for row in rows if row[key] == value]
    return result


def row(name, default, description):
    text = ' '.join(description.split()).replace('|', r'\|')
    print(f'| `{name}` | {default} | {text} |')


def heading(mod, name):
    print(f'## {name}\n\n```starlark\nload("{mod["file"]}", "{name}")\n```\n')


core = modules['core_defs']
android = modules['android_defs']
app = lookup(android['func_info'], 'function_name', 'flutter_android_app')
assert [p['name'] for p in app['parameter']] == ['name','kwargs']
heading(android,'flutter_android_app')
print(app['doc_string'])
print('\nPass `core` and `plugins` together (use `None` for no plugins), or pass `inputs` and omit both. In either case, set `manifest_values["applicationId"]`.\n')
print('| Argument | Default | Meaning |\n| --- | --- | --- |')
overrides = {'plugins': ('struct(sentinel = "plugins")', 'conditional'), 'debug_manifest': ('struct(sentinel = "debug_manifest")','auto-detect'), 'manifest_values': ('{}','required'), 'resource_files':('None','glob')}
inner = lookup(modules['app_delegate']['func_info'], 'function_name', 'flutter_android_app')
for p in inner['parameter']:
    name = p['name']
    if name == 'debug_platforms':
        continue
    if name in overrides:
        expect, default = overrides.pop(name)
        assert p['default_value'] == expect
    elif name == 'kwargs':
        name, default = '**kwargs', ''
    elif p.get('mandatory'):
        default = 'required'
    else:
        default = '`' + p['default_value'] + '`'
    row(name,default,p['doc_string'])
assert not overrides
print()
heading(core, 'flutter_run')
run_rule = lookup(core['rule_info'], 'rule_name', 'flutter_run_rule')
app_attr = lookup(run_rule['attribute'], 'name', 'app')
assert app_attr['mandatory'] and app_attr['type'] == 'LABEL'
provider, = app_attr['provider_name_group'][0]['provider_name']
print(f'**Experimental.** Pass `app`, a label providing `{provider}` with both the app artifact and `run_sources` from its core. Run `bazel run @rules_flutter_core//flutter -- pub get` first.')
print('\n## flutter.sdk\n')
ext = modules['core_extensions']
flutter = lookup(ext['module_extension_info'], 'extension_name', 'flutter')
sdk = lookup(flutter['tag_class'], 'tag_name', 'sdk')
print(f'```starlark\nflutter = use_extension("{ext["file"]}", "flutter")\n```\n\n' + sdk['doc_string'])
print('\n| Argument | Default | Meaning |\n| --- | --- | --- |')
for a in sdk['attribute']:
    default = 'required' if a.get('mandatory') else '`' + a['default_value'] + '`'
    row(a['name'],default,a.get('doc_string') or {'version':'Stable Flutter version.'}[a['name']])
