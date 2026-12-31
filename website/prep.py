import pathlib, re, shutil
R=pathlib.Path(__file__).parent; src=R/"docs"; out=R/"site-src"
shutil.rmtree(out, ignore_errors=True); shutil.copytree(src,out)
gh="https://github.com/Sameri11/rules_flutter/tree/main/"
index=(R/"README.md").read_text()
index=index.replace("](docs/","](")
index=re.sub(r"\]\((?!https?:|#|[\w/-]+\.md)([^)]+)\)", lambda m:"]("+gh+m[1]+")", index)
(out/"index.md").write_text(index)
n=0
for p in out.rglob("*.md"):
    if p.name=="index.md": continue
    base=(pathlib.PurePosixPath("docs")/p.relative_to(out).as_posix()).parent
    def f(m):
        global n
        t=m[1]
        if re.match(r"https?:|#|mailto:",t): return m[0]
        path,_,frag=t.partition("#"); parts=[]
        for x in (base/path).parts:
            if x=="..": parts.pop()
            elif x!=".": parts.append(x)
        if parts and parts[0]=="docs": return m[0]
        n+=1
        if parts==["README.md"]: return "]("+"../"*(len(base.parts)-1)+"index.md"+("#"+frag if frag else "")+")"
        return "]("+gh+"/".join(parts)+("#"+frag if frag else "")+")"
    p.write_text(re.sub(r"\]\(([^)\s]+)\)",f,p.read_text()))
print("links rewritten",n)
(out/"stylesheets").mkdir(exist_ok=True)
(out/"stylesheets/extra.css").write_text(""".md-typeset pre:not(:has(> code)) {
  background: var(--md-code-bg-color); border-radius: .4rem; padding: .8em 1em; font-size: .62rem;
  overflow-x: auto;
}
""")
