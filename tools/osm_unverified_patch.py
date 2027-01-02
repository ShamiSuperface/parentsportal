"""Shared code (all cities), 25.12.2026: places that come only from OpenStreetMap say so on their card.
- The card of a place with src "o" shows "מקור: OpenStreetMap, לא אומת מול הרשות", and a link that reports that the place does not exist.
  The link opens WhatsApp to the portal manager with the place's name, type and map position. Nothing about the parent is in it.
- A place that OpenStreetMap maps but an official list also has (a name, an address or equipment from the authority) gets chk:1 in the
  data, and does not show the line. CHECKED below is the list of these places. A new city with such places needs a line there.
- Counted as "missing" with the place type and name, like calls and navigation.
- REMOVED: places the portal manager confirmed do not exist. They are taken out of the data again after every rebuild.
Idempotent. Run from the repository root, also after a data refresh or a new city: python3 tools/osm_unverified_patch.py"""
import json, re, sys

CITIES = [c['slug'] for c in json.load(open('cities.json', encoding='utf-8'))]
CHECKED = {
    # names and streets from the council lists; the two dog parks are named on the council page
    'even-yehuda': lambda p: p.get('a') or p['n'].startswith('גינת כלבים, '),
    'pardesia': lambda p: p['c'] == 'garden' and p.get('a'),
    'kfar-shmaryahu': lambda p: p['c'] == 'garden' and p.get('a'),
    # matched to an address on the municipal list of playgrounds
    'lod': lambda p: p['c'] == 'play' and p.get('a'),
    # matched to an address in the municipal playground table, or a park named in it
    'migdal-haemek': lambda p: p['c'] == 'play' and p.get('a') or p['n'] in ('גן אזולאי', 'פארק הראשונים', 'פארק רבין', 'גן הזית', 'פארק הזיתים', 'גן ימין', 'פארק פנינת העמק'),
    # matched to a row of the municipal playground table, or a garden that GovMap names too
    'beit-shean': lambda p: p['c'] == 'play' and 'טבלת' in p.get('t', '') or p['n'] in ('גן העצמאות', 'גן הפיל', 'גן הטיילת', 'גן מזוז'),
    # matched to a row of the municipal playground list, or a park on the municipal map
    'ofakim': lambda p: p.get('chk'),
    # accessible play equipment on the municipal map
    'holon': lambda p: p['c'] == 'play' and 'לפי העירייה' in p.get('t', ''),
    # the community centre's or the council's own site
    'kadima-zoran': lambda p: p['c'] == 'comm' and p.get('web'),
    'mazkeret-batya': lambda p: p['c'] == 'comm' and p.get('ph'),
    'tel-mond': lambda p: p['c'] == 'comm' and p.get('ph'),
    # the park is on the council's shelter list; the community centre is also on GovMap
    'savyon': lambda p: p['n'] in ('פארק הציפורים', 'גן שעשועים בפארק הציפורים', 'מרכז קהילתי סביון'),
}

# city: (type, x, y) of an OpenStreetMap place. A rebuild can move a point by a metre, so the match is within 5 m
REMOVED = {'tel-aviv': [('play', 660, -1975)]}  # OSM node 5766578007, יד אליהו, 25.12.2026

CSS = ".misslink{display:inline-flex;align-items:center;min-height:44px;color:var(--accent);font-weight:700}\n"
JS = """/* a place that only OpenStreetMap has: say so, and let a parent report that it is not there */
function osmNote(p){const t=['דיווח לפורטל הגיל הרך - '+CFG.full,'המקום לא קיים: '+p.n,'סוג: '+CAT[p.c].one];if(p.a)t.push('כתובת: '+p.a);t.push('מיקום במפה: https://www.google.com/maps?q='+(+p.lat).toFixed(6)+','+(+p.lon).toFixed(6));
  return el('span',{},'OpenStreetMap, לא אומת מול הרשות',el('br'),el('a',{class:'misslink',href:'https://wa.me/'+WA+'?text='+encodeURIComponent(t.join('\\n')),rel:'noopener noreferrer'},'המקום לא קיים? דווחו ב־WhatsApp'));}
"""
EDITS = [
    (".actions{display:flex", CSS + ".actions{display:flex"),
    ("function detail(p){", JS + "function detail(p){"),
    ("  card.append(dl);\n", "  if(p.src==='o'&&!p.chk)add('מקור',osmNote(p));\n  card.append(dl);\n"),
    ("  else if(h.indexOf('wa.me/'+WA)>=0)track(",
     "  else if(a.classList.contains('misslink'))track('missing',cat,item);\n  else if(h.indexOf('wa.me/'+WA)>=0)track("),
]
DATA = re.compile(r'(<script id="data" type="application/json">)(.*?)(</script>)', re.S)

total = 0
for c in CITIES:
    f = f'{c}/index.html'
    s = open(f, encoding='utf-8').read()
    # data: mark the places that an official list also has
    raw = DATA.search(s)[2]
    d = json.loads(raw)
    rule = CHECKED.get(c, lambda p: False)
    new = raw
    for k, x, y in REMOVED.get(c, []):
        for p in [p for p in d['pts'] if p['c'] == k and p.get('src') == 'o' and abs(p['x'] - x) <= 5 and abs(p['y'] - y) <= 5]:
            old = next((t for t in (json.dumps(p, ensure_ascii=False, separators=(',', ':')), json.dumps(p, ensure_ascii=False)) if new.count(t) == 1), None)
            if not old:
                sys.exit(f'{f}: point to remove not found in the text: {p}')
            i = new.index(old)
            j = i + len(old)
            new = new[:i] + new[j:].lstrip(', ') if new[j] == ',' else new[:i].rstrip(', ') + new[j:]
            d['pts'].remove(p)
            print(c, 'removed', p)
    marked = 0
    for p in d['pts']:
        if p.get('src') != 'o' or not rule(p):
            continue
        marked += 1
        if p.get('chk'):
            continue
        old = next((t for t in (json.dumps(p, ensure_ascii=False, separators=(',', ':')), json.dumps(p, ensure_ascii=False)) if t in new), None)
        if not old:
            sys.exit(f'{f}: point not found in the text: {p}')
        new = new.replace(old, old[:-1] + (',"chk":1}' if '":"' in old else ', "chk": 1}'))
    if c in CHECKED and not marked:
        sys.exit(f'{f}: no place matches the CHECKED rule')
    s = s.replace(raw, new)
    if 'function osmNote(' not in s:
        for a, b in EDITS:
            if s.count(a) != 1:
                sys.exit(f'{f}: anchor found {s.count(a)} times: {a[:60]!r}')
            s = s.replace(a, b)
    open(f, 'w', encoding='utf-8').write(s)
    n = sum(p.get('src') == 'o' for p in d['pts']) - marked
    total += n
    print(c, 'unverified', n, 'checked', marked)
print('total', total)
