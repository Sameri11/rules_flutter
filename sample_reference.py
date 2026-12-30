"""Render a small reader sample from the checked-in app and the definitions it uses."""
import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STARTER = ROOT / 'tests/archive_consumer'
CORE = ROOT / 'rules_flutter_core/flutter'
ANDROID = ROOT / 'rules_flutter_android/flutter'


def binding(path, name):
    for node in ast.parse(path.read_text()).body:
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return node
        if isinstance(node, ast.Assign) and ast.unparse(node.targets[0]) == name:
            return node.value
    raise ValueError(name)


def snippet(path, *names):
    src = (STARTER / path).read_text()
    blocks = []
    for node in ast.parse(src).body:
        if isinstance(node, ast.Assign) and ast.unparse(node.targets[0]) in names:
            blocks.append(ast.get_source_segment(src, node))
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call):
            call = node.value
            if ast.unparse(call.func) == 'load':
                blocks.extend(f'load("{call.args[0].value}", "{n.value}")' for n in call.args[1:] if n.value in names)
            elif ast.unparse(call.func) in names:
                blocks.append(ast.get_source_segment(src, node))
    return '```starlark\n' + '\n\n'.join(blocks) + '\n```'


def kwargs(call):
    return {kw.arg: kw.value for kw in call.keywords}


def rows():
    public = binding(ANDROID / 'defs.bzl', 'flutter_android_app')
    call = public.body[1].value
    assert ast.unparse(call.func) == '_flutter_android_app' and ast.unparse(kwargs(call)['debug_platforms']) == '[FLUTTER_ANDROID]'
    inner = binding(ANDROID / 'private/android_app.bzl', 'flutter_android_app')
    descriptions = dict(re.findall(r'^  (\*\*\w+|\w+): (.*(?:\n    .*)*)', ast.get_docstring(inner).split('Args:\n')[1], re.M))
    defaults = [None] * (len(inner.args.args) - len(inner.args.defaults)) + inner.args.defaults
    for arg, value in zip(inner.args.args, defaults):
        name = arg.arg
        if name == 'debug_platforms':
            continue
        default = {'plugins': 'depends on `inputs`', 'debug_manifest': 'auto-detect', 'manifest_values': 'required', 'resource_files': 'glob'}.get(name)
        if not default:
            default = 'required' if value is None else '`' + ast.get_source_segment((ANDROID / 'private/android_app.bzl').read_text(), value) + '`'
        yield f'| `{name}` | {default} | {" ".join(descriptions[name].split())} |'
    yield '| `**kwargs` | | ' + ' '.join(descriptions['**kwargs'].split()) + ' |'


def render():
    yield '# Flutter API sample\n\n[Configure the SDK](#fluttersdk) · [Select Android](#flutter_android) · [Package the app](#flutter_android_app) · [Run it](#flutter_run)\n\nExcerpts from the Android starter. These share its package declarations, dependencies and Kotlin activity.'
    yield '## flutter.sdk\n\n`MODULE.bazel`'
    yield snippet('MODULE.bazel', 'flutter', 'flutter.sdk')
    sdk = kwargs(binding(CORE / 'private/sdk_pins.bzl', '_sdk_tag'))
    yield sdk['doc'].value
    yield '| Argument | Type | Meaning |\n| --- | --- | --- |'
    for key, value in zip(sdk['attrs'].keys, sdk['attrs'].values):
        kw = kwargs(value)
        doc = kw['doc'].value if 'doc' in kw else {'version': 'Stable Flutter version.'}[key.value]
        required = 'required' if 'mandatory' in kw and kw['mandatory'].value else 'optional'
        yield f'| `{key.value}` | `{value.func.attr}`, {required} | {doc} |'
    assert ast.unparse(binding(ANDROID / 'defs.bzl', 'FLUTTER_ANDROID').func) == '_flutter_platform'
    yield '\n## FLUTTER_ANDROID\n\n`BUILD.bazel` · Android platform descriptor. Pass it in `platforms` to `flutter_core`.'
    yield snippet('BUILD.bazel', 'FLUTTER_ANDROID', 'flutter_core')
    yield 'For manual asset wiring, pass `FLUTTER_ANDROID.target_platforms` to `flutter_assets`. The experimental standalone bundle uses `FLUTTER_ANDROID.shader_targets` and `FLUTTER_ANDROID.shader_compiler_args` as `shader_targets` and `shader_args`.'
    yield '## flutter_android_app\n\n`android/app/BUILD.bazel` · Packages an APK and declares `<name>_deployable` for [flutter_run](#flutter_run).'
    yield snippet('android/app/BUILD.bazel', 'flutter_android_app')
    yield '**Choose one:** pass `core` and an explicit `plugins` (use `None` for no plugins), or reuse `inputs` and omit both `core` and `plugins`. Set `manifest_values["applicationId"]` in either case.'
    yield '| Argument | Default | Meaning |\n| --- | --- | --- |'
    yield from rows()
    run = binding(CORE / 'private/run.bzl', 'flutter_run_rule')
    app = next(val for key,val in zip(kwargs(run)['attrs'].keys,kwargs(run)['attrs'].values) if key.value=='app')
    assert kwargs(app)['mandatory'].value
    yield '\n## flutter_run\n\n`BUILD.bazel` · **Experimental.** Requires workspace package metadata. Run `bazel run @rules_flutter_core//flutter -- pub get` before launch.'
    yield snippet('BUILD.bazel', 'flutter_run')
    yield f'`app` is required: use the deployable target, not an APK file. Its `{ast.unparse(kwargs(app)["providers"].elts[0])}` must include `run_sources` from the core (`FlutterRunSourcesInfo`). Only `reinstall_fingerprint` is optional. The macro adds `ibazel_notify_changes` to `tags` and forwards other attributes to `flutter_run_rule`.'


if __name__ == '__main__':
    print(re.sub(r'\|\n\n\|', '|\n|', '\n\n'.join(render())))
