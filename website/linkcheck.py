import pathlib,sys
from html.parser import HTMLParser
from urllib.parse import urljoin,urlparse,unquote
S=pathlib.Path("site"); B="https://x/"
class P(HTMLParser):
    def __init__(s): super().__init__(); s.ids=set(); s.h=[]
    def handle_starttag(s,t,a):
        a=dict(a); 
        if a.get("id"): s.ids.add(a["id"])
        if t=="a" and a.get("href"): s.h.append(a["href"])
pg={}
for f in S.rglob("*.html"):
    if f.name=="404.html": continue
    p=P(); p.feed(f.read_text()); u=B+f.relative_to(S).as_posix(); u=u[:-10] if u.endswith("index.html") else u; pg[u]=p
bad=tot=0
for u,p in pg.items():
    for h in p.h:
        t=urljoin(u,h).replace("https://sameri11.github.io/rules_flutter/",B); q=urlparse(t)
        if q.netloc!="x": continue
        tot+=1; b=t.split("#")[0]; fr=unquote(q.fragment)
        if b not in pg: bad+=1; print("NOPAGE",u,h)
        elif fr and fr not in pg[b].ids: bad+=1; print("NOANCHOR",u,h)
print("pages",len(pg),"links",tot,"bad",bad)
