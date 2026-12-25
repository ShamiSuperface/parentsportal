"""Shared code, all cities (25.12.2026):
1. Address search accepts another common spelling: וו or ו, יי or י, a hyphen or a space
   ("לה גווארדיה" finds "לה גוארדיה"). Exact matches keep their place at the top, so no earlier result moves down.
2. Holidays that have passed, in the calendar: muted text instead of 45% opacity, which failed WCAG AA contrast.
Usage: python3 tools/spelling_contrast_patch.py   (repository root; safe to run again)"""
import json

CITIES = [c['slug'] for c in json.load(open('cities.json', encoding='utf-8'))]
R = [
    ("const SN=streets.map(s=>[s,norm(s)]);\n",
     "const fold=s=>norm(s).replace(/[-\u05be]/g,' ').replace(/\\s+/g,' ').replace(/ו+/g,'ו').replace(/י+/g,'י').trim(); // one form for וו/ו, יי/י and a hyphen\n"
     "const SN=streets.map(s=>[s,norm(s),fold(s)]);\n"
     "function streetMatch(name){const fn=fold(name),rk=([s,n,f])=>n.startsWith(name)?0:n.includes(name)?1:f.startsWith(fn)?2:3;\n"
     "  return SN.filter(([s,n,f])=>n.includes(name)||(fn&&f.includes(fn))).sort((a,b)=>rk(a)-rk(b)||a[1].length-b[1].length);}\n"),
    # used twice: the address box of the welcome screen, and the search box above the map (hidden today)
    ("SN.filter(([s,n])=>n.includes(name)).sort((a,b)=>(a[1].startsWith(name)?0:1)-(b[1].startsWith(name)?0:1)||a[1].length-b[1].length)",
     "streetMatch(name)"),
    (".vactbl tr.past td{opacity:.45}", ".vactbl tr.past td,.vactbl tr.past td *{color:var(--muted);font-weight:400}"),
]
for c in CITIES:
    f = f'{c}/index.html'
    s = open(f, encoding='utf-8').read()
    if 'const fold=' in s:
        print(c, 'already patched'); continue
    for a, b in R:
        assert s.count(a) == (2 if b == 'streetMatch(name)' else 1), (c, a[:70], s.count(a))
        s = s.replace(a, b)
    open(f, 'w', encoding='utf-8').write(s)
    print(c, 'patched')
