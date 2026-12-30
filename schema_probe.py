from pathlib import Path
import ast

def exported(f):
    tree=ast.parse(f.read_text()); result={}; loads={}
    for n in tree.body:
        if isinstance(n, ast.Expr) and isinstance(n.value,ast.Call) and ast.unparse(n.value.func)=='load':
            label=n.value.args[0].value
            for a in n.value.args[1:]:loads[a.value]=(label,a.value)
            for kw in n.value.keywords:loads[kw.arg]=(label,kw.value.value)
        if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name):result[n.targets[0].id]=n.value
        if isinstance(n,ast.FunctionDef):result[n.name]=n
    return {k:v for k,v in result.items() if not k.startswith('_')},loads


from sample_reference import ROOT, binding, kwargs
import json

def describe(f, v):
    if isinstance(v, ast.FunctionDef):
        return {'kind':'function', 'params':ast.unparse(v.args)}
    if isinstance(v, (ast.List, ast.Dict)):
        return {'kind':'constant','value':ast.unparse(v)}
    assert isinstance(v, ast.Call)
    kind=ast.unparse(v.func)
    if kind=='_flutter_platform':return {'kind':'descriptor','value':ast.unparse(v)}
    if kind=='flutter_target_slices_rule':
        v, = [node.value for node in binding(f,kind).body if isinstance(node,ast.Return)]
        kind=ast.unparse(v.func)
    kw=kwargs(v)
    if kind=='module_extension':
        tags=kw.get('tag_classes',ast.Dict(keys=[],values=[]))
        return {'kind':kind, 'tags':{a.value:describe(f,binding(f,b.id)) for a,b in zip(tags.keys,tags.values)}}
    if kind=='provider':
        fields=kw['fields'];return {'kind':kind,'fields': [k.value for k in (fields.keys if isinstance(fields,ast.Dict) else fields.elts)]}
    assert kind in ('rule','tag_class'),kind
    attrs=kw['attrs'];out={}
    for a,b in zip(attrs.keys,attrs.values):
        if a.value.startswith('_'):continue
        assert ast.unparse(b.func).startswith('attr.')
        out[a.value]={'type':b.func.attr,**{p.arg:ast.unparse(p.value) for p in b.keywords if p.arg in ('default','mandatory','values','providers')}}
    return {'kind':kind,'attrs':out}

schema={}; aliases=[]; loads=[]
for f in sorted(ROOT.glob('rules_flutter_*/flutter/*.bzl')):
    exp,loads_map=exported(f);label='@'+f.parent.parent.name+'//flutter:'+f.name
    table={}; names=[]
    for name,v in sorted(exp.items()):
        origin=f
        if isinstance(v,ast.Name):
            local,sym=loads_map[v.id];assert local.startswith('//')
            origin=f.parent.parent/local[2:].replace(':','/');v=binding(origin,sym)
        table[name]=describe(origin,v)
        alias='export_%d'%len(aliases);aliases.append(alias);names.append(f'{alias} = "{name}"')
    schema[label]=table
    loads.append('load("'+label+'", '+', '.join(names)+')')
print(json.dumps(schema,indent=2,sort_keys=True))
output=ROOT/'tests/consumer/api_load/BUILD.bazel'
output.parent.mkdir(exist_ok=True)
output.write_text('\n'.join(loads)+'\n\nfilegroup(name = "surface", tags = [type(x) for x in ['+', '.join(aliases)+']])\n')
