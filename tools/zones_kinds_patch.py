"""Shared code: an address can sit in two registration zones of different kinds (for example state and state-religious).
Zones may carry k (kind key); CFG.zoneKind and CFG.zoneLabel are looked up by k, else by city. With one kind nothing changes.
Usage: python3 tools/zones_kinds_patch.py   (run from the repository root; safe to run again)"""
import json

CITIES = [c['slug'] for c in json.load(open('cities.json', encoding='utf-8'))]
R = [
    ("return{n:z.n,city:z.city,rings,path:p,cx:sx/n,cy:sy/n}});",
     "return{n:z.n,city:z.city,k:z.k,rings,path:p,cx:sx/n,cy:sy/n}});"),
    ("if(c)return z}return null}\n",
     "if(c)return z}return null}\n"
     "function zonesAt(x,y){const o=[],seen=new Set();for(const z of ZONES){const kk=z.k||z.city;if(seen.has(kk))continue;let c=false;for(const r of z.rings){for(let i=0,j=r.length-1;i<r.length;j=i++){const [xi,yi]=r[i],[xj,yj]=r[j];if(((yi>y)!=(yj>y))&&(x<(xj-xi)*(y-yi)/(yj-yi)+xi))c=!c}}if(c){seen.add(kk);o.push(z)}}return o}\n"),
    ("if(state.home){const z=zoneAt(state.home[0],state.home[1]);if(z){ctx.save();",
     "if(state.home){for(const z of zonesAt(state.home[0],state.home[1])){ctx.save();"),
    ("if(p.c==='gan'||p.c==='daycare'){const z=zoneAt(p.x,p.y);if(z)add(CFG.zoneKind[z.city]||'אזור רישום',z.n.replace(/^(אזור רישום|מרחב חינוך)\\s*/,''));}",
     "if(p.c==='gan'||p.c==='daycare'){zonesAt(p.x,p.y).forEach(z=>add(CFG.zoneKind[z.k||z.city]||'אזור רישום',z.n.replace(/^(אזור רישום|מרחב חינוך)\\s*/,'')));}"),
    ("const hz=zoneAt(state.home[0],state.home[1]);const h=el('div',{class:'home'},el('span',{},'מוצג לפי: ',el('b',{},state.homeLabel),hz?el('span',{class:'rs'},'הכתובת נמצאת ב'+hz.n+(CFG.multi?' ('+(CFG.names[hz.city]||'')+')':'')+'. האזור מסומן במפה.'):null));",
     "const hzs=zonesAt(state.home[0],state.home[1]),hz=hzs[0];const zl=z=>(CFG.zoneLabel||{})[z.k||z.city];const h=el('div',{class:'home'},el('span',{},'מוצג לפי: ',el('b',{},state.homeLabel),hzs.length>1?el('span',{class:'rs'},'הכתובת נמצאת '+hzs.map(z=>'ב'+z.n+(zl(z)?' ('+zl(z)+')':'')).join(' ו')+'. האזורים מסומנים במפה.'):hz?el('span',{class:'rs'},'הכתובת נמצאת ב'+hz.n+(CFG.multi?' ('+(CFG.names[hz.city]||'')+')':'')+'. האזור מסומן במפה.'):null));"),
]
for slug in CITIES:
    f = f'{slug}/index.html'
    s = open(f, encoding='utf-8').read()
    if 'function zonesAt(' in s:
        print(slug, 'already patched'); continue
    for a, b in R:
        assert s.count(a) == 1, (slug, a[:60], s.count(a))
        s = s.replace(a, b)
    open(f, 'w', encoding='utf-8').write(s)
    print(slug, 'patched')
