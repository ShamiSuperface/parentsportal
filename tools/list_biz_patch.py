"""Shared code (all cities), 1.1.2027: the business card (today: the sleep consultant) always shows in the list tab.
Before: the list showed it only after the parent chose "עסקים לגיל הרך", inside a closed section, and never in "באזור המפה".
After: an open "עסקים לגיל הרך" box, marked "מודעות", sits above the place sections, whatever was chosen.
The places counter still counts businesses only when the parent chose them.
Idempotent. Run from the repository root: python3 tools/list_biz_patch.py"""
import json, sys

MARK = 'function listBiz('
STEPS = [
    ("CATS.forEach(c=>{ if(!state.on[c.id]) return; const list=P.filter(p=>p.c===c.id&&visible(p)&&(!inArea||inMapView(p)))",
     "CATS.forEach(c=>{ if(c.id==='biz'||!state.on[c.id]) return; const list=P.filter(p=>p.c===c.id&&visible(p)&&(!inArea||inMapView(p)))"),
    ("    const sc=el('div',{class:'lscope'});\n",
     "    const biz=P.filter(p=>p.c==='biz').sort((a,b)=>state.home?dist(a,state.home)-dist(b,state.home):a.n.localeCompare(b.n,'he'));\n"
     "    if(state.on.biz)tot+=biz.filter(p=>!inArea||inMapView(p)).length;\n"
     "    const sc=el('div',{class:'lscope'});\n"),
    ("body.append(sc);secs.forEach(d=>body.append(d));",
     "body.append(sc);if(biz.length)body.append(listBiz(state.on.biz?biz:biz.slice(0,3)));secs.forEach(d=>body.append(d));"),
    # the link version of the "+" button: center its text
    ("rel:'noopener',style:'text-decoration:none'},'+ פרסמו עסק')",
     "rel:'noopener',style:'text-decoration:none;display:inline-flex;align-items:center'},'+ פרסמו עסק')"),
    ("\n/* ---------- suggestions via WhatsApp ---------- */",
     "/* list tab: businesses show above the places, also when the parent did not choose them */\n"
     "function listBiz(list){const sw=swatch('biz',14);sw.className='sw';const sec=el('div',{class:'sec',id:'listbiz'},el('div',{class:'sechead'},el('h3',{},sw,CAT.biz.name,el('span',{class:'adtag'},'מודעות')),suggestBtn('biz')));list.forEach(p=>sec.append(row(p)));return sec;}\n"
     "\n/* ---------- suggestions via WhatsApp ---------- */"),
]

n = 0
for c in json.load(open('cities.json', encoding='utf-8')):
    f = f"{c['slug']}/index.html"
    s = open(f, encoding='utf-8').read()
    if MARK in s:
        print(f, 'already patched'); continue
    for a, b in STEPS:
        if s.count(a) != 1:
            sys.exit(f'{f}: anchor found {s.count(a)} times: {a[:60]!r}')
        s = s.replace(a, b)
    open(f, 'w', encoding='utf-8').write(s); n += 1
print('patched', n)
