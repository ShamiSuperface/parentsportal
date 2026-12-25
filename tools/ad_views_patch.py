"""Shared code (all cities), 25.12.2026: counts how often a paid listing (cat "biz") is really seen, and fixes which place a contact is credited to.
- An "adview" event is sent when at least half of a listing stays on screen, not covered by another layer, for one second.
  Once per listing and spot in each page load. Spots (val): near (next to the parent's address), list, remote (the card over the map).
- Calls, WhatsApp and navigation now carry the place type and name. Before, state.sel (an index) was read as an object, so they were always empty.
- Nothing about the parent is sent: no address, no location.
Idempotent. Run from the repository root, also after adding a city: python3 tools/ad_views_patch.py"""
import glob, sys

MARK = "function watchAds()"
EDITS = [
    # rows of paid listings are marked, so they can be watched
    ("const row=p=>el('button',{class:'row',type:'button',onclick:()=>select(p.i,true)},",
     "const row=p=>el('button',{class:'row',type:'button',onclick:()=>select(p.i,true),...(p.c==='biz'?{'data-ad':p.i}:{})},"),
    # the card over the map: mark it with the listing it shows
    ("  box.append(rb);box.style.display='block';}\nfunction updShowBar()",
     "  box.append(rb);box.style.display='block';if(p.c==='biz')box.dataset.ad=String(p.i);watchAds();}\nfunction updShowBar()"),
    ("  if(!L.length||remoteHidden){box.style.display='none';",
     "  delete box.dataset.ad;if(!L.length||remoteHidden){box.style.display='none';"),
    # contacts: credit the open place, or the listing on the card over the map
    ("  const sel=state.sel&&state.sel.c?state.sel:null;",
     "  const adBox=a.closest('#remotecard[data-ad]');const sel=adBox?P[+adBox.dataset.ad]:state.sel!=null&&state.tab!=='info'&&a.closest('#body')?P[state.sel]:null;"),
    ("let trkLastCard=null;\n",
     "let trkLastCard=null;\n"
     "/* paid listings: count a view when half of the listing is on screen and uncovered for a second, once per spot in a page load */\n"
     "const adSeen=new Set(),adWait=new Map();\n"
     "const adSpot=n=>n.id==='remotecard'?'remote':state.tab==='list'?'list':'near';\n"
     "const adUncovered=n=>{const r=n.getBoundingClientRect(),y0=Math.max(r.top,0),y1=Math.min(r.bottom,innerHeight),x=(Math.max(r.left,0)+Math.min(r.right,innerWidth))/2;if(y1<=y0||document.visibilityState!=='visible')return false;const t=document.elementFromPoint(x,(y0+y1)/2);return !!t&&n.contains(t);};\n"
     "const adStop=n=>{clearInterval(adWait.get(n));adWait.delete(n);};\n"
     "const adIO=typeof IntersectionObserver==='function'?new IntersectionObserver(L=>L.forEach(e=>{const n=e.target;adStop(n);if(e.intersectionRatio<.5)return;let ok=adUncovered(n);\n"
     "  adWait.set(n,setInterval(()=>{if(!n.isConnected||!n.dataset.ad){adStop(n);return;}const now=adUncovered(n);if(now&&ok){adStop(n);const p=P[+n.dataset.ad];if(!p||p.c!=='biz')return;const s=adSpot(n),k=s+'|'+p.n;if(!adSeen.has(k)){adSeen.add(k);track('adview','biz',p.n,s);}}ok=now;},1000));}),{threshold:[0,.5]}):null;\n"
     "function watchAds(){if(!adIO)return;adIO.disconnect();[...adWait.keys()].forEach(adStop);document.querySelectorAll('[data-ad]').forEach(n=>adIO.observe(n));}\n"),
]

n = 0
for f in sorted(glob.glob('*/index.html')):
    s = open(f, encoding='utf-8').read()
    if 'id="city"' not in s:
        continue
    if MARK in s:
        print(f, 'already patched'); continue
    for a, b in EDITS:
        if s.count(a) != 1:
            sys.exit(f'{f}: anchor found {s.count(a)} times: {a[:60]!r}')
        s = s.replace(a, b)
    a = "אילו סוגי מקומות נבחרו ואילו כרטיסים נפתחו. הכתובת"
    if s.count(a) != 1:
        sys.exit(f'{f}: privacy paragraph')
    s = s.replace(a, "אילו סוגי מקומות נבחרו, אילו כרטיסים נפתחו ואילו מודעות הוצגו. הכתובת")
    a = "\nfunction render(){"
    if s.count(a) != 1:
        sys.exit(f'{f}: render anchor')
    s = s.replace(a, "\nfunction render(){queueMicrotask(watchAds);")
    open(f, 'w', encoding='utf-8').write(s); n += 1
print('patched', n)
