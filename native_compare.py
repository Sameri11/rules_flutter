"""Compare evaluated, declared and reader-facing names before formatting."""
import ast
from collections import Counter
import json
from pathlib import Path
import sys

from google.protobuf import text_format, json_format

root = Path(sys.argv[1])
sys.path.insert(0, str(root))
import stardoc_output_pb2 as pb

schema = json.loads((root.parent/'schema.json').read_text())
out = {}
counts = Counter()
for f in sorted(root.glob('*.textproto')):
    m = text_format.Parse(f.read_text(), pb.ModuleInfo())
    out[f.stem] = json_format.MessageToDict(m, preserving_proto_field_name=True)
    if f.stem in ('app_delegate','values'):
        if f.stem == 'values':
            print('documented values', [(v.name, v.type_name) for v in m.starlark_other_symbol_info])
        continue
    seen = set()
    for kind, name, parts, attr in [('rule_info','rule_name','attribute','attrs'),('provider_info','provider_name','field_info','fields'),('func_info','function_name','parameter','params'),('module_extension_info','extension_name','tag_class','tags')]:
        for r in getattr(m,kind):
            n = getattr(r,name)
            if '.' in n:
                print('nested',n)
                continue
            seen.add(n)
            fields = getattr(r,parts)
            counts[parts] += len(fields)
            orig = schema[m.file][n][attr]
            if parts == 'parameter':
                args = ast.parse(f'def f({orig}): pass').body[0].args
                orig = [x.arg for x in args.args + args.kwonlyargs + [args.vararg, args.kwarg] if x]
            actual = [getattr(a,'tag_name' if parts=='tag_class' else 'name') for a in fields]
            if parts=='attribute':
                actual.remove('name')
            if set(actual) != set(orig):
                print(n,'added',set(actual)-set(orig),'miss',set(orig)-set(actual))
            if parts=='tag_class':
                for t in fields:
                    counts['tag_attrs'] += len(t.attribute)
                    assert {a.name for a in t.attribute} == set(orig[t.tag_name]['attrs'])
    missing = set(schema[m.file])-seen
    if missing:
        print('not covered:', sorted(missing))
    counts['covered'] += len(seen)
print(counts)
(root/'module-info.json').write_text(json.dumps(out,sort_keys=True,indent=2))
