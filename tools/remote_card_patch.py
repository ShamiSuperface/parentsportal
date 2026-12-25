"""Remote services (places with noLoc, like the sleep consultant outside Ramat Gan) on the map.
Before: choosing "עסקים לגיל הרך" showed an empty map, and the chooser said "0 במפה".
After: a card on the map shows the remote service, and the chooser says "1 שירות מרחוק".
Usage: python3 tools/remote_card_patch.py   (run from the repo root; safe to run twice)"""

import json
CITIES = [c['slug'] for c in json.load(open('cities.json', encoding='utf-8'))]  # every city (25.12.2026)

CSS = '''#remotecard{position:absolute;top:12px;right:12px;left:auto;width:min(420px,calc(100% - 174px));z-index:3;display:none;background:var(--surface);color:var(--ink);border:1px solid var(--line);border-inline-start:5px solid var(--c-biz);border-radius:14px;padding:10px 12px;box-shadow:var(--shadow);text-align:right}
#remotecard .rk{font-size:.8rem;font-weight:700;color:var(--muted);margin:0 0 2px;padding-inline-end:36px}
#remotecard .rn2{font-weight:700;font-size:1rem;margin:0;padding-inline-end:36px}
#remotecard .rt{font-size:.88rem;color:var(--muted);margin:2px 0 8px}
#remotecard .rb{display:flex;gap:8px;flex-wrap:wrap}
#remotecard .rb a,#remotecard .rb button{min-height:44px;padding:0 16px;border-radius:999px;border:1px solid var(--line);background:var(--paper);color:var(--ink);font:inherit;font-weight:700;font-size:.9rem;display:inline-flex;align-items:center;text-decoration:none;cursor:pointer}
#remotecard .rx{position:absolute;top:6px;left:6px;width:44px;height:44px;border:0;background:none;color:var(--muted);font-size:1.4rem;line-height:1;border-radius:999px;cursor:pointer}
#remotecard a:focus-visible,#remotecard button:focus-visible{outline:3px solid var(--ink);outline-offset:2px}
#mapwrap:has(canvas.picking) #remotecard,#mapwrap:has(#measbox:not([hidden])) #remotecard{display:none!important}
@media (max-width:820px){#remotecard{left:12px;right:12px;width:auto;top:auto;bottom:44px}}
'''

JS = '''let remoteHidden=false;
function updRemote(){const box=document.getElementById('remotecard');if(!box)return;const L=P.filter(p=>p.noLoc&&state.on[p.c]&&visible(p));
  if(!L.length||remoteHidden){box.style.display='none';box.replaceChildren();return;}box.replaceChildren();const p=L[0];
  const x=el('button',{type:'button',class:'rx','aria-label':'סגירת הכרטיס'},'×');x.onclick=()=>{remoteHidden=true;updRemote();};
  box.append(x,el('p',{class:'rk'},L.length>1?L.length+' שירותים מרחוק, בלי מיקום במפה':'שירות מרחוק, בלי מיקום במפה'),el('p',{class:'rn2'},p.n),p.a?el('p',{class:'rt'},p.a):null);
  const det=el('button',{type:'button'},'לפרטים');det.onclick=()=>select(P.indexOf(p),false,'map');
  const rb=el('div',{class:'rb'},det);
  if(p.ph)rb.append(el('a',{href:'tel:'+p.ph.replace(/[^0-9+]/g,'')},'התקשרות'));
  if(L.length>1){const more=el('button',{type:'button'},'כולם ברשימה');more.onclick=()=>{setTab('list');toPanel();};rb.append(more);}
  box.append(rb);box.style.display='block';}
'''

def rep(s, a, b):
    assert s.count(a) == 1, (a[:80], s.count(a))
    return s.replace(a, b)

for c in CITIES:
    f = f'{c}/index.html'
    s = open(f, encoding='utf-8').read()
    if 'id="remotecard"' in s:
        print(c, 'already patched'); continue
    s = rep(s, '#pickhint{position:absolute;', CSS + '#pickhint{position:absolute;')
    s = rep(s, '<div id="pickhint">', '<div id="remotecard" role="region" aria-label="שירות מרחוק"></div>\n    <div id="pickhint">')
    s = rep(s, 'function updShowBar(){', JS + 'function updShowBar(){')
    s = rep(s, "const r=el('button',{class:'linkbtn',type:'button'},'מתי נרשמים לגן?');r.onclick=openReg;bar.append(r);}",
               "const r=el('button',{class:'linkbtn',type:'button'},'מתי נרשמים לגן?');r.onclick=openReg;bar.append(r);updRemote();}")
    # chooser: count remote services instead of "0 במפה"
    s = rep(s, "function nearCount(id){const L=P.filter(p=>p.c===id&&!p.noLoc);",
               "function nearCount(id){const L=P.filter(p=>p.c===id&&!p.noLoc);const R=P.filter(p=>p.c===id&&p.noLoc).length;"
               "if(R&&!L.length)return R===1?'1 שירות מרחוק':R+' שירותים מרחוק';")
    # re-show the card when the parent chooses again
    s = rep(s, "function chApply(){", "function chApply(){remoteHidden=false;")
    open(f, 'w', encoding='utf-8').write(s)
    print(c, 'patched')
